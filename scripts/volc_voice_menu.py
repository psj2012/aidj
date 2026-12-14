"""生成 3.0 官方中文音色的试听菜单：同一句话，8 个中文音色 + 1 个四川话。

用法： python scripts/volc_voice_menu.py [输出目录]
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, r"D:\AIDJ")
from aidj.config import load
from aidj.tts_providers import Volc3Engine

VOICES = [
    ("云舟", "multi_male_m191_v3_uranus_bigtts", "男声·通用"),
    ("悠悠君子", "multi_male_youyoujunzi_v3_uranus_bigtts", "男声·豆包同款"),
    ("小天", "multi_male_taocheng_v3_uranus_bigtts", "男声·通用"),
    ("阳光青年", "multi_male_yangguangqingnian_v3_uranus_bigtts", "男声·年轻"),
    ("团子", "multi_female_tuanzi_v3_uranus_bigtts", "女声·通用"),
    ("温柔小雅", "multi_female_wenrouxiaoya_v3_uranus_bigtts", "女声·温柔"),
    ("知性女声", "multi_female_zhixingnv_v3_uranus_bigtts", "女声·知性"),
    ("心灵鸡汤", "multi_female_xinlingjitang_v3_uranus_bigtts", "女声·治愈"),
    ("安逸川妹(四川话)", "multi_female_sichuandialectfemalevoicedb_3_v3_uranus_bigtts", "方言·成都"),
]

TEXT = "凌晨一点多，成都的雨刚停。这一首听完，你要是还不想睡，我陪你到天亮。"

out = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\AIDJ\out\voices_volc")
out.mkdir(parents=True, exist_ok=True)
cfg = load()
eng = Volc3Engine(cfg)

for name, vid, note in VOICES:
    eng.voice = vid
    audio = eng.synth(TEXT)
    wav = out / f"{name}.wav"
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav),
                    "-codec:a", "libmp3lame", "-b:a", "160k", str(out / f"{name}.mp3")], check=True)
    wav.unlink()
    print(f"  {name:16s} {note:12s} {audio.size/44100:5.2f}s  {vid}")

(out / "voices.json").write_text(
    json.dumps([{"name": n, "voice_id": v, "note": s} for n, v, s in VOICES], ensure_ascii=False, indent=2),
    encoding="utf-8")
print(f"\n完成 → {out}")
