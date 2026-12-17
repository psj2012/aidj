"""电台引擎：把曲库 → 选歌 → 写词 → 合成 → 混音 串成一条流水线。

时间线是在采样点上排的：
    第 i 首的起点 = 第 i-1 首起点 + 第 i-1 首长度 - 交叉淡化长度
口播 clip 直接压在这条时间线的首段前 0.8 秒，混音器会自动把音乐压下去。
所有"写词 + 合成"都在上一首播放期间的后台线程里完成，切歌时不需要等。
"""
from __future__ import annotations

import datetime
import os
import threading
import time

import numpy as np

from .config import Config
from .letters import LetterBox, find_requested, generate_letters
from .library import Sequencer, Track
from .llm import DJWriter, strip_tags
from .mixer import BLOCK, SR, Clip, Mixer, decode_audio
from .tts import TARGET_SR


def fmt_time(sample: int, sr: int = SR) -> str:
    sec = sample / sr
    return f"{int(sec // 60):02d}:{sec % 60:05.2f}"


class Radio:
    def __init__(self, cfg: Config, seq: Sequencer, writer: DJWriter, tts):
        self.cfg = cfg
        self.seq = seq
        self.writer = writer
        self.tts = tts
        self.hosts = writer.hosts()
        self.all_tracks = list(seq.tracks)
        self.box = LetterBox(cfg.letters.path) if cfg.letters.enabled else None
        self.sr = int(cfg.radio.sample_rate)
        self.mix = Mixer(self.sr, duck_db=cfg.radio.duck_db)
        self.lock = threading.Lock()

        self.cur: Track | None = None
        self.cur_start = 0
        self.cur_len = 0
        self.nxt: dict | None = None
        self._preparing = False
        self.prev_tracks: list[Track] = []
        self.play_log: list[dict] = []
        self.track_count = 0
        self._last_tag_index: int | None = None
        self._last_talk_start = 0

        # ---- 运行时控制（M0：线程化 / 事件 / 热更新） ----
        self._stop_evt = threading.Event()
        self._pause_evt = threading.Event()
        self._skip_talk = False
        self._next_req = False
        self._thread: threading.Thread | None = None
        self._subs: list = []
        self._pos = 0
        self._line_queue: list[tuple[int, str, str]] = []
        self._last_progress_emit = 0
        self.running = False

        # ---- M2：音量 / 插队来信 / 准备代际 ----
        self._prep_gen = 0
        self._queued_letter = None
        self.volume = 70              # 0..100
        self.master_gain = 0.70
        self.muted = False

    # ---------- 选歌与准备 ----------

    def _kind_for(self, index: int) -> str:
        r = self.cfg.radio
        now = datetime.datetime.now()
        if index == 0:
            return "open" if r.start_ident else "none"
        if now.minute <= 3 and getattr(self, "_last_station_hour", None) != now.hour:
            self._last_station_hour = now.hour
            return "station"          # 每小时只报一次整点
        if r.long_every and index % r.long_every == 0:
            return "long"
        if r.speak_every and index % r.speak_every == 0:
            return "link"
        return "none"

    def _prepare(self, track: Track, index: int, letter=None) -> dict:
        """解码 + 写词 + 合成。在后台线程里跑。"""
        t0 = time.monotonic()
        buf = decode_audio(track.path, self.sr, self.cfg.radio.clip)
        buf = self._normalize(buf)
        if not track.duration:
            track.duration = buf.shape[0] / self.sr
        kind = self._kind_for(index)
        text, audio, dialog = "", None, []
        if letter is not None:
            kind = "letter"
        if kind != "none":
            try:
                allow = (kind == "long" or kind == "letter") and (
                    self._last_tag_index is None or self.track_count - self._last_tag_index >= 2)
                if letter is not None and self.hosts:
                    lines = self.writer.write_letter_dialog(letter, track, allow_tags=allow)
                    if not lines:
                        raise RuntimeError("来信对话没生成出来")
                    if any(t.startswith("[") for _, t in lines):
                        self._last_tag_index = self.track_count
                    dialog = [(self.hosts[i]["name"], t) for i, t in lines]
                    text = " / ".join(f"{nm}：{t}" for nm, t in dialog)
                    mono, offsets = self._join_turns(lines)
                    if self.box is not None:
                        self.box.mark_used(letter)
                elif self.hosts:
                    lines = self.writer.write_dialog(kind, self.prev_tracks, track, allow_tags=allow)
                    if any(t.startswith("[") for _, t in lines):
                        self._last_tag_index = self.track_count
                    dialog = [(self.hosts[i]["name"], t) for i, t in lines]
                    text = " / ".join(f"{nm}：{t}" for nm, t in dialog)
                    mono, offsets = self._join_turns(lines)
                else:
                    text = self.writer.write(kind, self.prev_tracks, track, allow_tags=allow)
                    if text.startswith("["):
                        self._last_tag_index = self.track_count
                    speak = text if getattr(self.tts, "supports_tags", False) else strip_tags(text)
                    mono = self.tts.synth(speak)
                audio = np.stack([mono, mono], axis=1)
            except Exception as exc:
                print(f"[DJ] 口播生成失败（{type(exc).__name__}: {exc}），这一段直接放音乐。")
                self.emit("error", where="talk", message=f"{type(exc).__name__}: {exc}")
                text, audio, dialog = "", None, []
        return {"track": track, "buf": buf, "index": index, "kind": kind,
                "text": text, "audio": audio, "dialog": dialog,
                "dialog_offsets": (offsets if dialog else None),
                "prep_seconds": time.monotonic() - t0}

    def _pick_next(self, index: int):
        """到来信的轮次就抽一封；有点歌就放那首，匹配不到就照常随机。"""
        letter = getattr(self, "_queued_letter", None)
        if letter is not None:
            self._queued_letter = None
        cfg_l = self.cfg.letters
        if letter is None and self.box is not None and index > 0 and cfg_l.every and index % cfg_l.every == 0:
            letter = self.box.take()
            if letter is None and cfg_l.auto_generate:
                try:
                    new = generate_letters(self.cfg, self.all_tracks, cfg_l.batch)
                    for l in new:
                        self.box.add(l)
                    letter = self.box.take()
                    print(f"[来信] 信箱空了，自动写了 {len(new)} 封新的")
                except Exception as exc:
                    print(f"[来信] 自动生成失败（{type(exc).__name__}: {exc}），这轮不念信")
        track = None
        if letter is not None:
            if letter.song:
                track = find_requested(letter.song, self.all_tracks)
                if track is None:
                    print(f"[来信] {letter.sender} 点的《{letter.song}》曲库里没有，改按来信内容配一首")
            if track is None:
                # 来信没点歌（或点的歌库里没有）：按来信内容从曲库里挑一首最贴的，挑不到再随机
                try:
                    from .letters import pick_song_for_letter
                    exclude = {t.path for t in self.prev_tracks}
                    track = pick_song_for_letter(self.cfg, letter, self.all_tracks, exclude=exclude)
                    if track is not None:
                        print(f"[来信] 按来信内容配歌：《{track.title}》")
                except Exception as exc:
                    print(f"[来信] 按来信配歌失败（{type(exc).__name__}: {exc}），改为随机")
        return letter, track or self.seq.next(self.cur)

    # ---------- 双主持 ----------

    def _synth_line(self, host: dict, text: str) -> np.ndarray:
        """按主持人的音色合成一句（会临时切换引擎音色：volc3 用 voice_id，local_gpu 用 local_voice）。"""
        eng = self.tts
        name = getattr(eng, "name", "")
        if name == "volc3" and host.get("voice_id"):
            eng.voice = host["voice_id"]
        elif name == "local_gpu" and host.get("local_voice"):
            # 本地 GPU（CosyVoice3 参考音色库）：每个主持人切到自己的参考音色（azhe / xiaoman）
            eng.voice = str(host["local_voice"])
        inner = getattr(eng, "engine", None)
        if inner is not None and hasattr(inner, "cfg") and host.get("sid"):
            inner.cfg.sid = int(host["sid"])
        return eng.synth(text)

    def _join_turns(self, lines: list[tuple[int, str]]) -> np.ndarray:
        """把每个人的句子接起来，中间留 0.3 秒（长聊换话题留 0.5 秒）。"""
        gap = np.zeros(int(0.30 * self.sr), dtype=np.float32)
        long_gap = np.zeros(int(0.50 * self.sr), dtype=np.float32)
        parts: list[np.ndarray] = []
        offsets: list[int] = []
        cursor = 0
        for n, (hi, txt) in enumerate(lines):
            speak = txt if getattr(self.tts, "supports_tags", False) else strip_tags(txt)
            seg = self._synth_line(self.hosts[hi], speak)
            offsets.append(cursor)
            parts.append(seg)
            cursor += len(seg)
            if n != len(lines) - 1:
                g = long_gap if len(lines) >= 5 and n == len(lines) // 2 - 1 else gap
                parts.append(g)
                cursor += len(g)
        mono = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
        return mono, offsets

    # ---------- 音压统一 ----------

    def _normalize(self, buf: np.ndarray) -> np.ndarray:
        """把每一首拉到同一响度，这才是电台听感不忽大忽小的原因。"""
        target = float(self.cfg.radio.track_loudness_db)
        rms = float(np.sqrt(np.mean(buf.astype(np.float64) ** 2)))
        peak = float(np.max(np.abs(buf))) or 1e-6
        if rms <= 1e-6:
            return buf
        gain = min((10 ** (target / 20.0)) / rms, 0.95 / peak)
        return (buf * gain).astype(np.float32)

    def _start_prepare(self) -> None:
        with self.lock:
            if self._preparing or self.nxt is not None:
                return
            self._preparing = True
        index = self.track_count
        gen = self._prep_gen

        def worker() -> None:
            try:
                letter, track = self._pick_next(index)
                item = self._prepare(track, index, letter)
                with self.lock:
                    if gen == self._prep_gen:      # 期间被 queue_letter 作废的就不写了
                        self.nxt = item
            except Exception as exc:
                print(f"[电台] 准备下一首失败：{type(exc).__name__}: {exc}")
                try:
                    self.emit("error", where="prepare", message=f"{type(exc).__name__}: {exc}")
                except Exception:
                    pass
            finally:
                with self.lock:
                    if gen == self._prep_gen:
                        self._preparing = False

        threading.Thread(target=worker, daemon=True).start()

    # ---------- 排布 clip ----------

    def _xfade(self, length: int) -> int:
        return max(1, min(int(self.cfg.radio.crossfade * self.sr), length // 4))

    def _schedule(self, item: dict, start: int) -> None:
        r = self.cfg.radio
        track: Track = item["track"]
        buf = item["buf"]
        length = buf.shape[0]
        # 短音频（或 --clip 调试）不能吃掉整首：交叉淡化最多占四分之一
        xfade = self._xfade(length)
        clip = Clip(buf, start, gain=r.music_gain, fade_in=0,
                    fade_out=xfade, kind="music", tag=track.display)
        self.mix.add(clip)
        talk_at = None
        if item["audio"] is not None:
            talk_at = start + int(r.talk_offset * self.sr)
            self.mix.add(Clip(item["audio"], talk_at, gain=r.voice_gain,
                              fade_in=int(0.03 * self.sr), fade_out=int(0.06 * self.sr),
                              kind="voice", tag="口播"))
            self._last_talk_start = talk_at
        item.update(start=start, length=length, talk_at=talk_at)
        self.play_log.append(item)
        self.cur, self.cur_start, self.cur_len = track, start, length
        self.prev_tracks.append(track)
        if len(self.prev_tracks) > 4:
            self.prev_tracks.pop(0)
        self.track_count += 1
        self.emit("now_playing", title=track.title, artist=track.artist, album=track.album,
                  path=track.path, kind=item["kind"], start=int(start), length=int(length),
                  talk_at=talk_at, index=item["index"])
        if talk_at is not None:
            if item.get("dialog"):
                offs = item.get("dialog_offsets") or [0] * len(item["dialog"])
                for (nm, txt), off in zip(item["dialog"], offs):
                    self._line_queue.append((talk_at + int(off), nm, txt))
            elif item.get("text"):
                self._line_queue.append((talk_at, self.cfg.persona.name, item["text"]))
        self.emit("queue_changed", queue=self.queue_snapshot())

    def next_start_for(self, start: int, length: int) -> int:
        return start + max(1, length - self._xfade(length))

    # ---------- 主循环 ----------

    # ---------- 运行时控制（M0） ----------

    def subscribe(self, cb) -> None:
        self._subs.append(cb)

    def emit(self, event: str, **data) -> None:
        ev = {"event": event, "data": data, "ts": time.time(), "pos": int(getattr(self, "_pos", 0))}
        for cb in list(self._subs):
            try:
                cb(ev)
            except Exception:
                pass

    def queue_snapshot(self, n: int = 5) -> list[dict]:
        out = []
        for it in self.play_log:
            if it["start"] + it["length"] > self._pos:
                t: Track = it["track"]
                out.append({"title": t.title, "artist": t.artist, "kind": it["kind"],
                            "start": int(it["start"]), "length": int(it["length"])})
                if len(out) >= n:
                    break
        return out

    def start(self, sink, verbose: bool = True) -> None:
        """后台线程启动。sink(block) 通常是 sounddevice 的 stream.write。"""
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, args=(sink, None, False, verbose), daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_evt.set()
        self._pause_evt.clear()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout)
        self.running = False

    def pause(self) -> None:
        self._pause_evt.set()
        self.emit("paused")

    def resume(self) -> None:
        self._pause_evt.clear()
        self.emit("resumed")

    def skip_talk(self) -> None:
        self._skip_talk = True

    def skip_next(self) -> None:
        self._next_req = True

    def apply_config(self, patch: dict, persist: bool = True) -> dict:
        """热更新：不重启，下一段口播/下一首就生效；默认落盘到 settings.json。"""
        r = self.cfg.radio
        applied = {}
        for k in ("speak_every", "long_every", "crossfade", "duck_db", "music_gain", "voice_gain",
                  "talk_offset", "emotion_tags", "mode", "track_loudness_db",
                  "talk_lines_min", "talk_lines_max", "long_lines_min", "long_lines_max"):
            if k in patch:
                val = int(patch[k]) if k.endswith(("_min", "_max")) else patch[k]
                setattr(r, k, val)
                applied[k] = val
        if "duck_db" in applied:
            self.mix.duck_level = float(10 ** (float(r.duck_db) / 20.0))
        if "mode" in applied:
            self.seq.mode = r.mode
        if "hosts" in patch and isinstance(patch["hosts"], dict):
            changed = {}
            for i, voice in patch["hosts"].items():
                try:
                    idx = int(i)
                except (TypeError, ValueError):
                    continue
                if 0 <= idx < len(self.hosts) and voice:
                    self.hosts[idx]["voice_id"] = voice
                    if idx < len(self.cfg.persona.hosts):
                        self.cfg.persona.hosts[idx]["voice_id"] = voice
                    changed[str(idx)] = voice
            if changed:
                applied["hosts"] = changed
        if "voice_id" in patch and self.hosts:
            self.hosts[0]["voice_id"] = patch["voice_id"]
            if self.cfg.persona.hosts:
                self.cfg.persona.hosts[0]["voice_id"] = patch["voice_id"]
            applied["voice_id"] = patch["voice_id"]
        if "letter_every" in patch:
            self.cfg.letters.every = int(patch["letter_every"])
            applied["letter_every"] = patch["letter_every"]
        if "persona" in patch and isinstance(patch["persona"], dict):
            changed = {}
            for k in ("show", "city", "name"):
                if k in patch["persona"] and patch["persona"][k]:
                    setattr(self.cfg.persona, k, str(patch["persona"][k]))
                    changed[k] = str(patch["persona"][k])
            if changed:
                applied["persona"] = changed
        if "tts_engine" in patch:
            from .tts_providers import build_engine, probe_local_gpu
            name = str(patch["tts_engine"])
            new_tts = build_engine(name, self.cfg)     # 缺 key/未知引擎/缺模型 → 抛异常 → ack ok:false，旧引擎保持不变
            if name == "local_gpu":
                ok, base = probe_local_gpu(self.cfg)
                if not ok:
                    raise RuntimeError(
                        f"本地 GPU TTS 服务连不上（{base}）：请先在本机启动 OpenAI 兼容的语音服务"
                        "（CosyVoice2 / GPT-SoVITS 等，提供 /v1/audio/speech），或在 config.toml 的 "
                        "[tts.local_gpu] 改 base_url。引擎保持不变，仍用原来的音色。"
                    )
            self.tts = new_tts
            self.cfg.tts.engine = name
            applied["tts_engine"] = name
        if hasattr(self.writer, "use_tags"):
            self.writer.use_tags = bool(r.emotion_tags) and bool(getattr(self.tts, "supports_tags", False))
        if persist and applied:
            try:
                self._persist(applied)
            except Exception as exc:
                print(f"[配置] 落盘失败（不影响本次生效）：{type(exc).__name__}: {exc}")
        self.emit("config", applied=applied)
        return applied

    def _persist(self, applied: dict) -> None:
        """把热更新过的项合并进 settings.json（下次启动自动应用）。"""
        from . import config as config_mod
        patch: dict = {"radio": {}, "letters": {}, "tts": {}, "host_voices": {}}
        for k in ("speak_every", "long_every", "crossfade", "duck_db", "music_gain", "voice_gain",
                  "talk_offset", "emotion_tags", "mode", "track_loudness_db",
                  "talk_lines_min", "talk_lines_max", "long_lines_min", "long_lines_max"):
            if k in applied:
                patch["radio"][k] = applied[k]
        if "letter_every" in applied:
            patch["letters"]["every"] = applied["letter_every"]
        if "tts_engine" in applied:
            patch["tts"]["engine"] = applied["tts_engine"]
        if "hosts" in applied:
            patch["host_voices"].update(applied["hosts"])
        if "voice_id" in applied:
            patch["host_voices"]["0"] = applied["voice_id"]
        if "persona" in applied:
            patch["persona"] = dict(applied["persona"])
        if not any(patch.values()):
            return
        config_mod.save_overrides(self.cfg, patch)

    def apply_preset(self, name: str) -> dict:
        """chatty=热闹（默认） quiet=少说话（只留开场/整点）"""
        if name == "quiet":
            return self.apply_config({"speak_every": 0, "long_every": 0, "letter_every": 0})
        return self.apply_config({"speak_every": 1, "long_every": 3, "letter_every": 4})

    def snapshot(self) -> dict:
        return {
            "running": self.running, "paused": self._pause_evt.is_set(), "pos": self._pos,
            "track": ({"title": self.cur.title, "artist": self.cur.artist, "album": self.cur.album,
                       "path": self.cur.path}
                      if self.cur else None),
            "start": self.cur_start, "length": self.cur_len,
            "queue": self.queue_snapshot(),
            "hosts": [{"name": h.get("name"), "voice_id": h.get("voice_id", "")} for h in self.hosts],
            "volume": self.volume, "muted": self.muted,
            "persona": {"show": self.cfg.persona.show, "city": self.cfg.persona.city, "name": self.cfg.persona.name},
            "config": {"speak_every": self.cfg.radio.speak_every, "long_every": self.cfg.radio.long_every,
                       "crossfade": self.cfg.radio.crossfade, "duck_db": self.cfg.radio.duck_db,
                       "emotion_tags": self.cfg.radio.emotion_tags, "mode": self.cfg.radio.mode,
                       "letter_every": self.cfg.letters.every,
                       "talk_lines_min": self.cfg.radio.talk_lines_min, "talk_lines_max": self.cfg.radio.talk_lines_max,
                       "long_lines_min": self.cfg.radio.long_lines_min, "long_lines_max": self.cfg.radio.long_lines_max},
        }

    # ---------- 音量 / 插队来信 / 曲库（M2） ----------

    def set_volume(self, volume) -> dict:
        try:
            v = int(round(float(volume)))
        except (TypeError, ValueError):
            raise ValueError("volume 必须是 0-100 的数字")
        self.volume = max(0, min(100, v))
        self.master_gain = self.volume / 100.0
        self.emit("volume", volume=self.volume, muted=self.muted)
        return {"volume": self.volume, "muted": self.muted}

    def set_muted(self, mute) -> dict:
        self.muted = bool(mute)
        self.emit("volume", volume=self.volume, muted=self.muted)
        return {"volume": self.volume, "muted": self.muted}

    def queue_letter(self, letter) -> None:
        """把一封来信插队：作废已备好的下一首，立刻按这封信重新准备并切过去。"""
        self._queued_letter = letter
        with self.lock:
            self._prep_gen += 1
            self.nxt = None
            self._preparing = False
        self._start_prepare()
        self.skip_next()

    def _dirs(self) -> list[str]:
        out: list[str] = []
        for d in ([self.cfg.radio.music_dir] if self.cfg.radio.music_dir else []) + list(self.cfg.radio.music_dirs or []):
            if d and d not in out:
                out.append(d)
        return out

    def library_info(self) -> dict:
        dirs = []
        norm = [(os.path.normcase(os.path.abspath(t.path))) for t in self.all_tracks]
        for d in self._dirs():
            key = os.path.normcase(os.path.abspath(d)).rstrip("\\/")
            cnt = sum(1 for p in norm if p.startswith(key))
            dirs.append({"path": d, "count": cnt, "exists": os.path.isdir(d)})
        tracks = [{"path": t.path, "title": t.title, "artist": t.artist, "album": t.album,
                   "duration": round(float(t.duration or 0), 1)} for t in self.all_tracks[:500]]
        return {"count": len(self.all_tracks),
                "total_seconds": round(sum(float(t.duration or 0) for t in self.all_tracks), 1),
                "dirs": dirs, "tracks": tracks}

    def quick_cart(self, cart_id: str) -> dict:
        """立刻在音乐上叠一句台标 / 报时 / 致谢（TTS 合成 + duck，不打断歌曲）。"""
        defaults = {
            "ident": "这里是《{show}》，我是{host}，陪你听歌。",
            "hour": "现在是{hour}点整，这里是《{show}》。",
            "thanks": "谢谢你听到这里，《{show}》继续陪你。",
        }
        custom = self.cfg.raw.get("carts") or {}
        if isinstance(custom, dict):
            defaults.update({k: str(v) for k, v in custom.items() if v})
        if cart_id not in defaults:
            raise ValueError(f"未知的台标 id：{cart_id}（可选：{', '.join(defaults)}）")
        text = defaults[cart_id].format(
            show=self.cfg.persona.show, host=self.cfg.persona.name,
            city=self.cfg.persona.city, hour=datetime.datetime.now().hour)
        mono = self.tts.synth(text)
        audio = np.stack([mono, mono], axis=1)
        at = self._pos + int(0.05 * self.sr)
        clip = Clip(audio, at, gain=self.cfg.radio.voice_gain,
                    fade_in=int(0.02 * self.sr), fade_out=int(0.05 * self.sr),
                    kind="voice", tag="台标")
        with self.lock:
            self.mix.add(clip)
            self._line_queue.append((at, self.cfg.persona.name, text))
            self._line_queue.sort(key=lambda x: x[0])
        return {"ok": True, "text": text, "duration": round(len(mono) / self.sr, 2)}

    def rescan(self) -> dict:
        from .library import scan_many
        tracks = scan_many(self._dirs(), on_progress=lambda i, n: None)
        if tracks:
            with self.lock:
                self.all_tracks = tracks
                self.seq.tracks = list(tracks)
                self.seq._order = list(range(len(tracks)))
                if self.seq.mode == "order":
                    self.seq._order.sort(key=lambda i: (tracks[i].album, tracks[i].path))
                else:
                    self.seq.rng.shuffle(self.seq._order)
                self.seq._pos = 0
        info = self.library_info()
        self.emit("library_changed", **info)
        return info

    # ---------- 主循环 ----------

    def _emit_due_lines(self, pos: int) -> None:
        while self._line_queue and self._line_queue[0][0] <= pos:
            at, name, txt = self._line_queue.pop(0)
            self.emit("dialog_line", host=name, text=txt, at=int(at))

    def _do_next(self, pos: int, verbose: bool) -> int:
        if self.nxt is None:
            self._start_prepare()
            waited = 0.0
            while self.nxt is None and waited < 8.0 and not self._stop_evt.is_set():
                time.sleep(0.05)
                waited += 0.05
        with self.lock:
            nxt, self.nxt = self.nxt, None
        self.mix.clips = []           # 硬切：丢掉当前曲目的剩余和口播
        self.mix._duck_state = 1.0
        self._line_queue.clear()
        if nxt is None:
            return pos
        self._schedule(nxt, pos)
        if verbose:
            self._print_segment(nxt, pos)
        self._start_prepare()
        return pos

    def run(self, sink, stop_after_tracks: int | None = None, realtime: bool = True,
            verbose: bool = True) -> None:
        """兼容旧接口：阻塞跑完（离线渲染 / CLI 播放用）。"""
        self._loop(sink, stop_after_tracks, realtime, verbose)

    def _loop(self, sink, stop_after_tracks, realtime, verbose) -> None:
        t0 = time.monotonic()
        pos = 0
        self._pos = 0
        self._stop_evt.clear()
        self.running = True
        self.emit("state", **self.snapshot())
        first = self.seq.next(None)
        item = self._prepare(first, 0)
        self._schedule(item, 0)
        if verbose:
            self._print_segment(item, 0)
        self._start_prepare()

        while not self._stop_evt.is_set():
            if self._pause_evt.is_set():
                time.sleep(0.05)
                t0 += 0.05
                continue
            if self._skip_talk:
                self._skip_talk = False
                self.mix.clips = [c for c in self.mix.clips if c.kind != "voice"]
                self._line_queue.clear()
                self.emit("talk_skipped")
            if self._next_req:
                self._next_req = False
                pos = self._do_next(pos, verbose)
                self._pos = pos
                continue

            with self.lock:
                nxt = self.nxt
            upcoming_start = (nxt.get("start") if nxt else None)
            if nxt is not None and upcoming_start is None:
                upcoming_start = self.next_start_for(self.cur_start, self.cur_len)
                nxt["start"] = upcoming_start

            if nxt is None:
                self._start_prepare()
                guard = self.next_start_for(self.cur_start, self.cur_len) - int(self.sr * 3)
                if pos >= guard:
                    time.sleep(0.02)
                    continue
            elif pos >= upcoming_start - BLOCK:
                with self.lock:
                    self.nxt = None
                self._schedule(nxt, upcoming_start)
                if verbose:
                    self._print_segment(nxt, upcoming_start)
                self._start_prepare()

            block = self.mix.render(pos, BLOCK)
            g = 0.0 if self.muted else self.master_gain
            if g != 1.0:
                block = block * g
            sink(block)
            pos += BLOCK
            self._pos = pos
            self._emit_due_lines(pos)
            if pos - self._last_progress_emit >= int(0.5 * self.sr):
                self._last_progress_emit = pos
                self.emit("progress", pos=int(pos), start=int(self.cur_start), total=int(self.cur_len),
                          into=int(pos - self.cur_start))
            self.mix.prune(pos - self.sr)
            if stop_after_tracks and len(self.play_log) >= stop_after_tracks:
                last = self.play_log[stop_after_tracks - 1]
                if pos >= last["start"] + last["length"]:
                    break
            if realtime:
                target = t0 + (pos / self.sr)
                delay = target - time.monotonic()
                if delay > 0:
                    time.sleep(delay)

        self.running = False
        self.emit("stopped")

    # ---------- 日志 ----------

    def _print_segment(self, item: dict, start: int) -> None:
        if not self.cfg.radio.announce:
            return
        track: Track = item["track"]
        kind = {"open": "开场", "link": "串场", "long": "长段", "station": "整点", "letter": "来信"}.get(item["kind"], "无口播")
        print(f"[{fmt_time(start)}] ▶ {track.display}  ({item['length'] / self.sr:.0f}s, 准备耗时 {item['prep_seconds']:.1f}s)")
        if item.get("dialog"):
            for n, (nm, txt) in enumerate(item["dialog"]):
                label = kind if n == 0 else ""
                print(f"           🎙 {label:4s}{nm}：{txt}")
        elif item["text"]:
            print(f"           🎙 {kind}：{item['text']}")
