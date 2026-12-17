"""听众来信 / 点歌：一个能被 DJ 念出来的小信箱。

设计取舍：
- 存储用 JSONL，一行一封，人工也能直接改（记事本加一条就是新来信）。
- 点歌先做"能放出来"的匹配（歌名或"歌手 - 歌名"），匹配不到就只念信、不放歌——绝不让电台因为一封信卡住。
- 自动生成用同一个 LLM，但要求"具体、口语、不煽情"，并且点歌只能从曲库里挑，保证一定放得出来。
"""
from __future__ import annotations

import dataclasses
import datetime
import difflib
import json
import os
import random
import re
import time
import uuid
from pathlib import Path

from .library import Track

NL = chr(10)


@dataclasses.dataclass
class Letter:
    sender: str
    text: str
    city: str = ""
    song: str = ""          # 点歌（歌名或"歌手 - 歌名"），留空表示没点
    created: str = ""
    id: str = ""
    used: bool = False

    def __post_init__(self) -> None:
        if not self.id:
            self.id = uuid.uuid4().hex[:8]
        if not self.created:
            self.created = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)


class LetterBox:
    """JSONL 信箱：一行一条，读的时候就跳过 used 的。"""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> list[Letter]:
        if not self.path.is_file():
            return []
        out: list[Letter] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            out.append(Letter(
                sender=d.get("sender", "听众"), text=d.get("text", ""),
                city=d.get("city", ""), song=d.get("song", ""),
                created=d.get("created", ""), id=d.get("id", ""), used=bool(d.get("used", False)),
            ))
        return out

    def save(self, letters: list[Letter]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as f:
            for l in letters:
                f.write(json.dumps(l.to_dict(), ensure_ascii=False) + NL)

    def add(self, letter: Letter) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(letter.to_dict(), ensure_ascii=False) + NL)

    def pending(self) -> list[Letter]:
        return [l for l in self.load() if not l.used and l.text.strip()]

    def take(self) -> Letter | None:
        pend = self.pending()
        return pend[0] if pend else None

    def mark_used(self, letter: Letter) -> None:
        letters = self.load()
        for l in letters:
            if l.id == letter.id:
                l.used = True
        self.save(letters)


# ---------------- 点歌匹配 ----------------

def _norm(s: str) -> str:
    return re.sub(r"[\s《》「」()（）\-—_,，.。!！?？]+", "", s).lower()


def song_candidates(song: str) -> list[str]:
    """把「《歌名》- 歌手」「歌名 - 歌手」「《歌名》」都拆成候选。"""
    raw = song.replace("《", "").replace("》", "").strip()
    out = [raw]
    for sep in (" - ", "-", "—", "–"):
        if sep in raw:
            a, b = [x.strip() for x in raw.split(sep, 1)]
            out += [a, b]
    return [x for x in dict.fromkeys(out) if x]


def find_requested(song: str, tracks: list[Track]) -> Track | None:
    """在曲库里找点的那首歌：先精确，再包含，最后模糊。"""
    if not song or not tracks:
        return None
    for cand in song_candidates(song):
        key = _norm(cand)
        if not key:
            continue
        for t in tracks:
            if _norm(t.title) == key or _norm(f"{t.artist}{t.title}") == key:
                return t
        for t in tracks:
            if key in _norm(t.title) or key in _norm(f"{t.artist}{t.title}"):
                return t
        for t in tracks:
            if difflib.SequenceMatcher(None, key, _norm(t.title)).ratio() > 0.75:
                return t
    return None


# ---------------- 自动写信 ----------------

GEN_SYSTEM = (
    "你在给一档深夜中文电台写听众投稿。要求："
    "写真实的、具体的、有生活质感的话，不要写成广告或抒情散文；"
    "不要出现『治愈』『陪伴』『缘分』这类空话；每条 25 到 70 字；"
    "可以提到具体的时间、地点、小事、天气、工作、路上看到的东西；"
    "署名用普通的中文名字或昵称，城市用中国城市。"
    "写点歌的投稿时，所点的歌必须和正文里的故事、情绪、场景对得上"
    "（比如失眠的人点安静的歌、下班路上点轻快的老歌），并在正文里自然说出为什么点这首，不要随机点一首不相关的歌。"
)

GEN_USER = """请写 {n} 条听众来稿，输出 JSON 数组，每项字段：
sender（署名）、city（城市）、text（来稿正文）、song（点歌，可留空）
{request_hint}
只输出 JSON 数组本身，不要代码块、不要解释。"""


def generate_letters(cfg, tracks: list[Track], n: int = 3, with_requests: bool = True) -> list[Letter]:
    from openai import OpenAI

    client = OpenAI(api_key=cfg.llm.api_key, base_url=cfg.llm.base_url,
                    timeout=cfg.llm.timeout, max_retries=1)
    sample = [t for t in tracks if t.title]
    random.shuffle(sample)
    pick = sample[:40]
    hint = ""
    if with_requests and pick:
        lines = "、".join(f"{t.title}{(' - ' + t.artist) if t.artist else ''}" for t in pick[:25])
        hint = (
            "其中大约一半的来稿要点歌，点歌只能从下面这些曲目里选（写歌名，原样照抄，不要编造）："
            + lines
        )
    msg = [
        {"role": "system", "content": GEN_SYSTEM},
        {"role": "user", "content": GEN_USER.format(n=n, request_hint=hint)},
    ]
    kwargs = dict(model=cfg.llm.model, messages=msg, temperature=1.0,
                  max_tokens=max(600, 260 * n))
    if not cfg.llm.thinking:
        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
    resp = client.chat.completions.create(**kwargs)
    raw = (resp.choices[0].message.content or "").strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    start, end = raw.find("["), raw.rfind("]")
    if start < 0 or end < 0:
        raise RuntimeError(f"模型没有返回 JSON 数组：{raw[:200]}")
    items = json.loads(raw[start:end + 1])
    out: list[Letter] = []
    for it in items:
        if not isinstance(it, dict) or not it.get("text"):
            continue
        out.append(Letter(
            sender=str(it.get("sender") or "一个听众")[:12],
            city=str(it.get("city") or "")[:10],
            text=str(it.get("text")).strip()[:120],
            song=str(it.get("song") or "").strip()[:40],
        ))
    return out


def pick_song_for_letter(cfg, letter, tracks: list[Track], exclude: set[str] | None = None) -> Track | None:
    """来信没点歌（或点的歌库里没有）时：让 LLM 从候选曲里挑一首和信最搭的；失败返回 None 走随机。"""
    from openai import OpenAI

    cands = [t for t in tracks if t.title and t.path not in (exclude or set())]
    if not cands:
        return None
    random.shuffle(cands)
    pick = cands[:40]
    lines = "\n".join(f"- {t.title}{(' - ' + t.artist) if t.artist else ''}" for t in pick)
    try:
        client = OpenAI(api_key=cfg.llm.api_key, base_url=cfg.llm.base_url,
                        timeout=cfg.llm.timeout, max_retries=1)
        msg = [
            {"role": "system", "content": (
                "你是电台选歌编辑。根据听众来信的内容，从候选曲目里挑一首和信里情绪、场景最贴的歌。"
                "只输出 JSON：{\"song\": \"歌名\"}，歌名必须从候选列表里原样照抄；都不合适就输出 {\"song\": \"\"}。"
            )},
            {"role": "user", "content": f"来信人：{letter.sender}（{letter.city}）\n来信内容：{letter.text}\n\n候选曲目：\n{lines}"},
        ]
        kwargs = dict(model=cfg.llm.model, messages=msg, temperature=0.5, max_tokens=120)
        if not cfg.llm.thinking:
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        resp = client.chat.completions.create(**kwargs)
        raw = (resp.choices[0].message.content or "").strip()
        raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
        s, e = raw.find("{"), raw.rfind("}")
        if s < 0 or e < 0:
            return None
        song = str((json.loads(raw[s:e + 1]) or {}).get("song") or "").strip()
        if not song:
            return None
        key = _norm(song)
        for t in pick:
            if _norm(t.title) == key or _norm(song_candidates(t.title)[0]) == key:
                return t
        return find_requested(song, pick)
    except Exception:
        return None


# ---------------- 提示词（给 DJ 念） ----------------

def letter_brief(letter: Letter, track: Track | None) -> str:
    lines = [
        f"来信人：{letter.sender}" + (f"（{letter.city}）" if letter.city else ""),
        f"来信内容：{letter.text}",
    ]
    if letter.song:
        if track is not None:
            lines.append(f"TA 点了一首：《{track.title}》" + (f"— {track.artist}" if track.artist else "")
                         + "，这首歌马上就会放。")
        else:
            lines.append(f"TA 点了 {song_candidates(letter.song)[0]}，但曲库里没有，念的时候别提这首歌。")
    return NL.join(lines)
