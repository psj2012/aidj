"""探测 3.0 可用音色：拿真 key 打一遍候选 voice_id，能出声的留下。

顺便试几个"列音色"的接口，看有没有官方列表 API。
"""
import base64
import json
import sys

import requests

sys.path.insert(0, r"D:\AIDJ")
from aidj.config import load

cfg = load()
key = cfg.raw["tts"]["volc3"]["api_key"]
BASE = "https://voice.cn-beijing.volces.com"
TEXT = "晚上好，这里是夜航船。"

CANDIDATES = [
    "multi_male_mpho_v3_uranus_bigtts",
    "multi_female_tuanzi_v3_uranus_bigtts",
    "zh_female_xiaohe_uranus_bigtts",
    "zh_male_qingshuangnanda_uranus_bigtts",
    "zh_female_vv_uranus_bigtts",
    "zh_male_vv_jupiter_bigtts",
]

print("== 探测音色 ==")
ok = []
for v in CANDIDATES:
    url = f"{BASE}/api/v3/text-to-speech/{v}/streaming"
    try:
        r = requests.post(url, headers={"X-Api-Key": key, "Content-Type": "application/json"},
                          json={"text": TEXT, "model_id": "doubao-seed-tts-3.0"}, timeout=30)
        if r.status_code != 200:
            print(f"  ✗ {v:42s} HTTP {r.status_code} {r.text[:90]}")
            continue
        # 解析流式事件
        n = 0
        for line in r.text.splitlines():
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("event") == "audio":
                n += len(base64.b64decode(ev["audio"]))
            elif ev.get("event") == "error":
                print(f"  ✗ {v:42s} error {str(ev)[:120]}")
                n = -1
                break
        if n > 0:
            print(f"  ✓ {v:42s} {n/1024:.0f}KB 音频")
            ok.append(v)
    except Exception as e:
        print(f"  ✗ {v:42s} {type(e).__name__}: {e}")

print("\n可用音色:", ok)

print("\n== 找列音色接口 ==")
for path, method in [("/api/v3/tts/voices", "GET"), ("/api/v3/tts/list_voices", "POST"),
                     ("/api/v3/text-to-speech/voices", "GET"), ("/api/v1/tts/voices", "GET")]:
    try:
        fn = requests.get if method == "GET" else requests.post
        r = fn(BASE + path, headers={"X-Api-Key": key}, json={} if method == "POST" else None, timeout=12)
        print(f"  {method:5s} {path:32s} → {r.status_code} {r.text[:100]}")
    except Exception as e:
        print(f"  {method:5s} {path:32s} → {type(e).__name__}")
