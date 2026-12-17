"""本地 WebSocket 服务：给 Tauri 前端(或任何客户端)用的控制面。

设计：
- 只监听 127.0.0.1；每个连接必须先发 {"type":"auth","token":...}。
- 服务端 → 客户端：{"type":"event","event":"now_playing|progress|dialog_line|queue_changed|error|state|config|paused|resumed|talk_skipped|stopped","data":{...}}
- 客户端 → 服务端：{"type":"cmd","cmd":"pause|resume|next|skip_talk|set_config|set_preset|get_state|shutdown","payload":{...}}
- 启动时在 stdout 打一行 READY {...}（含实际端口与 token），Tauri 侧靠它握手。

事件来自引擎线程，所以用 loop.call_soon_threadsafe 投递，绝不在音频线程里 await。
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import secrets
import sys
import threading
import time
import wave

try:
    from websockets.asyncio.server import serve as ws_serve
    from websockets.exceptions import ConnectionClosed
except Exception:                                   # 旧版 websockets
    from websockets import serve as ws_serve        # type: ignore
    from websockets.exceptions import ConnectionClosed  # type: ignore


def wav_b64(mono, sr: int = 44100) -> tuple[str, float]:
    """float32 单声道 → 16bit WAV 的 base64（给前端 <audio> 直接播）。"""
    import numpy as np
    x = np.asarray(mono, dtype=np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm)
    return base64.b64encode(buf.getvalue()).decode("ascii"), round(len(x) / float(sr), 2)


def build_config_summary(radio) -> dict:
    """给设置页看的脱敏配置摘要（绝不返回 key 明文）。"""
    cfg = radio.cfg
    from . import tts_providers as tp
    cur = getattr(radio.tts, "name", cfg.tts.engine)
    try:
        conf = set(tp.configured(cfg))
    except Exception:
        conf = set()
    engines = [{
        "name": name,
        "label": str(getattr(cls, "label", name)),
        "configured": name in conf,
        "current": name == cur,
    } for name, cls in tp.REGISTRY.items()]
    voice = str(getattr(radio.tts, "voice", "") or (radio.hosts[0].get("voice_id", "") if radio.hosts else ""))
    return {
        "llm": {"model": cfg.llm.model, "base_url": cfg.llm.base_url, "key_set": bool(cfg.llm.api_key)},
        "tts": {"engine": cur, "label": str(getattr(radio.tts, "label", cur)), "voice_id": voice,
                "key_set": cur in conf, "engines": engines},
        "hosts": [{"name": h.get("name"), "voice_id": h.get("voice_id", "")} for h in radio.hosts],
        "music_dirs": radio._dirs(),
        "letters": {"every": cfg.letters.every, "auto_generate": cfg.letters.auto_generate,
                    "pending": len(radio.box.pending()) if radio.box else 0},
        "radio": {"speak_every": cfg.radio.speak_every, "long_every": cfg.radio.long_every,
                  "crossfade": cfg.radio.crossfade, "duck_db": cfg.radio.duck_db,
                  "emotion_tags": cfg.radio.emotion_tags, "mode": cfg.radio.mode,
                  "letter_every": cfg.letters.every,
                  "talk_lines_min": cfg.radio.talk_lines_min, "talk_lines_max": cfg.radio.talk_lines_max,
                  "long_lines_min": cfg.radio.long_lines_min, "long_lines_max": cfg.radio.long_lines_max},
        "volume": radio.volume, "muted": radio.muted,
        "persona": {"show": cfg.persona.show, "city": cfg.persona.city},
    }


def build_setup_status(radio) -> dict:
    """首次配置 / 密钥状态摘要（只回布尔，不回 key）。"""
    cfg = radio.cfg
    from . import config as config_mod
    volc3_key = ((cfg.raw.get("tts", {}) or {}).get("volc3", {}) or {}).get("api_key") or ""
    return {
        "ready": bool(cfg.llm.api_key),
        "has_llm_key": bool(cfg.llm.api_key),
        "has_volc3_key": bool(volc3_key),
        "llm_base_url": cfg.llm.base_url,
        "llm_model": cfg.llm.model,
        "config_path": cfg.path,
        "secrets_path": str(config_mod.secrets_path(cfg)),
    }


class Hub:
    def __init__(self, radio, loop: asyncio.AbstractEventLoop, token: str, on_shutdown=None):
        self.radio = radio
        self.loop = loop
        self.token = token
        self.on_shutdown = on_shutdown
        self.clients: set = set()
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=500)

    # ---- 引擎线程调用 ----
    def on_engine_event(self, ev: dict) -> None:
        try:
            self.loop.call_soon_threadsafe(self.queue.put_nowait, ev)
        except Exception:
            pass

    # ---- 广播 ----
    async def broadcaster(self) -> None:
        while True:
            ev = await self.queue.get()
            try:
                msg = json.dumps({"type": "event", **ev}, ensure_ascii=False)
            except Exception as exc:
                print("[ws] skip unserializable event:", exc, flush=True)
                continue
            dead = []
            for ws in list(self.clients):
                try:
                    await ws.send(msg)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self.clients.discard(ws)

    # ---- 命令 ----
    def handle_cmd(self, cmd: str, payload: dict) -> dict:
        r = self.radio
        if cmd == "get_state":
            return r.snapshot()
        if cmd == "pause":
            r.pause(); return {"paused": True}
        if cmd == "resume":
            r.resume(); return {"paused": False}
        if cmd == "toggle":
            if r._pause_evt.is_set():
                r.resume(); return {"paused": False}
            r.pause(); return {"paused": True}
        if cmd == "next":
            r.skip_next(); return {"queued": True}
        if cmd == "skip_talk":
            r.skip_talk(); return {"queued": True}
        if cmd == "set_config":
            return r.apply_config(dict(payload or {}))
        if cmd == "set_preset":
            return r.apply_preset(str((payload or {}).get("name", "chatty")))
        if cmd == "get_config":
            return build_config_summary(r)
        if cmd == "audition":
            return self._audition(payload or {})
        if cmd == "test_tts":
            return self._test_tts(payload or {})
        if cmd == "test_llm":
            return self._test_llm(payload or {})
        if cmd == "library_info":
            return r.library_info()
        if cmd == "rescan":
            return r.rescan()
        if cmd == "add_dir":
            return self._add_dir(str((payload or {}).get("path", "")).strip())
        if cmd == "remove_dir":
            return self._remove_dir(str((payload or {}).get("path", "")).strip())
        if cmd == "track_preview":
            return self._track_preview(payload or {})
        if cmd == "lyrics":
            # 内嵌 → 同名 .lrc → 网易云在线（带缓存）；在线请求可能慢，ws 层用 to_thread 调它
            from . import lyrics as lyrics_mod
            p = payload or {}
            return lyrics_mod.get_lyrics(str(p.get("title", "")), str(p.get("artist", "")), str(p.get("path", "")))
        if cmd == "set_volume":
            return r.set_volume((payload or {}).get("volume", 70))
        if cmd == "mute":
            return r.set_muted(bool((payload or {}).get("mute", True)))
        if cmd == "letters_list":
            return self._letters_payload()
        if cmd == "letters_generate":
            return self._letters_generate(payload or {})
        if cmd == "letters_clear":
            return self._letters_clear()
        if cmd == "letters_play":
            return self._letters_play(payload or {})
        if cmd == "setup_status":
            return build_setup_status(r)
        if cmd == "save_secrets":
            return self._save_secrets(payload or {})
        if cmd == "export_show":
            return self._export_show(payload or {})
        if cmd == "quick_cart":
            return r.quick_cart(str((payload or {}).get("id", "ident")))
        if cmd == "shutdown":
            if self.on_shutdown:
                self.loop.call_soon(self.on_shutdown)
            return {"shutting_down": True}
        raise ValueError(f"unknown cmd: {cmd}")

    # ---- M2：试听 / 配置 / 曲库 / 来信 ----

    def _box(self):
        from .letters import LetterBox
        r = self.radio
        return r.box if r.box is not None else LetterBox(r.cfg.letters.path)

    def _letters_payload(self) -> dict:
        letters = [l.to_dict() for l in self._box().load()]
        pending = sum(1 for l in letters if not l.get("used") and (l.get("text") or "").strip())
        return {"letters": letters, "pending": pending}

    def _audition(self, payload: dict) -> dict:
        r = self.radio
        text = str(payload.get("text") or "").strip() or "你好，这里是夜航船，我是你的电台主持人。"
        voice = str(payload.get("voice_id") or "").strip()
        from .tts_providers import build_engine
        eng = r.tts
        if voice:
            cur_name = getattr(r.tts, "name", r.cfg.tts.engine)
            if cur_name == "volc3" or r.cfg.tts.engine == "volc3":
                eng = build_engine("volc3", r.cfg)
                eng.voice = voice
            elif voice != getattr(r.tts, "voice", None):
                raise ValueError("当前 TTS 引擎不支持指定音色试听（仅豆包 3.0 支持）")
        mono = eng.synth(text)
        b64, dur = wav_b64(mono)
        return {"voice_id": voice or str(getattr(eng, "voice", "")), "mime": "audio/wav",
                "audio_base64": b64, "duration": dur, "text": text}

    def _test_tts(self, payload: dict) -> dict:
        r = self.radio
        text = str(payload.get("text") or "").strip() or "你好，这里是夜航船，正在测试当前的声音。"
        mono = r.tts.synth(text)
        b64, dur = wav_b64(mono)
        return {"mime": "audio/wav", "audio_base64": b64, "duration": dur,
                "engine": getattr(r.tts, "name", r.cfg.tts.engine), "label": str(getattr(r.tts, "label", ""))}

    def _test_llm(self, payload: dict) -> dict:
        r = self.radio
        text = str(payload.get("text") or "用一句不超过30字的话，对深夜还在听电台的人打个招呼。").strip()
        t0 = time.monotonic()
        try:
            reply = r.writer._call(r.cfg.llm.model, [{"role": "user", "content": text}], 80)
            return {"ok": True, "model": r.cfg.llm.model, "latency_sec": round(time.monotonic() - t0, 2),
                    "reply": (reply or "").strip()[:200]}
        except Exception as exc:
            return {"ok": False, "model": r.cfg.llm.model, "latency_sec": round(time.monotonic() - t0, 2),
                    "error": f"{type(exc).__name__}: {exc}"}

    def _track_preview(self, payload: dict) -> dict:
        path = str(payload.get("path") or "").strip()
        if not path or not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")
        r = self.radio
        from .mixer import decode_audio
        buf = decode_audio(path, r.sr, 12.0)
        b64, dur = wav_b64(buf, r.sr)
        return {"mime": "audio/wav", "audio_base64": b64, "duration": dur, "path": path}

    def _add_dir(self, path: str) -> dict:
        r = self.radio
        path = os.path.abspath(path)
        if not path or not os.path.isdir(path):
            raise ValueError(f"目录不存在：{path}")
        from . import config as config_mod
        dirs = list(r._dirs())
        if not any(os.path.normcase(d) == os.path.normcase(path) for d in dirs):
            dirs.append(path)
        r.cfg.radio.music_dir = dirs[0]
        r.cfg.radio.music_dirs = dirs[1:]
        config_mod.save_overrides(r.cfg, {"radio": {"music_dir": dirs[0], "music_dirs": dirs[1:]}})
        return r.rescan()

    def _remove_dir(self, path: str) -> dict:
        r = self.radio
        dirs = [d for d in r._dirs() if os.path.normcase(d) != os.path.normcase(os.path.abspath(path))]
        if not dirs:
            raise ValueError("至少要保留一个音乐目录")
        from . import config as config_mod
        r.cfg.radio.music_dir = dirs[0]
        r.cfg.radio.music_dirs = dirs[1:]
        config_mod.save_overrides(r.cfg, {"radio": {"music_dir": dirs[0], "music_dirs": dirs[1:]}})
        return r.rescan()

    def _letters_generate(self, payload: dict) -> dict:
        from .letters import generate_letters
        r = self.radio
        try:
            n = int(payload.get("n") or 3)
        except (TypeError, ValueError):
            n = 3
        n = max(1, min(10, n))
        box = self._box()
        new = generate_letters(r.cfg, r.all_tracks, n)
        for l in new:
            box.add(l)
        data = self._letters_payload()
        data["added"] = len(new)
        r.emit("letters_changed", letters=data["letters"], pending=data["pending"])
        return data

    def _letters_clear(self) -> dict:
        self._box().save([])
        self.radio.emit("letters_changed", letters=[], pending=0)
        return {"letters": [], "pending": 0}

    def _save_secrets(self, payload: dict) -> dict:
        r = self.radio
        from . import config as config_mod
        from .llm import DJWriter
        from .tts_providers import build_engine
        keys = ("llm_api_key", "llm_base_url", "llm_model", "volc3_api_key")
        updates = {k: str(payload.get(k) or "").strip() for k in keys}
        config_mod.save_secrets(r.cfg, updates)
        # 重新读一遍 secrets.toml → 更新内存里的 cfg（保持同一个 cfg 对象，writer/writer.cfg 都指向它）
        fresh = config_mod.load(r.cfg.path) if r.cfg.path else config_mod.load()
        r.cfg.llm.api_key = fresh.llm.api_key
        r.cfg.llm.base_url = fresh.llm.base_url
        r.cfg.llm.model = fresh.llm.model
        r.cfg.raw = fresh.raw
        try:
            r.writer.client = DJWriter(r.cfg, use_tags=getattr(r.writer, "use_tags", False)).client
        except Exception as exc:
            print(f"[配置] 重建 LLM 客户端失败：{exc}")
        try:
            r.tts = build_engine(r.cfg.tts.engine, r.cfg)
            if hasattr(r.writer, "use_tags"):
                r.writer.use_tags = bool(r.cfg.radio.emotion_tags) and bool(getattr(r.tts, "supports_tags", False))
        except Exception as exc:
            print(f"[配置] 重建 TTS 失败：{exc}")
        r.emit("config", applied={"secrets": True})
        return build_setup_status(r)

    def _export_show(self, payload: dict) -> dict:
        r = self.radio
        try:
            n = int(payload.get("tracks") or 3)
        except (TypeError, ValueError):
            n = 3
        n = max(1, min(10, n))

        def job() -> None:
            t0 = time.monotonic()
            try:
                from .export import export_show
                path = export_show(r, n)
                r.emit("export_done", path=str(path), tracks=n, seconds=round(time.monotonic() - t0, 1))
            except Exception as exc:
                r.emit("export_failed", error=f"{type(exc).__name__}: {exc}")

        threading.Thread(target=job, daemon=True).start()
        return {"started": True, "tracks": n}

    def _letters_play(self, payload: dict) -> dict:
        r = self.radio
        lid = str(payload.get("id") or "")
        target = next((l for l in self._box().load() if l.id == lid), None)
        if target is None:
            raise ValueError(f"找不到这封来信：{lid}")
        r.queue_letter(target)
        return {"queued": True, "id": lid}

    # ---- 连接 ----
    async def handler(self, ws) -> None:
        authed = False
        try:
            while True:
                raw = await ws.recv()
                try:
                    msg = json.loads(raw)
                except Exception:
                    await ws.send(json.dumps({"type": "error", "message": "bad json"}))
                    continue
                mtype = msg.get("type")
                if mtype == "auth":
                    if secrets.compare_digest(str(msg.get("token", "")), self.token):
                        authed = True
                        self.clients.add(ws)
                        await ws.send(json.dumps({"type": "auth_ok"}))
                        await ws.send(json.dumps({"type": "event", "event": "state",
                                                  "data": self.radio.snapshot(), "ts": time.time()}))
                    else:
                        await ws.send(json.dumps({"type": "auth_fail"}))
                        await ws.close()
                        return
                    continue
                if not authed:
                    await ws.send(json.dumps({"type": "error", "message": "auth required"}))
                    continue
                if mtype == "cmd":
                    try:
                        if msg.get("cmd") == "lyrics":
                            # 联网搜歌词最长几秒，丢线程里不堵事件循环
                            data = await asyncio.to_thread(self.handle_cmd, "lyrics", msg.get("payload") or {})
                        else:
                            data = self.handle_cmd(msg.get("cmd", ""), msg.get("payload") or {})
                        await ws.send(json.dumps({"type": "ack", "cmd": msg.get("cmd"), "ok": True,
                                                  "data": data}, ensure_ascii=False))
                    except Exception as exc:
                        await ws.send(json.dumps({"type": "ack", "cmd": msg.get("cmd"), "ok": False,
                                                  "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        except ConnectionClosed:
            pass
        finally:
            self.clients.discard(ws)


async def amain(radio, port: int = 0, token: str = "", on_shutdown=None) -> None:
    loop = asyncio.get_running_loop()
    hub = Hub(radio, loop, token or secrets.token_hex(12), on_shutdown)
    radio.subscribe(hub.on_engine_event)
    hub._task = asyncio.create_task(hub.broadcaster())   # 必须持有引用，否则会被 GC 掉
    hub._task.add_done_callback(lambda t: print('[ws] broadcaster exited:', t.exception(), flush=True))
    async with ws_serve(hub.handler, "127.0.0.1", port, ping_interval=None) as server:
        actual = server.sockets[0].getsockname()[1]
        print("READY " + json.dumps({"port": actual, "token": hub.token, "pid": __import__("os").getpid()}),
              flush=True)
        if on_shutdown is not None:
            await asyncio.Event().wait()
        else:
            await server.serve_forever()


def serve(radio, port: int = 0, token: str = "") -> None:
    """阻塞跑服务（直到 Ctrl+C / 引擎停止）。"""
    async def _main():
        stop = asyncio.Event()

        def _shutdown():
            stop.set()

        task = asyncio.create_task(amain(radio, port, token, on_shutdown=_shutdown))
        await stop.wait()
        task.cancel()
        radio.stop()

    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        radio.stop()
