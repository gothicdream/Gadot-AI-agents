"""Async client for the Godot editor plugin's WebSocket bridge."""
import asyncio
import itertools
import json

import websockets


class BridgeError(Exception):
    """Raised when the editor is unreachable or a command fails."""


class EditorBridge:
    def __init__(self, url: str = "ws://127.0.0.1:6505"):
        self.url = url
        self._ws = None
        self._ids = itertools.count(1)
        self._lock = asyncio.Lock()

    async def _connect(self) -> None:
        if self._ws is not None:
            return
        try:
            self._ws = await websockets.connect(
                self.url, max_size=32 * 1024 * 1024, open_timeout=3
            )
        except (OSError, asyncio.TimeoutError) as e:
            raise BridgeError(
                f"Cannot reach the Godot editor at {self.url}. Open the project in the "
                "Godot editor and enable the 'Godot 2D Agent' plugin "
                "(Project > Project Settings > Plugins)."
            ) from e

    async def call(self, command: str, **params):
        async with self._lock:  # one request at a time keeps ids trivially matched
            await self._connect()
            rid = next(self._ids)
            try:
                await self._ws.send(
                    json.dumps({"id": rid, "command": command, "params": params})
                )
                raw = await asyncio.wait_for(self._ws.recv(), timeout=30)
            except (websockets.ConnectionClosed, asyncio.TimeoutError) as e:
                self._ws = None
                raise BridgeError(f"Editor connection failed during '{command}': {e!r}") from e
        reply = json.loads(raw)
        if not reply.get("ok"):
            raise BridgeError(reply.get("error", "Unknown editor error"))
        return reply.get("result")
