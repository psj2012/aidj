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
    talk_lines_min: int = 2         # 短串场（开场/串场）句数下限
    talk_lines_max: int = 3         # 短串场句数上限
    long_lines_min: int = 5         # 长聊句数下限
    long_lines_max: int = 8         # 长聊句数上限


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
    path: str = ""                                        # config.toml 路径（settings.json 放同目录）


def _deep_merge(base: dict, extra: dict) -> dict:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def default_config_path() -> Path:
    """没有显式传 config 路径时去哪儿找：
    1. 环境变量 AIDJ_CONFIG
    2. （打包形态）exe 同目录的 config.toml → %APPDATA%\\aidj\\config.toml
    3. 源码仓库根目录 config.toml → 当前目录 config.toml
    """
    import os
    import sys

    env = os.environ.get("AIDJ_CONFIG")
    if env:
        return Path(env)
    cands: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        cands.append(exe_dir / "config.toml")
        appdata = os.environ.get("APPDATA") or str(Path.home())
        cands.append(Path(appdata) / "aidj" / "config.toml")
    cands.append(Path(__file__).resolve().parent.parent / "config.toml")
    cands.append(Path.cwd() / "config.toml")
    for c in cands:
        if c.is_file():
            return c
    return cands[0]


def load(path: str | Path | None = None) -> Config:
    cfg = Config()
    if path is None:
        path = default_config_path()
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
    cfg.path = str(p)
    _apply_overrides(cfg, root)
    return cfg


# ---------------- 运行期设置持久化（settings.json） ----------------
# 桌面端改的滑块/音色等不写回 config.toml，而是合并到同目录的 settings.json（已 gitignore），
# 下次 load() 时叠加在 config.toml + secrets.toml 之上。

OVERRIDE_SECTIONS = ("radio", "letters")


def overrides_file(cfg_or_path: Config | str | Path) -> Path:
    if isinstance(cfg_or_path, Config):
        base = Path(cfg_or_path.path).parent if cfg_or_path.path else Path(__file__).resolve().parent.parent
    else:
        base = Path(cfg_or_path).parent
    return base / "settings.json"


def load_overrides(cfg: Config) -> dict:
    fp = overrides_file(cfg)
    if not fp.is_file():
        return {}
    try:
        import json
        data = json.loads(fp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_overrides(cfg: Config, patch: dict) -> dict:
    """把 patch 合并进 settings.json 并返回合并结果。patch: {radio:{...}, letters:{...}, tts:{engine:..}, host_voices:{"0":"..."}}"""
    import json
    cur = load_overrides(cfg)
    for sec, vals in (patch or {}).items():
        if isinstance(vals, dict):
            cur.setdefault(sec, {})
            if isinstance(cur[sec], dict):
                cur[sec].update(vals)
            else:
                cur[sec] = dict(vals)
        else:
            cur[sec] = vals
    fp = overrides_file(cfg)
    try:
        fp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return cur


def secrets_path(cfg: Config) -> Path:
    base = Path(cfg.path).parent if cfg.path else Path(__file__).resolve().parent.parent
    return base / "secrets.toml"


def _toml_value(v) -> str:
    import json as _json
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return _json.dumps(str(v), ensure_ascii=False)


def save_secrets(cfg: Config, updates: dict) -> Path:
    """把首次配置表单里的密钥合并写入 secrets.toml（[llm] / [tts.volc3]）。

    updates 里为空/None 的字段忽略；已有其它字段原样保留（用 tomllib 读、手写回）。
    """
    sp = secrets_path(cfg)
    cur: dict = {}
    if sp.is_file():
        try:
            cur = tomllib.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            cur = {}
    if updates.get("llm_api_key"):
        cur.setdefault("llm", {})["api_key"] = str(updates["llm_api_key"])
    if updates.get("llm_base_url"):
        cur.setdefault("llm", {})["base_url"] = str(updates["llm_base_url"])
    if updates.get("llm_model"):
        cur.setdefault("llm", {})["model"] = str(updates["llm_model"])
    if updates.get("volc3_api_key"):
        cur.setdefault("tts", {}).setdefault("volc3", {})["api_key"] = str(updates["volc3_api_key"])
    lines: list[str] = []
    llm = cur.get("llm") or {}
    if llm:
        lines.append("[llm]")
        lines.extend(f"{k} = {_toml_value(v)}" for k, v in llm.items())
        lines.append("")
    tts = cur.get("tts") or {}
    scalars = {k: v for k, v in tts.items() if not isinstance(v, dict)}
    if scalars:
        lines.append("[tts]")
        lines.extend(f"{k} = {_toml_value(v)}" for k, v in scalars.items())
        lines.append("")
    for sub, val in tts.items():
        if isinstance(val, dict):
            lines.append(f"[tts.{sub}]")
            lines.extend(f"{k} = {_toml_value(v)}" for k, v in val.items())
            lines.append("")
    for k, v in cur.items():
        if k in ("llm", "tts"):
            continue
        if isinstance(v, dict):
            lines.append(f"[{k}]")
            lines.extend(f"{kk} = {_toml_value(vv)}" for kk, vv in v.items())
            lines.append("")
    sp.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    try:
        import os
        sp.chmod(0o600)
    except Exception:
        pass
    return sp


def _apply_overrides(cfg: Config, root: Path) -> None:
    fp = root / "settings.json"
    if not fp.is_file():
        return
    try:
        import json
        ov = json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(ov, dict):
        return
    for sec, obj in (("radio", cfg.radio), ("letters", cfg.letters)):
        for k, v in (ov.get(sec) or {}).items():
            if hasattr(obj, k):
                setattr(obj, k, v)
    for k, v in (ov.get("persona") or {}).items():
        if k in ("show", "city", "name") and v:
            setattr(cfg.persona, k, str(v))
    eng = (ov.get("tts") or {}).get("engine")
    if eng:
        cfg.tts.engine = str(eng)
    for i, voice in (ov.get("host_voices") or {}).items():
        try:
            idx = int(i)
        except (TypeError, ValueError):
            continue
        if 0 <= idx < len(cfg.persona.hosts) and voice:
            cfg.persona.hosts[idx]["voice_id"] = voice
