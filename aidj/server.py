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
import json
import secrets
import sys
import time

try:
    from websockets.asyncio.server import serve as ws_serve
    from websockets.exceptions import ConnectionClosed
except Exception:                                   # 旧版 websockets
    from websockets import serve as ws_serve        # type: ignore
    from websockets.exceptions import ConnectionClosed  # type: ignore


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
        if cmd == "shutdown":
            if self.on_shutdown:
                self.loop.call_soon(self.on_shutdown)
            return {"shutting_down": True}
        raise ValueError(f"unknown cmd: {cmd}")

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
