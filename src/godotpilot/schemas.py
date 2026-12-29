from typing import Any, Literal
from pydantic import BaseModel, Field
import uuid


class BridgeRequest(BaseModel):
    """Message sent FROM Python TO the Godot EditorPlugin."""
    # WHY: A unique ID lets us match responses to requests reliably.
    id: str = Field(default_factory=lambda: f"req-{uuid.uuid4().hex[:8]}")
    operation: str
    payload: dict[str, Any] = Field(default_factory=dict)


class BridgeResponse(BaseModel):
    """Message sent FROM Godot EditorPlugin BACK to Python."""
    id: str
    status: Literal["success", "error"]
    data: dict[str, Any] | None = None
    error: str | None = None
    error_code: str | None = None  # e.g., EDITOR_NOT_CONNECTED, TIMEOUT