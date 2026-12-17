"""歌词获取：内嵌标签 / 同名 .lrc 文件 / 网易云在线 三路兜底（带本地缓存）。

对前端只暴露一个入口：
    get_lyrics(title, artist="", path="") -> {"lrc": str, "synced": bool,
                                             "source": "embedded|lrc_file|netease|none",
                                             "title": ..., "artist": ...}
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_TS_RE = re.compile(r"\[\d{1,2}:\d{2}(?:[.:]\d{1,3})?\]")
_NEG_TTL = 24 * 3600  # 在线搜不到：24h 内不重复请求


def _cache_dir() -> Path:
    base = os.environ.get("AIDJ_LYRICS_CACHE") or os.path.join(
        os.environ.get("APPDATA") or str(Path.home()), "aidj", "lyrics_cache"
    )
    p = Path(base)
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return p


def _cache_path(title: str, artist: str) -> Path:
    key = hashlib.sha1(f"{title.strip().lower()}|{artist.strip().lower()}".encode("utf-8")).hexdigest()[:20]
    return _cache_dir() / f"{key}.json"


def _norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[\(（\[【].*?[\)）\]】]", "", s)          # 去括号附注：Live / 25周年纪念版
    s = re.sub(r"[\s\-_·•.,，。'\"’“”!！?？]", "", s)
    return s.strip()


def _tag_text(val) -> str:
    """把 mutagen 的标签值（str / list / frame 对象）抠成纯文本。"""
    t = getattr(val, "text", val)
    if isinstance(t, (list, tuple)):
        t = "\n".join(str(x) for x in t)
    return str(t).strip() if t else ""


def embedded_lyrics(path: str) -> tuple[str, str]:
    """读音频文件内嵌歌词 → (lrc, album)。拿不到返回 ("", album)。"""
    if not path or not os.path.isfile(path):
        return "", ""
    album = ""
    try:
        from mutagen import File as MutagenFile

        f = MutagenFile(path)
        if f is None:
            return "", ""
        tags = getattr(f, "tags", None) or {}
        try:
            info = getattr(f, "info", None)
            if info is not None and getattr(info, "length", None):
                pass
        except Exception:
            pass
        # 优先：USLT（同步歌词文本）/ LYRICS 自定义标签
        candidates: list[str] = []
        for key in tags.keys():
            ks = str(key).upper()
            is_lyric_key = (
                ks.startswith("USLT")
                or ks.startswith("SYLT")
                or ks in ("LYRICS", "LYRIC", "©LYR", "UNSYNCEDLYRICS", "LYRICS-XXX")
                or "LYRICS" in ks
            )
            if not is_lyric_key:
                continue
            txt = _tag_text(tags[key])
            if len(txt) >= 8:
                candidates.append(txt)
        # 顺带拿一下专辑名（给在线搜索加分，不单独返回）
        for k in ("TALB", "album", "ALBUM", "©alb"):
            if k in tags:
                album = _tag_text(tags[k])
                break
        candidates.sort(key=len, reverse=True)
        return (candidates[0] if candidates else ""), album
    except Exception:
        return "", album


def sidecar_lyrics(path: str) -> str:
    """同目录同名 .lrc（也接受 .LRC / .txt）"""
    if not path:
        return ""
    p = Path(path)
    for suf in (".lrc", ".LRC", ".txt"):
        cand = p.with_suffix(suf)
        try:
            if cand.is_file():
                txt = cand.read_text(encoding="utf-8", errors="replace").strip()
                if len(txt) >= 2:
                    return txt
        except OSError:
            continue
    return ""


def _http_get(url: str, timeout: float = 6.0) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Referer": "https://music.163.com/",
            "Accept": "application/json,text/plain,*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _netease_search(title: str, artist: str) -> list[dict]:
    q = f"{title} {artist}".strip()
    if not q:
        return []
    url = "https://music.163.com/api/search/get/web?" + urllib.parse.urlencode(
        {"s": q, "type": 1, "limit": 6, "offset": 0}
    )
    data = json.loads(_http_get(url))
    songs = ((data.get("result") or {}).get("songs")) or []
    # 打分：歌名匹配 100 + 歌手匹配 40；完全一致加分
    nt, na = _norm(title), _norm(artist)
    scored: list[tuple[int, dict]] = []
    for s in songs:
        st = _norm(s.get("name", ""))
        sa = _norm(" ".join(a.get("name", "") for a in (s.get("artists") or []) if isinstance(a, dict)))
        score = 0
        if st == nt:
            score += 100
        elif nt and (nt in st or st in nt):
            score += 60
        if na and (na in sa or sa in na):
            score += 40
        scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    return [s for sc, s in scored if sc >= 40][:3]


def _netease_lyric(song_id: int) -> str:
    url = f"https://music.163.com/api/song/lyric?id={song_id}&lv=1&kv=1&tv=-1"
    data = json.loads(_http_get(url))
    return ((data.get("lrc") or {}).get("lyric") or "").strip()


def _is_synced(lrc: str) -> bool:
    return bool(_TS_RE.search(lrc or ""))


def _clean(lrc: str) -> str:
    # 网易云没歌词时常返回 "纯音乐，请欣赏" 之类的占位
    if lrc and not _TS_RE.search(lrc) and len(lrc) < 20 and ("纯音乐" in lrc or "没有" in lrc):
        return ""
    return lrc


def _online_lyrics(title: str, artist: str) -> tuple[str, str]:
    """联网取歌词：先命中率最高的歌，逐首取词；返回 (lrc, source)。"""
    try:
        hits = _netease_search(title, artist)
    except Exception:
        return "", ""
    for s in hits:
        try:
            lrc = _clean(_netease_lyric(int(s["id"])))
        except Exception:
            continue
        if lrc:
            return lrc, "netease"
    return "", ""


def get_lyrics(title: str, artist: str = "", path: str = "", allow_online: bool = True) -> dict:
    """歌词主入口。本地优先（内嵌 → 同名 .lrc），再查缓存/联网。"""
    out = {"lrc": "", "synced": False, "source": "none", "title": title or "", "artist": artist or ""}

    # 1) 内嵌标签
    emb, album = embedded_lyrics(path)
    if emb:
        out.update(lrc=emb, synced=_is_synced(emb), source="embedded")
        return out

    # 2) 同名 .lrc 文件
    side = sidecar_lyrics(path)
    if side:
        out.update(lrc=side, synced=_is_synced(side), source="lrc_file")
        return out

    if not (title or "").strip():
        return out

    # 3) 缓存
    cp = _cache_path(title, artist)
    try:
        if cp.is_file():
            c = json.loads(cp.read_text(encoding="utf-8"))
            lrc = _clean(c.get("lrc", ""))
            if lrc:
                out.update(lrc=lrc, synced=_is_synced(lrc), source="netease")
                return out
            if time.time() - float(c.get("ts", 0)) < _NEG_TTL:
                return out
    except Exception:
        pass

    if not allow_online:
        return out

    # 4) 在线（网易云）
    lrc, src = _online_lyrics(title, artist)
    try:
        cp.write_text(
            json.dumps({"lrc": lrc, "title": title, "artist": artist, "ts": time.time()}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
    if lrc:
        out.update(lrc=lrc, synced=_is_synced(lrc), source=src or "netease")
    return out


if __name__ == "__main__":  # 手动调试：python -m aidj.lyrics "晴天" "周杰伦"
    import sys

    t = sys.argv[1] if len(sys.argv) > 1 else "晴天"
    a = sys.argv[2] if len(sys.argv) > 2 else "周杰伦"
    res = get_lyrics(t, a)
    print(f"source={res['source']} synced={res['synced']} chars={len(res['lrc'])}")
    print(res["lrc"][:600])
