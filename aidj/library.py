"""曲库扫描与播放顺序生成。

设计目标：
- 不依赖任何音乐服务器（Navidrome/Jellyfin 都不需要），直接吃本地目录。
- 标签读不到时退化为文件名解析（"歌手 - 歌名"）。
- 顺序生成有三种模式：shuffle / order / smart（同歌手同年代优先，模拟电台不跳脱的听感）。
"""
from __future__ import annotations

import dataclasses
import os
import random
import re
from pathlib import Path

AUDIO_EXT = {".mp3", ".flac", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".wma", ".ape", ".aiff"}


@dataclasses.dataclass
class Track:
    path: str
    title: str
    artist: str = ""
    album: str = ""
    genre: str = ""
    year: int = 0
    duration: float = 0.0

    @property
    def display(self) -> str:
        if self.artist:
            return f"《{self.title}》— {self.artist}"
        return f"《{self.title}》"

    @property
    def key(self) -> str:
        return f"{self.artist}::{self.title}"


def _parse_name(stem: str) -> tuple[str, str]:
    for sep in (" - ", "-", "–", "—"):
        if sep in stem:
            a, b = stem.split(sep, 1)
            a, b = a.strip(), b.strip()
            if a and b:
                return b, a          # 常见命名 "歌手 - 歌名"
    return stem.strip(), ""


def _fix_mojibake(s: str) -> str:
    """老 mp3 的 ID3 常用 GBK 存中文，mutagen 按 latin-1 解出来就是乱码，这里还原。"""
    if not s:
        return s
    try:
        raw = s.encode("latin-1")
    except UnicodeEncodeError:
        return s
    for enc in ("gbk", "big5", "utf-8"):
        try:
            fixed = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        bad = any(ch in fixed for ch in "ÃÂËÌÎÐÑ£")
        has_cjk = any("一" <= ch <= "鿿" for ch in fixed)
        has_punct = any(ch in fixed for ch in "（）《》、，。：；")
        if not bad and (has_cjk or has_punct):
            return fixed
    return s


def _read_tags(path: str) -> Track:
    stem = Path(path).stem
    title, artist = _parse_name(stem)
    album, genre, year, duration = "", "", 0, 0.0
    try:
        import mutagen

        f = mutagen.File(path, easy=True)
        if f is not None:
            def first(k: str) -> str:
                v = f.get(k)
                if isinstance(v, list) and v:
                    return str(v[0]).strip()
                return str(v).strip() if v else ""

            title = _fix_mojibake(first("title")) or title
            artist = _fix_mojibake(first("artist")) or artist
            album = _fix_mojibake(first("album"))
            genre = _fix_mojibake(first("genre"))
            y = first("date")[:4]
            year = int(y) if y.isdigit() else 0
            duration = float(getattr(getattr(f, "info", None), "length", 0) or 0)
    except Exception:
        pass
    return Track(path=path, title=title, artist=artist, album=album,
                 genre=genre, year=year, duration=duration)


def scan(root: str | os.PathLike, on_progress=None) -> list[Track]:
    files: list[str] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            if Path(fn).suffix.lower() in AUDIO_EXT:
                files.append(os.path.join(dirpath, fn))
    files.sort()
    tracks: list[Track] = []
    for i, p in enumerate(files):
        if on_progress and i % 20 == 0:
            on_progress(i, len(files))
        tracks.append(_read_tags(p))
    return tracks


def scan_many(roots: list[str], on_progress=None, warn=print) -> list[Track]:
    """合并多个目录，按真实路径去重；不存在的目录只警告不中断（移动硬盘没插也能开播）。"""
    seen: set[str] = set()
    merged: list[Track] = []
    for root in roots:
        if not root:
            continue
        if not os.path.isdir(root):
            warn(f"  [跳过] 目录不存在：{root}")
            continue
        got = scan(root, on_progress=on_progress)
        added = 0
        for t in got:
            key = os.path.normcase(os.path.abspath(t.path))
            if key in seen:
                continue
            seen.add(key)
            merged.append(t)
            added += 1
        warn(f"  {root}  →  {added} 首" + (f"（跳过重复 {len(got) - added}）" if added < len(got) else ""))
    return merged


class Sequencer:
    """生成下一首。shuffle 无放回；smart 偏向同歌手/同年代/同类型。"""

    def __init__(self, tracks: list[Track], mode: str = "shuffle",
                 no_repeat_window: int = 30, rng: random.Random | None = None):
        if not tracks:
            raise ValueError("曲库为空：目录里没有可播放的音频文件")
        self.tracks = list(tracks)
        self.mode = mode
        self.window = max(1, no_repeat_window)
        self.rng = rng or random.Random()
        self._order = list(range(len(self.tracks)))
        if mode == "order":
            self._order.sort(key=lambda i: (self.tracks[i].album, self.tracks[i].path))
        else:
            self.rng.shuffle(self._order)
        self._pos = 0
        self.recent: list[str] = []

    def next(self, after: Track | None = None) -> Track:
        if self.mode == "smart" and after is not None:
            t = self._pick_smart(after)
        else:
            t = self._pick_walk()
        self.recent.append(t.key)
        if len(self.recent) > self.window:
            self.recent.pop(0)
        return t

    def _pick_walk(self) -> Track:
        if self._pos >= len(self._order):
            # 一轮放完，重新洗牌（order 模式除外）
            if self.mode != "order":
                self.rng.shuffle(self._order)
            self._pos = 0
        idx = self._order[self._pos]
        self._pos += 1
        t = self.tracks[idx]
        if self.mode != "order" and t.key in self.recent and len(self.tracks) > self.window:
            return self._pick_walk()
        return t

    def _pick_smart(self, after: Track) -> Track:
        pool = [t for t in self.tracks if t.key not in self.recent and t.key != after.key]
        if not pool:
            pool = [t for t in self.tracks if t.key != after.key] or self.tracks
        def score(t: Track) -> float:
            s = self.rng.random() * 0.45
            if after.artist and t.artist == after.artist:
                s -= 0.55
            if after.genre and t.genre == after.genre:
                s -= 0.25
            if after.year and t.year and abs(t.year - after.year) <= 5:
                s -= 0.2
            return s
        return min(pool, key=score)


def total_seconds(tracks: list[Track]) -> float:
    return sum(t.duration for t in tracks)
