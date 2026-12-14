"""语音合成：本地离线 Kokoro（sherpa-onnx），失败时退到 Windows SAPI。

为什么用 Kokoro：
- 完全离线，不需要翻墙、不需要 API key，中文女声/男声各 50 个音色；
- 实测 CPU 上 RTF≈0.65（9 秒语音约 6 秒合成），在上一首播完前预生成绰绰有余；
- 音质明显好于 Windows 自带的 Huihui（机械音），是免费方案里最稳的一个。

想更"真人"可以换 CosyVoice2 / 火山豆包 TTS / MiniMax，接口在 synth() 一处，替换即可。
"""
from __future__ import annotations

import io
import os
import subprocess
import tempfile
import wave

import numpy as np

from .config import TTSConfig

TARGET_SR = 44100
KOKORO_SR = 24000


class TTSError(RuntimeError):
    pass


def _resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or x.size == 0:
        return x
    n = int(round(x.size * dst / src))
    xp = np.linspace(0.0, 1.0, x.size, endpoint=False)
    xq = np.linspace(0.0, 1.0, n, endpoint=False)
    return np.interp(xq, xp, x).astype(np.float32)


def _loudness_gain(x: np.ndarray, target_db: float = -18.0, peak_ceiling: float = 0.95) -> float:
    """统一响度：把这段语音拉到目标 RMS，同时不越峰值。"""
    if x.size == 0:
        return 1.0
    rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))
    peak = float(np.max(np.abs(x)))
    if rms <= 1e-6 or peak <= 1e-6:
        return 1.0
    g = (10 ** (target_db / 20.0)) / rms
    return min(g, peak_ceiling / peak)


class KokoroTTS:
    name = "kokoro"

    def __init__(self, cfg: TTSConfig):
        import sherpa_onnx

        d = cfg.model_dir
        if not d or not os.path.isdir(d):
            raise TTSError(f"Kokoro 模型目录不存在：{d!r}（检查 config.toml 的 tts.model_dir）")
        model = os.path.join(d, "model.int8.onnx")
        if not os.path.isfile(model):
            model = os.path.join(d, "model.onnx")
        lexicons = [os.path.join(d, n) for n in ("lexicon-us-en.txt", "lexicon-zh.txt")
                    if os.path.isfile(os.path.join(d, n))]
        rule_fsts = [os.path.join(d, n) for n in ("phone-zh.fst", "date-zh.fst", "number-zh.fst")
                     if os.path.isfile(os.path.join(d, n))]
        cfg_tts = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=model,
                    voices=os.path.join(d, "voices.bin"),
                    tokens=os.path.join(d, "tokens.txt"),
                    data_dir=os.path.join(d, "espeak-ng-data"),
                    dict_dir=os.path.join(d, "dict") if os.path.isdir(os.path.join(d, "dict")) else "",
                    lexicon=",".join(lexicons),
                ),
                provider="cpu",
                num_threads=int(cfg.threads),
            ),
            rule_fsts=",".join(rule_fsts),
            max_num_sentences=1,
        )
        self.tts = sherpa_onnx.OfflineTts(cfg_tts)
        self.cfg = cfg

    def synth(self, text: str) -> np.ndarray:
        # Kokoro 的中文词表里没有书名号和间隔号，直接去掉，念出来更干净
        clean = (text.replace("《", "").replace("》", "").replace("·", " ")
                     .replace("—", "，").replace("～", "，"))
        audio = self.tts.generate(clean, sid=int(self.cfg.sid), speed=float(self.cfg.speed))
        if not len(audio.samples):
            raise TTSError("Kokoro 合成结果为空")
        mono = np.asarray(audio.samples, dtype=np.float32)
        mono = _resample(mono, int(audio.sample_rate or KOKORO_SR), TARGET_SR)
        # Kokoro 原始输出偏小（RMS 约 -23dB），拉到 -18dB 才能在音乐上站得住
        return (mono * _loudness_gain(mono)).astype(np.float32)


class SapiTTS:
    """Windows 自带离线语音（Microsoft Huihui），零依赖兜底。"""

    name = "sapi"

    def __init__(self, cfg: TTSConfig):
        self.cfg = cfg

    def synth(self, text: str) -> np.ndarray:
        with tempfile.TemporaryDirectory() as td:
            wav = os.path.join(td, "out.wav")
            script = (
                "Add-Type -AssemblyName System.Speech;"
                "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                "$s.SelectVoice('Microsoft Huihui Desktop');"
                f"$s.Rate={max(-10, min(10, int((self.cfg.speed - 1.0) * 10)))};"
                f"$s.SetOutputToWaveFile('{wav}');"
                "$s.Speak($env:AIDJ_TEXT);$s.Dispose()"
            )
            env = dict(os.environ, AIDJ_TEXT=text)
            subprocess.run(["powershell", "-NoProfile", "-Command", script],
                           env=env, check=True, capture_output=True)
            with wave.open(wav, "rb") as w:
                sr = w.getframerate()
                data = w.readframes(w.getnframes())
            pcm = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            return _resample(pcm, sr, TARGET_SR)


def make_tts(cfg: TTSConfig):
    if cfg.engine == "sapi":
        return SapiTTS(cfg)
    try:
        return KokoroTTS(cfg)
    except Exception as exc:
        print(f"[TTS] Kokoro 不可用（{exc}），退回 Windows 离线语音。")
        return SapiTTS(cfg)


def wav_bytes(mono: np.ndarray, sr: int = TARGET_SR) -> bytes:
    pcm = np.clip(mono, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()
