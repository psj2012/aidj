"""离线导出：把一段节目（当前配置、N 首）渲染成 mp3 / wav。

不需要声卡：用 Radio.run(..., realtime=False) 走同一条「选歌 → 写词 → TTS → 混音」流水线，
把混音块攒在内存里拼接，落盘后优先用 ffmpeg 转 192k mp3。
"""
from __future__ import annotations

import datetime
import shutil
import subprocess
from pathlib import Path

import numpy as np


def export_show(radio, tracks_n: int = 3) -> Path:
    from .engine import Radio
    from .library import Sequencer
    from .llm import DJWriter
    from .mixer import write_wav_float

    cfg = radio.cfg
    n = max(1, min(10, int(tracks_n or 3)))
    seq = Sequencer(radio.all_tracks, cfg.radio.mode, cfg.radio.no_repeat_window)
    use_tags = bool(cfg.radio.emotion_tags) and bool(getattr(radio.tts, "supports_tags", False))
    writer = DJWriter(cfg, use_tags=use_tags)
    r = Radio(cfg, seq, writer, radio.tts)

    chunks: list[np.ndarray] = []

    def sink(block) -> None:
        chunks.append(np.array(block, dtype=np.float32, copy=True))

    old_announce = cfg.radio.announce
    cfg.radio.announce = False
    try:
        r.run(sink, stop_after_tracks=n, realtime=False, verbose=False)
    finally:
        cfg.radio.announce = old_announce

    data = np.concatenate(chunks) if chunks else np.zeros((1, 2), dtype=np.float32)
    out_dir = (Path(cfg.path).parent if cfg.path else Path(".")) / "out" / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    wav = out_dir / f"show_{stamp}.wav"
    write_wav_float(str(wav), data, r.sr)

    if shutil.which("ffmpeg"):
        mp3 = wav.with_suffix(".mp3")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "192k", str(mp3)],
                check=True, timeout=300,
            )
            try:
                wav.unlink()
            except OSError:
                pass
            return mp3
        except Exception:
            pass  # 转换失败就留 wav
    return wav
