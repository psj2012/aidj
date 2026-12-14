"""混音器：把"音乐 + 主持人 + 压低曲线"按采样点叠起来。

为什么自己混而不是用 mpv/VLC：
- 电台味儿来自"口播压在音乐上"（ducking）和"两首之间等功率交叉淡化"，播放器 UI 给不了；
- 按采样点排布 clip 之后，"整点台呼落在第几秒""口播压多低"全是可控参数，也能一次渲染成文件试听。
"""
from __future__ import annotations

import subprocess

import numpy as np

SR = 44100
BLOCK = 4410          # 100ms 一块


def decode_audio(path: str, sr: int = SR, max_seconds: float = 0.0) -> np.ndarray:
    """用 ffmpeg 解码成 (n, 2) float32。ffmpeg 已在 PATH 里。"""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(sr)]
    if max_seconds and max_seconds > 0:
        cmd += ["-t", f"{max_seconds:.3f}"]
    cmd.append("-")
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"解码失败 {path}: {proc.stderr.decode('utf-8', 'replace')[:300]}")
    data = np.frombuffer(proc.stdout, dtype="<f4")
    if data.size == 0:
        raise RuntimeError(f"解码结果为空：{path}")
    return data.reshape(-1, 2).astype(np.float32, copy=False)


class Clip:
    __slots__ = ("buf", "start", "gain", "fade_in", "fade_out", "kind", "tag")

    def __init__(self, buf: np.ndarray, start: int, gain: float = 1.0,
                 fade_in: int = 0, fade_out: int = 0, kind: str = "music", tag: str = ""):
        self.buf = buf
        self.start = int(start)
        self.gain = float(gain)
        self.fade_in = int(fade_in)
        self.fade_out = int(fade_out)
        self.kind = kind
        self.tag = tag

    @property
    def end(self) -> int:
        return self.start + self.buf.shape[0]


class Mixer:
    def __init__(self, sr: int = SR, duck_db: float = -15.0):
        self.sr = sr
        self.clips: list[Clip] = []
        self.duck_level = float(10 ** (duck_db / 20.0))
        self._duck_state = 1.0

    # ---------- 排布 ----------

    def add(self, clip: Clip) -> Clip:
        self.clips.append(clip)
        self.clips.sort(key=lambda c: c.start)
        return clip

    def end_sample(self) -> int:
        return max((c.end for c in self.clips), default=0)

    def prune(self, now: int) -> None:
        self.clips = [c for c in self.clips if c.end > now]

    # ---------- 渲染 ----------

    def _clip_segment(self, clip: Clip, pos: int, n: int) -> np.ndarray | None:
        """返回该 clip 在 [pos, pos+n) 区间的贡献（已含包络与增益）。"""
        lo, hi = max(pos, clip.start), min(pos + n, clip.end)
        if hi <= lo:
            return None
        seg = clip.buf[lo - clip.start: hi - clip.start]
        idx = np.arange(lo - clip.start, hi - clip.start, dtype=np.float32)
        env = np.ones(idx.shape, dtype=np.float32)
        if clip.fade_in > 0:
            m = idx < clip.fade_in
            env[m] = np.sin(0.5 * np.pi * idx[m] / clip.fade_in) ** 2
        if clip.fade_out > 0:
            tail_start = clip.buf.shape[0] - clip.fade_out
            m = idx >= tail_start
            env[m] *= np.cos(0.5 * np.pi * (idx[m] - tail_start) / clip.fade_out) ** 2
        return seg * (env[:, None] * clip.gain)

    def render(self, pos: int, n: int) -> np.ndarray:
        out = np.zeros((n, 2), dtype=np.float32)
        voice_active = np.zeros(n, dtype=bool)
        voice = np.zeros((n, 2), dtype=np.float32)
        music = np.zeros((n, 2), dtype=np.float32)

        for clip in self.clips:
            seg = self._clip_segment(clip, pos, n)
            if seg is None:
                continue
            lo = max(pos, clip.start) - pos
            hi = min(pos + n, clip.end) - pos
            if clip.kind == "voice":
                voice[lo:hi] += seg
                voice_active[lo:hi] = True
            else:
                music[lo:hi] += seg

        # 一条一极点平滑的压低曲线：说话时往下压，说完慢慢抬回来
        if voice_active.any() or self._duck_state < 0.999:
            attack = 1.0 - np.exp(-1.0 / (0.18 * self.sr))   # 说话 180ms 内压到位
            release = 1.0 - np.exp(-1.0 / (0.65 * self.sr))  # 说完 650ms 抬回
            g = self._duck_state
            env = np.empty(n, dtype=np.float32)
            for i in range(n):
                target = self.duck_level if voice_active[i] else 1.0
                a = attack if target < g else release
                g += (target - g) * a
                env[i] = g
            self._duck_state = float(g)
            music *= env[:, None]

        out = music + voice + out
        out *= 1.0
        # 软限幅：超过 0.82 之后压缩，避免口播叠在鼓点上时爆音
        over = np.abs(out) > 0.82
        if over.any():
            x = out[over]
            out[over] = np.sign(x) * (0.82 + np.tanh((np.abs(x) - 0.82) * 2.2) * 0.16)
        return np.clip(out, -1.0, 1.0)


def write_wav_float(path: str, data: np.ndarray, sr: int = SR) -> None:
    import wave

    pcm = (np.clip(data, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
