import time, wave, array
import sherpa_onnx

D = r"D:\Code\kokoro-int8-multi-lang-v1_1"
cfg = sherpa_onnx.OfflineTtsConfig(
    model=sherpa_onnx.OfflineTtsModelConfig(
        kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=D + r"\model.int8.onnx",
            voices=D + r"\voices.bin",
            tokens=D + r"\tokens.txt",
            data_dir=D + r"\espeak-ng-data",
            dict_dir=D + r"\dict",
            lexicon=D + r"\lexicon-us-en.txt," + D + r"\lexicon-zh.txt",
        ),
        provider="cpu",
        num_threads=4,
    ),
    rule_fsts=D + r"\phone-zh.fst," + D + r"\date-zh.fst," + D + r"\number-zh.fst",
    max_num_sentences=1,
)
t0 = time.monotonic()
tts = sherpa_onnx.OfflineTts(cfg)
print("load", round(time.monotonic()-t0, 2), "s, sample_rate", tts.sample_rate)

text = "刚过一点。张靓颖这首九万字唱得人心里发沉，换首老歌透透气，二零零三年，周杰伦的晴天。"
for sid, name in [(58, "m58"), (3, "f3"), (60, "m60"), (11, "f11")]:
    t0 = time.monotonic()
    a = tts.generate(text, sid=sid, speed=1.05)
    dt = time.monotonic()-t0
    dur = len(a.samples)/a.sample_rate
    print(f"sid={sid:3d} {name}: audio {dur:.1f}s in {dt:.2f}s  rtf={dt/dur:.2f}")
    pcm = array.array("h", (max(-32768, min(32767, int(s*32767))) for s in a.samples))
    with wave.open(rf"D:\AIDJ\scripts\tts_{name}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(a.sample_rate)
        w.writeframes(pcm.tobytes())
print("done")
