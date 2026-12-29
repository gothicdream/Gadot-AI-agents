import asyncio
import json
import websockets
from websockets.exceptions import WebSocketException

from .config import BRIDGE_HOST, BRIDGE_PORT, REQUEST_TIMEOUT_SEC
from .schemas import BridgeRequest, BridgeResponse


class GodotBridgeClient:
    """Manages a single persistent WebSocket connection to the Godot EditorPlugin."""

    def __init__(self) -> None:
        self._ws = None
        # WHY: Godot's scene tree is not thread-safe. This lock ensures
        # the AI executes one editor mutation at a time.
        self._lock = asyncio.Lock()

    async def _ensure_connected(self) -> None:
        """Connects to Godot only if not already connected."""
        if self._ws is not None and self._ws.state.name == "OPEN":
            return

        uri = f"ws://{BRIDGE_HOST}:{BRIDGE_PORT}"
        try:
            # WHY: Fail fast (2s) if Godot isn't open.
            self._ws = await asyncio.wait_for(websockets.connect(uri), timeout=2.0)
        except TimeoutError as exc:
            # WHY: A timeout during *connect* means the editor isn't reachable,
            # not that a running command timed out. Convert to OSError so send()
            # returns EDITOR_NOT_CONNECTED.
            raise OSError(f"Connection timed out after 2.0s ({uri})") from exc

    async def send(self, operation: str, payload: dict | None = None) -> BridgeResponse:
        """Sends one validated command to Godot and waits for its response."""
        req = BridgeRequest(operation=operation, payload=payload or {})

        async with self._lock:
            try:
                await self._ensure_connected()
                await self._ws.send(req.model_dump_json())

                # WHY: Bound wait time so a crashed/paused editor doesn't freeze the agent.
                raw_reply = await asyncio.wait_for(
                    self._ws.recv(), timeout=REQUEST_TIMEOUT_SEC
                )
                return BridgeResponse.model_validate_json(raw_reply)

            except TimeoutError:
                return BridgeResponse(
                    id=req.id,
                    status="error",
                    error_code="TIMEOUT",
                    error=f"Godot did not respond to '{operation}' within {REQUEST_TIMEOUT_SEC}s.",
                )
            except (OSError, WebSocketException) as exc:
                # Reset broken socket so the next call tries a fresh connection.
                self._ws = None
                return BridgeResponse(
                    id=req.id,
                    status="error",
                    error_code="EDITOR_NOT_CONNECTED",
                    error=f"Could not reach Godot editor on {BRIDGE_HOST}:{BRIDGE_PORT}. ({exc})",
                )