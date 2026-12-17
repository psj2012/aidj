"""用 PyInstaller 把 Python 引擎打成单文件 sidecar。

产物：D:\\AIDJ\\build\\sidecar\\aidj-engine.exe
用法：python scripts/build_sidecar.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = BUILD / "sidecar"
WORK = BUILD / "pyinstaller"
ENTRY = ROOT / "scripts" / "sidecar_main.py"

# sounddevice 自带 portaudio DLL，必须整包收；websockets / openai 有延迟/动态导入
# sherpa_onnx 是 Kokoro 本地 CPU 合成（onnxruntime.dll + 原生 pyd，约 32MB，整包收）
COLLECT_ALL = ["sounddevice", "sherpa_onnx"]
COLLECT_SUBMODULES = ["websockets", "openai"]

HIDDEN_IMPORTS = [
    "mutagen",
    "soundfile",
    "requests",
    "numpy",
    "aidj",
    "aidj.cli",
    "aidj.config",
    "aidj.engine",
    "aidj.library",
    "aidj.llm",
    "aidj.mixer",
    "aidj.server",
    "aidj.tts",
    "aidj.tts_providers",
    "aidj.letters",
    "aidj.letters_cli",
    "aidj.dialogue",
    "sherpa_onnx",
    "sherpa_onnx.offline_tts",
]

# 明确排除：只在 Kokoro 内部延迟 import 的大件（sherpa_onnx 已改为整包收）
EXCLUDES = [
    "openvino",
    "torch",
    "scipy",
    "PySide6",
    "tkinter",
    "matplotlib",
    "pandas",
    "IPython",
]


def build_args() -> list[str]:
    args = [
        str(ENTRY),
        "--onefile",
        "--name", "aidj-engine",
        "--console",          # 必须保留：Tauri 靠 stdout 的 READY 行握手
        "--noconfirm",
        "--clean",
        "--distpath", str(DIST),
        "--workpath", str(WORK),
        "--specpath", str(BUILD),
        "--paths", str(ROOT),
    ]
    for mod in COLLECT_ALL:
        args += ["--collect-all", mod]
    for mod in COLLECT_SUBMODULES:
        args += ["--collect-submodules", mod]
    for mod in HIDDEN_IMPORTS:
        args += ["--hidden-import", mod]
    for mod in EXCLUDES:
        args += ["--exclude-module", mod]
    return args


def main() -> int:
    if not ENTRY.is_file():
        print(f"找不到入口脚本：{ENTRY}", file=sys.stderr)
        return 1

    DIST.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)

    # 先删旧产物，保证重复执行拿到的是新 exe
    old = DIST / "aidj-engine.exe"
    if old.exists():
        try:
            old.unlink()
        except OSError:
            print(f"删除旧产物失败（可能还在运行）：{old}", file=sys.stderr)
            return 1

    from PyInstaller.__main__ import run

    print("PyInstaller 参数：")
    for a in build_args():
        print("  ", a)
    run(build_args())

    exe = DIST / "aidj-engine.exe"
    if not exe.is_file():
        print("打包结束但没有生成 exe，检查上面的日志。", file=sys.stderr)
        return 1
    print(f"\nOK：{exe}  ({exe.stat().st_size / 1024 / 1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
