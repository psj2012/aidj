"""DJ 口播生成：一句话到一段话，全部由 LLM 现场写。

设计要点（这些细节决定"像不像真人电台"）：
- 系统提示里给死"说话方式"和禁用词，模型就不会写成招商广告。
- 每次都把"上一首 / 下一首 / 当前时间 / 最近说过什么"喂进去，避免重复和老生常谈。
- 字数硬约束 + 输出后二次清洗，TTS 不会念出引号和 markdown。
- 失败或空回复时降级到极短模板，绝不让电台卡住。
"""
from __future__ import annotations

import datetime
import random
import re

from openai import OpenAI

from .config import Config
from .dialogue import DialogMixin
from .library import Track

DEFAULT_BANNED = [
    "接下来让我们一起来听", "敬请欣赏", "话不多说", "让我们一起", "带你走进",
    "以上就是", "感谢收听", "治愈你的心灵", "音乐的魅力", "承包你的耳朵",
    "耳朵怀孕", "接下来请欣赏", "下面请听", "让我们掌声有请", "各位听众朋友们",
]

KIND_SPEC = {
    # kind: (字数下限, 字数上限, 说明)
    "open": (12, 60, "开场台呼：报一下现在几点、节目名，然后把第一首带出来"),
    "link": (18, 70, "串场：一句话把刚才那首和接下来这首接上"),
    "long": (70, 150, "长口播：两三句，聊一个具体的点（歌里的细节、听歌的场景、年代感），不要泛泛而谈"),
    "station": (12, 45, "整点台呼：报时 + 台名，短促有力"),
}

# 双主持模式：每个 kind 的对话形状 (行数下限, 行数上限, 每行字数, 说明)
DIALOG_SPEC = {
    "open": (2, 3, (8, 34), "开场：先报时和台名，两个人各一句，然后带到第一首"),
    "link": (2, 3, (8, 44), "串场：两句话把上一首接到下一首，第二个人要接住第一个人的话"),
    "long": (5, 8, (10, 55), "长聊：围绕刚才那首或接下来的气氛聊几句，可以互相打趣、拆台、补充"),
    "station": (1, 2, (8, 26), "整点台呼：报时和台名，短促"),
}

# 豆包 3.0 的行内情感标签（实测都会改变语气，且不会把英文念出来）
EMOTION_TAGS = {
    "happy", "sad", "sighs", "laughs", "curious", "calm", "gentle",
    "serious", "tired", "thoughtful", "whispering", "surprised", "excited",
}
_TAG_RE = re.compile(r"[\[【]([A-Za-z][A-Za-z\-_ ]{1,18})[\]】]")


def strip_tags(text: str) -> str:
    """去掉所有行内标签（给不支持的引擎用）。"""
    return _TAG_RE.sub("", text).strip()


def _time_label(now: datetime.datetime) -> str:
    h = now.hour
    if 5 <= h < 8:
        part = "清晨"
    elif 8 <= h < 11:
        part = "早上"
    elif 11 <= h < 13:
        part = "中午"
    elif 13 <= h < 17:
        part = "下午"
    elif 17 <= h < 19:
        part = "傍晚"
    elif 19 <= h < 23:
        part = "晚上"
    else:
        part = "深夜"
    return f"{part}，{now.hour}点{now.minute:02d}分"


def _weekday(now: datetime.datetime) -> str:
    return "周" + "一二三四五六日"[now.weekday()]


class DJWriter(DialogMixin):
    def __init__(self, cfg: Config, use_tags: bool = False):
        self.cfg = cfg
        self.use_tags = use_tags
        self.client = OpenAI(
            # 首次启动还没填 key 时也要能把引擎拉起来（前端先弹配置窗）；填完会热重建 client
            api_key=cfg.llm.api_key or "sk-not-configured",
            base_url=cfg.llm.base_url or "http://127.0.0.1:9/v1",
            timeout=cfg.llm.timeout,
            max_retries=1,
        )
        self.recent: list[str] = []

    # ---------- 提示词 ----------

    def _system_prompt(self, use_tags: bool | None = None) -> str:
        p, llm = self.cfg.persona, self.cfg.llm
        if use_tags is None:
            use_tags = self.use_tags
        banned = DEFAULT_BANNED + list(p.banned or [])
        style = p.style or "四十岁上下的男声，语速不快，声音偏低；喜欢聊歌里的细节，不煽情也不喊口号，偶尔自嘲一句。"
        rules = (
            "1. 只说你要对着麦克风念出来的话，不要旁白、不要引号、不要括号说明、不要 emoji、不要 markdown、不要心理描写、不要角色标注。\n"
            "2. 像真人即兴说话：句子短，有口语的停顿感（可以用逗号、句号、省略号），可以用「话说回来」「说真的」「我猜」「你注意听」这类口语词。\n"
            "3. 不许编造事实：不虚构歌手生平、奖项、销量、榜单、年份。年份、专辑名只能用我给你的信息；"
            "没给年份就不要自己说「某某年的歌」。\n"
            "4. 禁用这些腔调和词句：" + "、".join(banned) + "。\n"
            "5. 不要每句都用同一个开头（比如每次都「刚才」开头），不要复述我给你的「最近说过」的内容。\n"
            "6. 歌名要念完整：中文歌名照抄，英文歌名保留原文、不要截断一半、也不要硬翻成中文。\n"
        )
        if use_tags:
            rules += (
                "7. 只有在情绪确实需要时，才在**整段的最开头**放一个情感标签，形如 [sighs]，"
                "只能从这个列表里选：" + " ".join(f"[{t}]" for t in sorted(EMOTION_TAGS)) + "。"
                "一段最多一个，别每段都用（大约每三段用一次）；用了标签就不要再在正文里解释情绪。不要总挑同一个标签（比如每次都用 [calm]），跟着内容走；标签后紧接正文。\n"
            )
        rules += f"{8 if use_tags else 7}. 直接输出正文，一行，不要换行，不要解释。"
        return (
            f"你在中文电台当主持人，叫{p.name}，节目叫《{p.show}》，{p.city}。\n"
            f"你的说话方式：{style}\n\n"
            "硬性要求：\n" + rules
        )

    def _user_prompt(self, kind: str, now: datetime.datetime, prev: list[Track],
                     nxt: Track | None, recent: list[str]) -> str:
        lo, hi, desc = KIND_SPEC[kind]
        lines = [f"当前时间：{_time_label(now)}，{_weekday(now)}。"]
        if prev:
            p = prev[-1]
            extra = f"（{p.artist}）" if p.artist else ""
            lines.append(f"刚刚播完：{p.display}{extra}。")
        if len(prev) >= 2:
            older = "、".join(t.title for t in prev[-3:-1])
            lines.append(f"再往前播的是：{older}。")
        if nxt is not None:
            meta = []
            if nxt.artist:
                meta.append(nxt.artist)
            if nxt.year:
                meta.append(f"{nxt.year}年")
            if nxt.album:
                meta.append(f"专辑《{nxt.album}》")
            suffix = f"（{'，'.join(meta)}）" if meta else ""
            lines.append(f"接下来要播的是《{nxt.title}》{suffix}。")
        if kind == "station":
            lines.append("现在是整点。")
        lines.append(f"任务：{desc}。字数 {lo} 到 {hi} 个字。")
        if recent:
            lines.append("最近说过这些，别重复：" + " / ".join(recent[-4:]))
        return "\n".join(lines)

    # ---------- 调用 ----------

    def _call(self, model: str, messages: list[dict], max_tokens: int) -> str:
        kwargs = dict(model=model, messages=messages, temperature=self.cfg.llm.temperature,
                      max_tokens=max_tokens)
        if not self.cfg.llm.thinking:
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        resp = self.client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        return (msg.content or "").strip()

    def write(self, kind: str, prev: list[Track], nxt: Track | None,
              now: datetime.datetime | None = None, allow_tags: bool | None = None) -> str:
        now = now or datetime.datetime.now()
        lo, hi, _ = KIND_SPEC[kind]
        want_tags = self.use_tags if allow_tags is None else (self.use_tags and allow_tags)
        messages = [
            {"role": "system", "content": self._system_prompt(want_tags)},
            {"role": "user", "content": self._user_prompt(kind, now, prev, nxt, self.recent)},
        ]
        text = ""
        for model, mt in ((self.cfg.llm.model, self.cfg.llm.max_tokens),
                          (self.cfg.llm.fallback_model, max(self.cfg.llm.max_tokens, 1200))):
            if not model:
                continue
            try:
                text = self._call(model, messages, mt)
            except Exception as exc:  # 网络/鉴权/模型名问题都走降级
                text = ""
                _ = exc
            text = self.sanitize(text, hi, want_tags)
            if text:
                break
        if not text:
            text = self.fallback(kind, nxt, now)
        self.recent.append(text)
        if len(self.recent) > 12:
            self.recent.pop(0)
        return text

    # ---------- 清洗 ----------

    @staticmethod
    def _safe_cut(t: str, max_chars: int) -> str:
        """按字数截断，但不切在书名号/括号里面，也不留半句话。"""
        if len(t) <= max_chars:
            return t
        window = t[: max_chars + 1]
        cut = max(window.rfind(ch) for ch in "。！？…；")
        pos = cut + 1 if cut > 0 else max_chars
        for _ in range(8):
            prefix = t[:pos]
            moved = False
            for op, cl in (("《", "》"), ("（", "）"), ("(", ")")):
                if prefix.count(op) > prefix.count(cl):
                    pos = max(0, prefix.rfind(op))
                    moved = True
                    break
            if not moved:
                break
        out = t[:pos].rstrip("，、,:： ")
        while out and out[-1] in "（(《<":
            out = out[:-1]
        return out or t[:max_chars]

    @staticmethod
    def sanitize(text: str, max_chars: int, keep_tag: bool = True) -> str:
        if not text:
            return ""
        t = text.strip()
        tag = ""
        if keep_tag:
            m = _TAG_RE.match(t)          # 只认句首，夹在中间的一律当噪音删掉
            if m:
                cand = m.group(1).strip().lower().replace(" ", "-")
                if cand in EMOTION_TAGS:
                    tag = cand
        t = _TAG_RE.sub("", t).strip()
        t = re.sub(r"^[*#>\-\s]+", "", t)
        t = re.sub(r"^[（(【\[][^）)】\]]{0,10}[）)】\]]", "", t)
        t = re.sub(r"^\s*(主持人|DJ|主播|阿哲|旁白)\s*[：:]\s*", "", t)
        t = t.replace("**", "").replace("`", "")
        t = re.sub(r"[\r\n]+", " ", t)
        t = re.sub(r"\s{2,}", " ", t)
        t = t.strip().strip('"“”\'‘’')
        plain = re.sub(r"《[^》]*》", "", t)
        if len(plain) > max_chars:
            t = DJWriter._safe_cut(t, max_chars + (len(t) - len(plain)))
        if t and t[-1] not in "。！？…":
            t += "。"
        return (f"[{tag}]" if tag else "") + t

    def fallback(self, kind: str, nxt: Track | None, now: datetime.datetime) -> str:
        if nxt is None:
            return "先歇一会儿，音乐还没停。"
        if kind == "open":
            return f"{_time_label(now)}，这里是《{self.cfg.persona.show}》，我是{self.cfg.persona.name}。先放一首{nxt.title}。"
        if kind == "station":
            return f"{now.hour}点整，{self.cfg.persona.name}在《{self.cfg.persona.show}》，继续放歌。"
        return f"这首是{nxt.title}，{nxt.artist or '不多介绍'}。"
