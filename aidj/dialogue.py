"""双主持（对谈）写词：两个人接话，而不是各说各的。

单独放一个 mixin，是因为这里的解析逻辑最容易出问题：
模型经常不老实按「名字：内容」格式输出，所以给了两级容错 + 一条兜底路径。
"""
from __future__ import annotations

import datetime

from .library import Track

NL = chr(10)


class DialogMixin:
    """混入 DJWriter：提供 hosts() / write_dialog() / _parse_dialog()。"""

    def hosts(self) -> list[dict]:
        hs = [h for h in (self.cfg.persona.hosts or []) if h.get("name")]
        return hs if len(hs) >= 2 else []

    # ---------- 提示词 ----------

    def _dialog_system_prompt(self, hosts: list[dict], use_tags: bool) -> str:
        from .llm import DEFAULT_BANNED, EMOTION_TAGS

        p = self.cfg.persona
        head = [f"你们是一档中文电台节目《{p.show}》的两位主持人，在{p.city}。"]
        for h in hosts:
            head.append(f"{h['name']}：{h.get('style') or '语气自然，说话随意。'}")
        head += [
            "",
            "对话规则：",
            "1. 互相接话：一个人说完，另一个人必须接住（同意、补充、打趣、拆台、追问都行），不是各说各的。",
            "2. 每人一次只说一两句，短句、口语，可以有停顿感（逗号、句号、省略号）。",
            "3. 不许编造事实：不虚构歌手生平、奖项、销量、榜单、年份；年份和专辑只能用我给你的信息。",
            "4. 歌名念完整：中文照抄，英文保留原文，不要截断、不要硬翻。",
            "5. 禁用这些腔调：" + "、".join(DEFAULT_BANNED + list(p.banned or [])) + "。",
            "6. 不要旁白、不要动作描写、不要括号说明、不要 emoji、不要 markdown。",
            "7. 必须说到点上：每段至少有一句只属于这首歌/这位歌手的具体内容——比如歌名里的意象或字面意思、曲风与编曲质感（钢琴/吉他/鼓点/合成器/弦乐、节奏快慢）、专辑或年份（只能用我给的信息）、最适合听的场景或心情；"
            "严禁放之四海而皆准的套话，例如「唱进了心里」「旋律一响回忆就涌上来」「每一句都很有感觉」「让人沉醉」「太治愈了」——这种说了等于没说的句子不要出现。",
            "8. 要有具体细节和个人口味：可以明确说喜欢哪一点、不太吃哪一套，两位主持人观点可以不一样（一个喜欢一个拆台），不要互相捧场式附和。",
            "9. 可以呼应上一首（同一歌手/同一时代/同一个主题）做对比或延续；可以拿歌名的字面意思开个小玩笑（别硬玩梗）。",
        ]
        if use_tags:
            head.append("10. 允许在**其中一句的最开头**放一个情感标签（如 [sighs]），只能从这些里选："
                        + " ".join(f"[{t}]" for t in sorted(EMOTION_TAGS))
                        + "；整段对话最多一个，别每段都用。")
        head += [
            "",
            "输出格式：每行一句，以说话人名字开头，加中文冒号。例如：",
            f"{hosts[0]['name']}：这个点还醒着的，多半是有心事。",
            f"{hosts[1]['name']}：也可能只是舍不得关掉这首歌。",
            "只输出对话行，不要解释、不要编号。",
        ]
        return NL.join(head)

    # ---------- 生成 ----------

    def write_dialog(self, kind: str, prev: list[Track], nxt: Track | None,
                     now: datetime.datetime | None = None,
                     allow_tags: bool | None = None) -> list[tuple[int, str]]:
        from .llm import DIALOG_SPEC, _time_label, _weekday

        hosts = self.hosts()
        if not hosts:
            return [(0, self.write(kind, prev, nxt, now=now, allow_tags=allow_tags))]
        now = now or datetime.datetime.now()
        want_tags = self.use_tags if allow_tags is None else (self.use_tags and allow_tags)
        n_min, n_max, (c_lo, c_hi), desc = DIALOG_SPEC[kind]
        # 句数范围可由配置覆盖（[radio] talk_lines_min/max、long_lines_min/max）
        if kind in ("open", "link"):
            n_min = max(1, int(getattr(self.cfg.radio, "talk_lines_min", n_min) or n_min))
            n_max = max(n_min, int(getattr(self.cfg.radio, "talk_lines_max", n_max) or n_max))
        elif kind == "long":
            n_min = max(2, int(getattr(self.cfg.radio, "long_lines_min", n_min) or n_min))
            n_max = max(n_min, int(getattr(self.cfg.radio, "long_lines_max", n_max) or n_max))

        user = [f"当前时间：{_time_label(now)}，{_weekday(now)}。"]
        if prev:
            user.append(f"刚刚播完：{prev[-1].display}。")
        if nxt is not None:
            bits = []
            if nxt.year:
                bits.append(f"{nxt.year}年")
            if nxt.album:
                bits.append(f"专辑《{nxt.album}》")
            if getattr(nxt, "genre", ""):
                bits.append(f"风格标签：{nxt.genre}")
            if getattr(nxt, "duration", 0):
                d = int(nxt.duration)
                bits.append(f"时长 {d // 60}:{d % 60:02d}")
            meta = ("（" + "，".join(bits) + "）") if bits else ""
            user.append(f"接下来要播：{nxt.display}{meta}。")
        user.append(f"任务：{desc}。")
        user.append(f"行数 {n_min} 到 {n_max} 行，每行 {c_lo} 到 {c_hi} 个字；两个人轮流说，别一个人连说三句。")
        if self.recent:
            user.append("最近说过这些，别重复：" + " / ".join(self.recent[-3:]))

        messages = [
            {"role": "system", "content": self._dialog_system_prompt(hosts, want_tags)},
            {"role": "user", "content": NL.join(user)},
        ]
        for model, mt in ((self.cfg.llm.model, max(self.cfg.llm.max_tokens, 700)),
                          (self.cfg.llm.fallback_model, 1400)):
            if not model:
                continue
            try:
                raw = self._call(model, messages, mt)
            except Exception:
                raw = ""
            lines = self._parse_dialog(raw, hosts, n_max, c_hi, want_tags)
            if lines:
                self.recent.append(" ".join(t for _, t in lines))
                if len(self.recent) > 12:
                    self.recent.pop(0)
                return lines
        return [(0, self.fallback(kind, nxt, now))]

    # ---------- 念听众来信 ----------

    def write_letter_dialog(self, letter, track, prev: list[Track] | None = None,
                            allow_tags: bool | None = None) -> list[tuple[int, str]]:
        from .letters import letter_brief

        hosts = self.hosts()
        if not hosts:
            return []
        want_tags = self.use_tags if allow_tags is None else (self.use_tags and allow_tags)
        brief = letter_brief(letter, track)
        nxt_hint = ""
        if track is not None:
            nxt_hint = f"下面要放的是：《{track.title}》" + (f"— {track.artist}" if track.artist else "") + "。"
        user = [
            "这次要念一封听众来信。",
            brief,
            nxt_hint,
            "",
            "任务：",
            f"1. {hosts[0]['name']} 先念出来信：保留署名" + (f"和城市" if letter.city else "")
            + "，可以口语化、可以删掉啰嗦的地方，但别改意思、别添细节。",
            f"2. {hosts[1]['name']} 接一句真实反应：可以共情、可以打趣、也可以替别的听众问一句。",
            "3. 最后引出下面这首歌：歌名照抄我给的那一首，不要换、不要编。",
            "4. 整段只允许出现「点歌的那首」和「下面那首」这两个歌名，别提任何其他歌名或歌手。",
            "5. 念信的部分最多连说两句，之后交给搭档接话。",
            "行数 5 到 7 行，每行 8 到 45 个字，两个人轮流说。",
        ]
        messages = [
            {"role": "system", "content": self._dialog_system_prompt(hosts, want_tags)
             + NL + NL + "这一段的特别要求：你们在念听众来信，语气要比平时更近、更随意一点。"},
            {"role": "user", "content": NL.join(user)},
        ]
        for model, mt in ((self.cfg.llm.model, max(self.cfg.llm.max_tokens, 700)),
                          (self.cfg.llm.fallback_model, 1400)):
            if not model:
                continue
            try:
                raw = self._call(model, messages, mt)
            except Exception:
                raw = ""
            lines = self._parse_dialog(raw, hosts, 7, 45, want_tags)
            if lines:
                self.recent.append(" ".join(t for _, t in lines))
                if len(self.recent) > 12:
                    self.recent.pop(0)
                return lines
        return []

    # ---------- 解析 ----------

    @staticmethod
    def _parse_dialog(raw: str, hosts: list[dict], n_max: int, c_hi: int,
                      keep_tag: bool) -> list[tuple[int, str]]:
        if not raw:
            return []
        from .llm import DJWriter

        names = [h["name"] for h in hosts]
        out: list[tuple[int, str]] = []
        for line in raw.splitlines():
            line = line.strip().lstrip("*#> ").strip()
            if not line:
                continue
            idx, rest = -1, line
            for i, nm in enumerate(names):
                if line.startswith(nm) and len(line) > len(nm):
                    tail = line[len(nm):].lstrip()
                    if tail[:1] in ("：", ":"):
                        idx, rest = i, tail[1:]
                        break
            if idx < 0:
                for i, nm in enumerate(names):
                    pos = line.find(nm)
                    if 0 <= pos <= 8:
                        idx, rest = i, line[pos + len(nm):].lstrip("：: ")
                        break
            if idx < 0:
                continue
            txt = DJWriter.sanitize(rest, c_hi, keep_tag and not out)
            if not txt:
                continue
            if len(txt) < 4 and out:
                continue          # "嗯。""那正好。"这种半句，单独成行太碎，直接并掉
            if len(out) >= 2 and out[-1][0] == out[-2][0] == idx:
                idx = (idx + 1) % len(hosts)     # 别让一个人连说三句
            out.append((idx, txt))
            if len(out) >= n_max:
                break
        return out
