"""多家 TTS 供应商的统一封装，用来做同一句话的横评（tts-bench）。

各家 API 的坑（写在这里省得再查一遍）：
- 火山 openspeech v1：鉴权头是 `Authorization: Bearer;{token}`（分号，不是空格），返回 base64 mp3；
  需要 appid + access_token（语音技术控制台），不是方舟的 ARK key。
- MiniMax t2a_v2：返回的 audio 是 **hex 字符串**，不是 base64；计费按"1 汉字 = 2 字符"。
- 阿里百炼 qwen-tts：返回的是音频 **URL**，还要再下载一次。
- Azure：REST + SSML，靠 Ocp-Apim-Subscription-Key 鉴权，音色名形如 zh-CN-XiaoxiaoNeural。
- OpenAI 兼容：就是 /v1/audio/speech，最省事的一家。
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import uuid

import numpy as np
import requests

from .config import Config
from .tts import KokoroTTS, SapiTTS, TARGET_SR, _loudness_gain

DECODE_SR = TARGET_SR
TIMEOUT = 30


# ---------------- 公共工具 ----------------

def _decode_bytes(data: bytes, suffix: str = ".mp3") -> np.ndarray:
    """把 mp3/wav/ogg 字节流解成 44.1k 单声道 float32。"""
    if not data:
        raise RuntimeError("供应商返回了空音频")
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(DECODE_SR), "-"],
            capture_output=True,
        )
        if out.returncode != 0:
            raise RuntimeError("解码失败：" + out.stderr.decode("utf-8", "replace")[:200])
        return np.frombuffer(out.stdout, dtype="<f4").astype(np.float32)
    finally:
        os.unlink(path)


def _norm(x: np.ndarray) -> np.ndarray:
    """统一到 -18dB RMS，横评时只比音色，不比谁调得响。"""
    return (x * _loudness_gain(x)).astype(np.float32)


class BaseEngine:
    name = "base"
    label = "base"
    supports_tags = False          # 是否支持 [sighs] 这类行内情感标签

    def synth(self, text: str) -> np.ndarray:      # pragma: no cover - 接口
        raise NotImplementedError


# ---------------- 本地 ----------------

class KokoroEngine(BaseEngine):
    name = "kokoro"
    label = "Kokoro 82M（本地 CPU）"

    def __init__(self, cfg: Config):
        try:
            self.engine = KokoroTTS(cfg.tts)
        except ImportError as exc:
            raise RuntimeError(
                "本地 CPU 引擎（Kokoro）当前不可用：缺少 sherpa-onnx 依赖（pip install sherpa-onnx）；"
                "或换用 豆包 3.0 / Windows SAPI / Edge。"
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"本地 CPU 引擎（Kokoro）不可用：{exc}。"
                "需要把模型放到 config.toml 的 tts.model_dir（见 README 离线 Kokoro 说明）；"
                "不想下载模型就换用 豆包 3.0 / Windows SAPI。"
            ) from exc
        self.label = f"Kokoro 82M（本地 CPU，sid={cfg.tts.sid}）"

    def synth(self, text: str) -> np.ndarray:
        return self.engine.synth(text)


class SapiEngine(BaseEngine):
    name = "sapi"
    label = "Windows SAPI（Huihui，机械音）"

    def __init__(self, cfg: Config):
        self.engine = SapiTTS(cfg.tts)

    def synth(self, text: str) -> np.ndarray:
        return _norm(self.engine.synth(text))


# ---------------- 云 ----------------

class EdgeEngine(BaseEngine):
    name = "edge"
    label = "微软 Edge TTS（免费，国内多半不通）"

    def __init__(self, cfg: Config):
        self.voice = (cfg.raw.get("tts", {}).get("edge", {}) or {}).get("voice", "zh-CN-YunxiNeural")
        self.proxy = (cfg.raw.get("tts", {}).get("edge", {}) or {}).get("proxy") or os.getenv("HTTPS_PROXY", "")

    def synth(self, text: str) -> np.ndarray:
        import asyncio
        import time as _time

        import edge_tts

        kwargs = {"text": text, "voice": self.voice}
        if self.proxy:
            kwargs["proxy"] = self.proxy

        async def collect() -> bytes:
            buf = bytearray()
            async for chunk in edge_tts.Communicate(**kwargs).stream():
                if chunk.get("type") == "audio":
                    buf.extend(chunk["data"])
            return bytes(buf)

        # 这个域名在国内时通时不通（实测 5 次里挂 1 次），必须重试
        last = None
        for attempt in range(3):
            try:
                data = asyncio.run(asyncio.wait_for(collect(), timeout=TIMEOUT))
                if data:
                    return _norm(_decode_bytes(data))
            except Exception as exc:
                last = exc
                _time.sleep(0.6 * (attempt + 1))
        raise RuntimeError(f"edge-tts 连续 3 次失败：{last}")


class OpenAIEngine(BaseEngine):
    name = "openai"
    label = "OpenAI 兼容 /v1/audio/speech"

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("openai", {}) or {})
        self.base = (c.get("base_url") or cfg.llm.base_url).rstrip("/")
        self.key = c.get("api_key") or cfg.llm.api_key
        self.model = c.get("model", "gpt-4o-mini-tts")
        self.voice = c.get("voice", "alloy")
        self.label = f"OpenAI 兼容（{self.model}/{self.voice}）"

    def synth(self, text: str) -> np.ndarray:
        r = requests.post(
            f"{self.base}/audio/speech",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model, "voice": self.voice, "input": text, "response_format": "mp3"},
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:160]}")
        return _norm(_decode_bytes(r.content))


class VolcEngine(BaseEngine):
    name = "volc"
    label = "火山·豆包 大模型语音合成"

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("volc", {}) or {})
        self.appid = c.get("appid", "")
        self.token = c.get("access_token", "")
        self.cluster = c.get("cluster", "volcano_tts")
        self.voice = c.get("voice", "zh_male_yuanboxiaoshu_moon_bigtts")
        self.speed = float(c.get("speed", 1.0))
        if not (self.appid and self.token):
            raise RuntimeError("缺 tts.volc.appid / access_token（语音技术控制台，不是 ARK key）")
        self.label = f"火山·豆包（{self.voice}）"

    def synth(self, text: str) -> np.ndarray:
        body = {
            "app": {"appid": self.appid, "token": self.token, "cluster": self.cluster},
            "user": {"uid": "aidj"},
            "audio": {"voice_type": self.voice, "encoding": "mp3", "speed_ratio": self.speed},
            "request": {"reqid": str(uuid.uuid4()), "text": text, "operation": "query"},
        }
        r = requests.post(
            "https://openspeech.bytedance.com/api/v1/tts",
            headers={"Authorization": f"Bearer;{self.token}", "Content-Type": "application/json"},
            json=body, timeout=TIMEOUT,
        )
        j = r.json()
        if j.get("code") not in (0, 3000) or not j.get("data"):
            raise RuntimeError(f"code={j.get('code')} msg={j.get('message')}")
        return _norm(_decode_bytes(base64.b64decode(j["data"])))


class MiniMaxEngine(BaseEngine):
    name = "minimax"
    label = "MiniMax Speech"

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("minimax", {}) or {})
        self.key = c.get("api_key", "")
        self.model = c.get("model", "speech-2.8-hd")
        self.voice = c.get("voice", "male-qn-qingse")
        if not self.key:
            raise RuntimeError("缺 tts.minimax.api_key")
        self.label = f"MiniMax {self.model}（{self.voice}）"

    def synth(self, text: str) -> np.ndarray:
        body = {
            "model": self.model, "text": text, "stream": False,
            "voice_setting": {"voice_id": self.voice, "speed": 1.0, "vol": 1.0, "pitch": 0},
            "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1},
        }
        r = requests.post(
            "https://api.minimaxi.com/v1/t2a_v2",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            json=body, timeout=TIMEOUT,
        )
        j = r.json()
        hex_audio = (j.get("data") or {}).get("audio")
        if not hex_audio:
            raise RuntimeError(f"返回异常：{str(j)[:200]}")
        return _norm(_decode_bytes(bytes.fromhex(hex_audio)))


class DashScopeEngine(BaseEngine):
    name = "dashscope"
    label = "阿里百炼 qwen-tts"

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("dashscope", {}) or {})
        self.key = c.get("api_key", "")
        self.model = c.get("model", "qwen-tts")
        self.voice = c.get("voice", "Cherry")
        if not self.key:
            raise RuntimeError("缺 tts.dashscope.api_key")
        self.label = f"阿里 {self.model}（{self.voice}）"

    def synth(self, text: str) -> np.ndarray:
        r = requests.post(
            "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            json={"model": self.model, "input": {"text": text, "voice": self.voice}},
            timeout=TIMEOUT,
        )
        j = r.json()
        url = (((j.get("output") or {}).get("audio") or {}).get("url"))
        if not url:
            raise RuntimeError(f"返回异常：{str(j)[:200]}")
        audio = requests.get(url, timeout=TIMEOUT)
        return _norm(_decode_bytes(audio.content, ".wav"))


class AzureEngine(BaseEngine):
    name = "azure"
    label = "Azure 神经语音"

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("azure", {}) or {})
        self.key = c.get("api_key", "")
        self.region = c.get("region", "eastasia")
        self.voice = c.get("voice", "zh-CN-YunxiNeural")
        if not self.key:
            raise RuntimeError("缺 tts.azure.api_key")
        self.label = f"Azure（{self.voice}@{self.region}）"

    def synth(self, text: str) -> np.ndarray:
        ssml = (
            "<speak version='1.0' xml:lang='zh-CN'>"
            f"<voice xml:lang='zh-CN' name='{self.voice}'>{text}</voice></speak>"
        )
        r = requests.post(
            f"https://{self.region}.tts.speech.microsoft.com/cognitiveservices/v1",
            headers={
                "Ocp-Apim-Subscription-Key": self.key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
            },
            data=ssml.encode("utf-8"), timeout=TIMEOUT,
        )
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:160]}")
        return _norm(_decode_bytes(r.content))


class Volc3Engine(BaseEngine):
    """豆包语音合成 3.0（Seed TTS 3.0）——新接口，用 X-Api-Key，不需要 appid/token。

    文档：POST /api/v3/text-to-speech/{voice_id}/streaming，返回 JSONL 事件流
    （ready → audio(base64) ×N → final），所以这里是边收边拼。
    注意：3.0 只认 3.0 音色，2.0/1.0 的 voice_type 不能混用。
    """
    name = "volc3"
    label = "豆包语音合成 3.0（Seed TTS 3.0）"
    supports_tags = True

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("volc3", {}) or {})
        self.key = c.get("api_key", "")
        self.voice = c.get("voice_id", "multi_female_tuanzi_v3_uranus_bigtts")
        self.model = c.get("model_id", "doubao-seed-tts-3.0")
        self.base = c.get("base_url", "https://voice.cn-beijing.volces.com").rstrip("/")
        if not self.key:
            raise RuntimeError("缺 tts.volc3.api_key（语音合成 3.0 的 API Key，不是方舟 ARK key）")
        self.label = f"豆包 3.0（{self.voice}）"

    def synth(self, text: str) -> np.ndarray:
        url = f"{self.base}/api/v3/text-to-speech/{self.voice}/streaming"
        chunks = bytearray()
        with requests.post(
            url,
            headers={"X-Api-Key": self.key, "Content-Type": "application/json"},
            json={"text": text, "model_id": self.model, "enable_subtitle": False},
            stream=True, timeout=TIMEOUT,
        ) as r:
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            for line in r.iter_lines():
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                kind = ev.get("event")
                if kind == "audio" and ev.get("audio"):
                    chunks.extend(base64.b64decode(ev["audio"]))
                elif kind == "error":
                    raise RuntimeError(f"3.0 返回错误：{ev.get('error')}")
                elif kind == "final":
                    break
        if not chunks:
            raise RuntimeError("3.0 没有返回任何音频")
        return _norm(_decode_bytes(bytes(chunks)))


class AutoEngine(BaseEngine):
    """默认引擎：先用 Edge（免费、最像人），挂了就用本地 Kokoro，保证不断播。"""
    name = "auto"
    label = "自动（Edge 云端 → Kokoro 本地兜底）"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.edge: EdgeEngine | None = None
        self.local: KokoroEngine | None = None
        try:
            self.edge = EdgeEngine(cfg)
        except Exception:
            self.edge = None

    def _local(self) -> KokoroEngine:
        if self.local is None:
            self.local = KokoroEngine(self.cfg)
        return self.local

    def synth(self, text: str) -> np.ndarray:
        if self.edge is not None:
            try:
                return self.edge.synth(text)
            except Exception:
                pass          # 连不上就本地合成，不打断电台
        return self._local().synth(text)


class LocalGPUEngine(BaseEngine):
    """本地显卡部署的开源 TTS（OpenAI 兼容 /v1/audio/speech 接口）。

    适配自带 OpenAI 兼容服务的本地推理（CosyVoice2 / GPT-SoVITS / Fish Speech / IndexTTS2 等）：
    模型权重与推理进程由用户自己起（例如 http://127.0.0.1:9880），AIDJ 只做 HTTP 客户端。
    配置 [tts.local_gpu]：base_url（默认 http://127.0.0.1:9880）、api_key（可空）、
    model（默认 "tts-1"）、voice（默认 "default"，部分服务用它选参考音色）、speed（默认 1.0）。
    """
    name = "local_gpu"
    label = "本地 GPU（OpenAI 兼容 /v1/audio/speech）"
    supports_tags = False

    def __init__(self, cfg: Config):
        c = (cfg.raw.get("tts", {}).get("local_gpu", {}) or {})
        self.base = str(c.get("base_url") or "http://127.0.0.1:9880").rstrip("/")
        self.key = str(c.get("api_key") or "")
        self.model = str(c.get("model") or "tts-1")
        self.voice = str(c.get("voice") or "default")
        self.speed = float(c.get("speed") or 1.0)
        self.label = f"本地 GPU（{self.base} · {self.voice}）"

    def synth(self, text: str) -> np.ndarray:
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        try:
            r = requests.post(
                f"{self.base}/v1/audio/speech", headers=headers,
                json={"model": self.model, "input": text, "voice": self.voice,
                      "speed": self.speed, "response_format": "wav"},
                timeout=TIMEOUT,
            )
        except requests.exceptions.ConnectionError as exc:
            raise RuntimeError(
                f"本地 GPU TTS 服务连不上（{self.base}）：请先启动 OpenAI 兼容的语音服务，"
                "或在 config.toml 的 [tts.local_gpu] 改 base_url"
            ) from exc
        if r.status_code != 200:
            raise RuntimeError(f"local_gpu HTTP {r.status_code}: {r.text[:160]}")
        return _norm(_decode_bytes(r.content, ".wav"))


REGISTRY: dict[str, type[BaseEngine]] = {
    "auto": AutoEngine,
    "kokoro": KokoroEngine,
    "sapi": SapiEngine,
    "edge": EdgeEngine,
    "openai": OpenAIEngine,
    "local_gpu": LocalGPUEngine,
    "volc": VolcEngine,
    "volc3": Volc3Engine,
    "minimax": MiniMaxEngine,
    "dashscope": DashScopeEngine,
    "azure": AzureEngine,
}


def build_engine(name: str, cfg: Config) -> BaseEngine:
    cls = REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"未知的 TTS 引擎：{name}（可选：{', '.join(REGISTRY)}）")
    return cls(cfg)


def _has_kokoro_model(cfg: Config) -> bool:
    d = str(getattr(cfg.tts, "model_dir", "") or "")
    if not d or not os.path.isdir(d):
        return False
    try:
        return any(name.endswith((".onnx", ".bin")) for name in os.listdir(d))
    except OSError:
        return False


def local_gpu_base(cfg: Config) -> str:
    c = (cfg.raw.get("tts", {}) or {}).get("local_gpu", {}) or {}
    return str(c.get("base_url") or "http://127.0.0.1:9880").rstrip("/")


def probe_local_gpu(cfg: Config, timeout: float = 0.8) -> tuple[bool, str]:
    """本地 GPU TTS 服务是否在线：任何 HTTP 响应（包括 404）都算在线，连接被拒/超时算不在线。"""
    base = local_gpu_base(cfg)
    try:
        requests.get(base + "/v1/models", timeout=timeout)
        return True, base
    except requests.exceptions.RequestException:
        return False, base


def configured(cfg: Config) -> list[str]:
    """哪些引擎当前有凭据/可用（UI 只允许点已配置的引擎）。"""
    import importlib.util

    tts_raw = cfg.raw.get("tts", {}) or {}
    out = ["sapi", "edge"]
    if importlib.util.find_spec("sherpa_onnx") is not None and _has_kokoro_model(cfg):
        out.append("kokoro")
    ok, _base = probe_local_gpu(cfg)
    if ok:
        out.append("local_gpu")
    for name in ("openai", "volc", "volc3", "minimax", "dashscope", "azure"):
        c = tts_raw.get(name, {}) or {}
        if c.get("api_key") or (name == "volc" and c.get("appid") and c.get("access_token")):
            out.append(name)
    return out
