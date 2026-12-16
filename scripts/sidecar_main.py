"""PyInstaller sidecar 入口。

Tauri 壳启动 aidj-engine.exe 时通常不带任何参数，这里默认补上 `serve` 子命令；
显式给了子命令（scan/play/serve/...）则原样透传。

用法：
    aidj-engine.exe                                  -> 等价于 `python -m aidj serve`
    aidj-engine.exe --mute --port 8799 --token t     -> 等价于 `python -m aidj serve --mute ...`
    aidj-engine.exe scan --limit 5                   -> 原样透传
"""
from __future__ import annotations

import sys
from pathlib import Path

# 直接 `python scripts/sidecar_main.py` 时，项目根不在 sys.path 里（源码模式）。
if not getattr(sys, "frozen", False):
    _ROOT = str(Path(__file__).resolve().parent.parent)
    if _ROOT not in sys.path:
        sys.path.insert(0, _ROOT)

_SUBCOMMANDS = {
    "scan", "play", "render", "voice", "voice-samples",
    "serve", "letters", "bench-tts",
}
_GLOBAL_FLAGS_WITH_VALUE = {"--config"}


def _ensure_subcommand(argv: list[str]) -> list[str]:
    """没有子命令时在全局选项之后插入 `serve`。"""
    args = list(argv)
    i = 0
    while i < len(args):
        a = args[i]
        if a in _SUBCOMMANDS:
            return args
        if a in ("-h", "--help"):
            # 顶层 help：不要塞 serve，否则变成 serve --help
            return args
        if a in _GLOBAL_FLAGS_WITH_VALUE:
            i += 2
            continue
        if a.startswith("--config="):
            i += 1
            continue
        break
    args.insert(i, "serve")
    return args


def main() -> None:
    from aidj.cli import main as cli_main

    sys.argv = [sys.argv[0], *_ensure_subcommand(sys.argv[1:])]
    cli_main()


if __name__ == "__main__":
    main()
