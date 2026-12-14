"""配置加载（tomllib，零第三方依赖）。"""
from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path


@dataclasses.dataclass
class LLMConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = "doubao-seed-2.1-pro"
    fallback_model: str = "volcengine/deepseek-v4.1-flash"
    thinking: bool = False
    max_tokens: int = 500
    temperature: float = 1.05
    timeout: float = 40.0


@dataclasses.dataclass
class TTSConfig:
    engine: str = "kokoro"          # kokoro | sapi
    model_dir: str = ""
    sid: int = 58                   # kokoro 说话人编号（3~57 女声，58~102 男声）
    speed: float = 1.05
    threads: int = 4


@dataclasses.dataclass
class PersonaConfig:
    name: str = "阿哲"
    show: str = "夜航船"
    city: str = "成都"
    style: str = ""
    banned: list[str] = dataclasses.field(default_factory=list)
    # 双主持：每项 {"name","voice_id","sid","style"}；两个及以上就进入对谈模式
    hosts: list[dict] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class RadioConfig:
    music_dir: str = ""
    music_dirs: list[str] = dataclasses.field(default_factory=list)  # 多个目录，会合并去重
    mode: str = "shuffle"           # shuffle | order | smart
    speak_every: int = 1            # 每几首之间串一次场
    long_every: int = 4             # 每几首来一段长口播（0 关闭）
    crossfade: float = 3.5          # 交叉淡化秒数
    duck_db: float = -15.0          # 口播时音乐压低的分贝数
    track_loudness_db: float = -15.0  # 每首统一到的 RMS 响度
    music_gain: float = 1.0
    voice_gain: float = 1.0         # 口播相对音乐的基础音量
    talk_offset: float = 0.8        # 口播在下一首开始后多少秒起
    start_ident: bool = True        # 开场台呼
    emotion_tags: bool = True       # 允许在口播里用 [sighs] 这类情感标签（仅豆包 3.0 生效）
    music_bed: bool = True          # 长段口播时是否留音乐垫底（False=完全压低到 -30dB）
    sample_rate: int = 44100
    no_repeat_window: int = 30      # shuffle 时最近多少首不重播
    clip: float = 0.0               # >0 时每首只播前 N 秒（调试用）
    announce: bool = True           # 控制台打印口播文本


@dataclasses.dataclass
class LettersConfig:
    enabled: bool = True
    path: str = "letters.jsonl"
    every: int = 4               # 每几首念一封来信
    auto_generate: bool = True   # 信箱空了自动写新信
    batch: int = 3


@dataclasses.dataclass
class Config:
    llm: LLMConfig = dataclasses.field(default_factory=LLMConfig)
    tts: TTSConfig = dataclasses.field(default_factory=TTSConfig)
    persona: PersonaConfig = dataclasses.field(default_factory=PersonaConfig)
    radio: RadioConfig = dataclasses.field(default_factory=RadioConfig)
    letters: LettersConfig = dataclasses.field(default_factory=LettersConfig)
    raw: dict = dataclasses.field(default_factory=dict)   # 原始 TOML（给 tts 供应商凭据用）


def _deep_merge(base: dict, extra: dict) -> dict:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def load(path: str | Path | None = None) -> Config:
    cfg = Config()
    if path is None:
        path = Path(__file__).resolve().parent.parent / "config.toml"
    p = Path(path)
    if not p.is_file():
        return cfg
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    # 私钥单独放 secrets.toml（已 gitignore），覆盖到配置上
    sec = p.parent / "secrets.toml"
    if sec.is_file():
        _deep_merge(data, tomllib.loads(sec.read_text(encoding="utf-8")))
    cfg.raw = data
    for section, obj in (
        ("llm", cfg.llm),
        ("tts", cfg.tts),
        ("persona", cfg.persona),
        ("radio", cfg.radio),
        ("letters", cfg.letters),
    ):
        for k, v in (data.get(section) or {}).items():
            if hasattr(obj, k):
                setattr(obj, k, v)
    # 相对路径按 config.toml 所在目录解析（模型目录、音乐目录都适用）
    root = p.parent

    def _abs(x: str) -> str:
        return x if not x or Path(x).is_absolute() else str((root / x).resolve())

    if cfg.tts.model_dir:
        cfg.tts.model_dir = _abs(cfg.tts.model_dir)
    if cfg.radio.music_dir:
        cfg.radio.music_dir = _abs(cfg.radio.music_dir)
    cfg.radio.music_dirs = [_abs(d) for d in (cfg.radio.music_dirs or [])]
    if cfg.letters.path:
        cfg.letters.path = _abs(cfg.letters.path)
    return cfg
