"""命令行入口。

    python -m aidj scan     --dir "D:/Music"                 列出曲库
    python -m aidj play     --dir "D:/Music"                 实时播放（电台模式）
    python -m aidj render   --dir "D:/Music" --tracks 3      离线渲染成 wav 试听
    python -m aidj voice    --text "试音" --out out/a.wav    合成一句，检查音色
    python -m aidj voice-samples                             生成 6 个候选音色样本
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import config as config_mod
from .engine import Radio
from .library import Sequencer, scan_many
from .llm import DJWriter
from .mixer import BLOCK, SR, decode_audio, write_wav_float
from .tts import TARGET_SR, make_tts, wav_bytes


def _load_cfg(path: str | None, require_key: bool = True):
    cfg = config_mod.load(path)
    if require_key and not cfg.llm.api_key:
        sys.exit("config.toml 里没有 llm.api_key，先填上再跑。")
    return cfg


def _tracks(cfg, args):
    # --dir 可以给多次；不给就用 config.toml 里的 music_dirs / music_dir
    dirs = list(getattr(args, "dir", None) or [])
    if not dirs:
        dirs = list(cfg.radio.music_dirs or [])
        if cfg.radio.music_dir:
            dirs.insert(0, cfg.radio.music_dir)
    dirs = [d for d in dirs if d]
    if not dirs:
        sys.exit("没有指定音乐目录：用 --dir \"D:/Music\"，或在 config.toml 里填 radio.music_dir / music_dirs")
    print("扫描曲库：")
    t0 = time.monotonic()
    tracks = scan_many(dirs, on_progress=lambda i, n: None)
    print(f"  合计 {len(tracks)} 首，用时 {time.monotonic() - t0:.1f}s")
    if not tracks:
        sys.exit("这些目录里没有可播放的音频文件。")
    return tracks


def cmd_scan(args) -> None:
    cfg = _load_cfg(args.config)
    tracks = _tracks(cfg, args)
    total = sum(t.duration for t in tracks)
    print(f"\n共 {len(tracks)} 首，总时长约 {total / 3600:.1f} 小时")
    for t in tracks[: args.limit]:
        print(f"  {t.display:40s} {t.duration / 60:5.1f}min  {os.path.basename(t.path)}")


def _engine(cfg):
    from .tts_providers import build_engine
    return build_engine(cfg.tts.engine, cfg)


def cmd_play(args) -> None:
    import sounddevice as sd

    cfg = _load_cfg(args.config)
    if args.mode:
        cfg.radio.mode = args.mode
    if args.clip:
        cfg.radio.clip = args.clip
    tracks = _tracks(cfg, args)
    tts = _engine(cfg)
    print(f"语音引擎：{getattr(tts, 'label', tts.name)} · 主持人：{cfg.persona.name}《{cfg.persona.show}》")
    print(f"模式：{cfg.radio.mode} · 每 {cfg.radio.long_every} 首一段长口播 · 交叉淡化 {cfg.radio.crossfade}s")
    print("按 Ctrl+C 停止。正在准备开场口播（首次加载语音模型，约 6-10 秒）……\n")

    seq = Sequencer(tracks, cfg.radio.mode, cfg.radio.no_repeat_window)
    radio = Radio(cfg, seq, DJWriter(cfg, use_tags=cfg.radio.emotion_tags and getattr(tts, "supports_tags", False)), tts)

    device = args.device
    stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32",
                             blocksize=BLOCK, device=device)
    stream.start()
    try:
        radio.run(stream.write, stop_after_tracks=args.tracks or None, realtime=False)
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        try:
            stream.abort(ignore_errors=True)
        except Exception:
            pass
        try:
            stream.close(ignore_errors=True)
        except Exception:
            pass


def cmd_render(args) -> None:
    cfg = _load_cfg(args.config)
    if args.mode:
        cfg.radio.mode = args.mode
    if args.clip:
        cfg.radio.clip = args.clip
    tracks = _tracks(cfg, args)
    tts = _engine(cfg)
    seq = Sequencer(tracks, cfg.radio.mode, cfg.radio.no_repeat_window)
    radio = Radio(cfg, seq, DJWriter(cfg, use_tags=cfg.radio.emotion_tags and getattr(tts, "supports_tags", False)), tts)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    blocks: list[np.ndarray] = []
    t0 = time.monotonic()

    def sink(block: np.ndarray) -> None:
        blocks.append(block.copy())

    print("\n开始渲染（不需要声卡，纯离线）……")
    radio.run(sink, stop_after_tracks=args.tracks, realtime=False)
    data = np.concatenate(blocks, axis=0) if blocks else np.zeros((0, 2), np.float32)
    write_wav_float(str(out), data, SR)
    print(f"\n渲染完成：{out}  时长 {data.shape[0] / SR / 60:.1f} 分钟，用时 {time.monotonic() - t0:.1f}s")


def cmd_voice(args) -> None:
    cfg = _load_cfg(args.config)
    tts = _engine(cfg)
    mono = tts.synth(args.text)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    import wave

    pcm = (np.clip(mono, -1, 1) * 32767).astype("<i2")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TARGET_SR)
        w.writeframes(pcm.tobytes())
    print(f"已生成 {out}（{mono.size / TARGET_SR:.1f}s，音色 {tts.name}/sid={cfg.tts.sid}）")


def cmd_voice_samples(args) -> None:
    cfg = _load_cfg(args.config)
    tts = _engine(cfg)
    inner = getattr(tts, "engine", tts)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    text = args.text
    sids = [int(x) for x in args.sids.split(",")] if args.sids else [58, 60, 62, 66, 3, 11]
    import wave

    for sid in sids:
        if not hasattr(inner, "cfg"):
            sys.exit("当前 TTS 引擎不支持切换 sid（只有 kokoro 支持），改 config.toml 的 tts.sid 或用 --sids")
        old = inner.cfg.sid
        inner.cfg.sid = sid
        mono = tts.synth(text)
        p = outdir / f"voice_{sid:03d}.wav"
        pcm = (np.clip(mono, -1, 1) * 32767).astype("<i2")
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TARGET_SR)
            w.writeframes(pcm.tobytes())
        inner.cfg.sid = old
        print(f"  {p}  ({mono.size / TARGET_SR:.1f}s)")


def _watch_parent_pid() -> None:
    """桌面壳通过 AIDJ_PARENT_PID 告诉引擎自己的 pid。壳一旦退出（正常/崩溃/被杀），
    引擎在 2 秒内自行退出，避免孤儿进程"没界面没图标但音乐还在响"。"""
    pid_s = os.environ.get("AIDJ_PARENT_PID")
    if not pid_s:
        return
    try:
        pid = int(pid_s)
    except ValueError:
        return

    def _run() -> None:
        if os.name == "nt":
            import ctypes

            k32 = ctypes.windll.kernel32
            SYNCHRONIZE = 0x00100000
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = k32.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                os._exit(0)
            while True:
                if k32.WaitForSingleObject(h, 2000) == 0:
                    os._exit(0)
        else:
            while True:
                try:
                    os.kill(pid, 0)
                except OSError:
                    os._exit(0)
                time.sleep(2)

    threading.Thread(target=_run, name="parent-watch", daemon=True).start()


def cmd_serve(args) -> None:
    """本地 WebSocket 控制面（桌面 App 的 sidecar 入口）。"""
    _watch_parent_pid()
    # 首次启动可能还没密钥：serve 不能因为缺 key 就退出，要先把服务起起来让前端弹「首次配置」
    cfg = _load_cfg(args.config, require_key=False)
    if args.mode:
        cfg.radio.mode = args.mode
    if args.clip:
        cfg.radio.clip = args.clip
    tracks = _tracks(cfg, args)
    try:
        tts = _engine(cfg)
    except Exception as exc:
        # 首次启动可能还没豆包 key：不能因此让引擎起不来（前端要连上才能弹配置窗）
        print(f"[配置] 当前 TTS 引擎暂不可用（{exc}），先用 edge 兜底")
        from .tts_providers import build_engine
        try:
            tts = build_engine("edge", cfg)
        except Exception:
            tts = build_engine("sapi", cfg)
    seq = Sequencer(tracks, cfg.radio.mode, cfg.radio.no_repeat_window)
    radio = Radio(cfg, seq, DJWriter(cfg, use_tags=cfg.radio.emotion_tags and getattr(tts, "supports_tags", False)), tts)

    stream = None
    if args.mute:
        def sink(block):
            time.sleep(0.05)
    else:
        import sounddevice as sd
        stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32", blocksize=BLOCK, device=args.device)
        stream.start()
        sink = stream.write

    radio.start(sink, verbose=True)
    from .server import serve
    try:
        serve(radio, port=args.port, token=args.token or "")
    except KeyboardInterrupt:
        pass
    finally:
        radio.stop()
        if stream is not None:
            try:
                stream.abort(ignore_errors=True)
                stream.close(ignore_errors=True)
            except Exception:
                pass


def cmd_letters(args) -> None:
    from .letters_cli import run_letters
    run_letters(args, _load_cfg(args.config), _tracks)


def cmd_bench_tts(args) -> None:
    """同一句话跑多家引擎，量延迟、算 RTF、落 wav，方便盲听。"""
    import json
    import random
    import time
    import wave

    cfg = _load_cfg(args.config)
    from .tts_providers import build_engine, configured

    if getattr(args, "voice", ""):
        for name in ("volc3", "volc"):
            block = cfg.raw.setdefault("tts", {}).setdefault(name, {})
            block["voice_id"] = args.voice
            block["voice"] = args.voice

    names = [n.strip() for n in (args.engines or "").split(",") if n.strip()] or configured(cfg)
    text = args.text
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    print(f"测试句：{text}（{len(text)} 字）")
    print(f"引擎：{', '.join(names)}\n")

    order = list(range(len(names)))
    if args.blind:
        random.shuffle(order)

    rows, mapping = [], {}
    for idx, name in zip(order, names):
        try:
            t0 = time.monotonic()
            eng = build_engine(name, cfg)
            audio = eng.synth(text)
            dt = time.monotonic() - t0
        except Exception as exc:
            print(f"  ✗ {name:10s} {type(exc).__name__}: {str(exc)[:110]}")
            rows.append({"engine": name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        dur = audio.size / TARGET_SR
        rms = 20 * np.log10(max(1e-9, float(np.sqrt((audio.astype(np.float64) ** 2).mean()))))
        peak = 20 * np.log10(max(1e-9, float(np.abs(audio).max())))
        fname = f"sample_{idx:02d}.wav" if args.blind else f"{name}.wav"
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
        with wave.open(str(outdir / fname), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TARGET_SR)
            w.writeframes(pcm.tobytes())
        mapping[fname] = {"engine": name, "label": getattr(eng, "label", name)}
        rows.append({"engine": name, "label": getattr(eng, "label", name), "file": fname,
                     "seconds": round(dt, 2), "audio": round(dur, 2),
                     "rtf": round(dt / dur, 2) if dur else None,
                     "chars_per_sec": round(len(text) / dt, 1) if dt else None,
                     "rms_db": round(rms, 1), "peak_db": round(peak, 1)})
        print(f"  ✓ {name:10s} {dt:5.2f}s 语音 {dur:5.1f}s  RTF {dt / dur:4.2f}  → {fname}")

    ok = [r for r in rows if "error" not in r]
    if ok:
        print("\n| 引擎 | 耗时 | 语音 | RTF | 字/秒 | 峰值 |")
        print("|---|---|---|---|---|---|")
        for r in ok:
            print(f"| {r.get('label', r['engine'])} | {r['seconds']}s | {r['audio']}s | {r['rtf']} | "
                  f"{r['chars_per_sec']} | {r['peak_db']}dB |")
    (outdir / "results.json").write_text(
        json.dumps({"text": text, "blind": args.blind, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    if args.blind:
        (outdir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n盲听：先只听 {outdir} 里的 sample_*.wav，猜完再看 mapping.json")
    print(f"\n结果写到 {outdir / 'results.json'}")


def _utf8_stdio() -> None:
    """Windows 下由 cmd / Explorer 拉起的进程，stdout 默认是 GBK（cp936）；
    统一成 UTF-8，避免中文输出在管道里乱码或抛 UnicodeEncodeError。"""
    for name in ("stdout", "stderr"):
        s = getattr(sys, name, None)
        if s is None or not hasattr(s, "reconfigure"):
            continue
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> None:
    _utf8_stdio()
    p = argparse.ArgumentParser("aidj", description="本地曲库 AI 电台")
    p.add_argument("--config", default=None, help="config.toml 路径")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="扫描曲库")
    s.add_argument("--dir", action="append", help="音乐目录，可给多次")
    s.add_argument("--limit", type=int, default=40)
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("play", help="实时播放")
    s.add_argument("--dir", action="append", help="音乐目录，可给多次")
    s.add_argument("--mode", choices=["shuffle", "order", "smart"])
    s.add_argument("--clip", type=float, default=0.0, help="每首只播前 N 秒（调试）")
    s.add_argument("--tracks", type=int, default=0, help="播完 N 首自动停")
    s.add_argument("--device", type=int, default=None, help="声卡索引（sounddevice 编号）")
    s.set_defaults(func=cmd_play)

    s = sub.add_parser("render", help="离线渲染成 wav（不用声卡）")
    s.add_argument("--dir", action="append", help="音乐目录，可给多次")
    s.add_argument("--mode", choices=["shuffle", "order", "smart"])
    s.add_argument("--clip", type=float, default=0.0)
    s.add_argument("--tracks", type=int, default=3)
    s.add_argument("--out", default="out/preview.wav")
    s.set_defaults(func=cmd_render)

    s = sub.add_parser("voice", help="合成一句试音")
    s.add_argument("--text", default="晚上好，这里是夜航船，我是阿哲。")
    s.add_argument("--out", default="out/voice.wav")
    s.set_defaults(func=cmd_voice)

    s = sub.add_parser("voice-samples", help="生成多音色试听样本")
    s.add_argument("--text", default="刚过一点。张靓颖这首九万字唱得人心里发沉，换首老歌透透气，二零零三年，周杰伦的晴天。")
    s.add_argument("--sids", default="")
    s.add_argument("--outdir", default="out/voices")
    s.set_defaults(func=cmd_voice_samples)

    s = sub.add_parser("serve", help="本地 WebSocket 服务（桌面 App 的 sidecar）")
    s.add_argument("--config", default=None, help="config.toml 路径（默认自动找）")
    s.add_argument("--dir", action="append", help="音乐目录，可给多次")
    s.add_argument("--mode", choices=["shuffle", "order", "smart"])
    s.add_argument("--port", type=int, default=0, help="0 = 自动挑空闲端口")
    s.add_argument("--token", default="", help="留空自动生成，启动时打印在 READY 行")
    s.add_argument("--mute", action="store_true", help="不出声（无设备/测试用）")
    s.add_argument("--device", type=int, default=None)
    s.add_argument("--clip", type=float, default=0.0)
    s.set_defaults(func=cmd_serve)

    s = sub.add_parser("letters", help="听众来信：生成 / 查看 / 手写")
    s.add_argument("--dir", action="append", help="生成点歌时用的曲库，可给多次")
    s.add_argument("--gen", type=int, default=0, help="自动写 N 封（点歌只从曲库里挑）")
    s.add_argument("--no-song", action="store_true", help="生成时不带点歌")
    s.add_argument("--add", action="store_true", help="手写一封（配合 --sender/--city/--text/--song）")
    s.add_argument("--sender", default="")
    s.add_argument("--city", default="")
    s.add_argument("--text", default="")
    s.add_argument("--song", default="")
    s.add_argument("--clear", action="store_true", help="清掉已播过的")
    s.add_argument("--reset", action="store_true", help="清空整个信箱")
    s.set_defaults(func=cmd_letters)

    s = sub.add_parser("bench-tts", help="多家 TTS 同一句话横评（延迟/RTF/盲听样本）")
    s.add_argument("--text", default="晚上十一点半，成都的雨刚停。接下来这首是陈奕迅的富士山下，别急着听懂它。")
    s.add_argument("--engines", default="", help="逗号分隔：kokoro,sapi,edge,openai,volc,minimax,dashscope,azure")
    s.add_argument("--outdir", default="out/tts_bench")
    s.add_argument("--blind", action="store_true", help="文件名随机化，先听再对答案")
    s.add_argument("--voice", default="", help="临时覆盖音色 ID（volc3 / volc 有效）")
    s.set_defaults(func=cmd_bench_tts)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
