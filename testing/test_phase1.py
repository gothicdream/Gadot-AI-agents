import pytest
from pathlib import Path
from godotpilot import config
from godotpilot.schemas import BridgeRequest, BridgeResponse
from godotpilot.bridge_client import GodotBridgeClient


# --- TEST CASE 1: Path Security (tests config.py) ---
def test_resolve_safe_path_allows_valid_res_path(tmp_path, monkeypatch):
    # WHY: Temporarily point GODOT_PROJECT_ROOT to a fake temp folder so tests are isolated.
    monkeypatch.setattr(config, "GODOT_PROJECT_ROOT", tmp_path.resolve())

    result = config.resolve_safe_path("res://scenes/player.tscn")
    assert result == (tmp_path / "scenes" / "player.tscn").resolve()


def test_resolve_safe_path_blocks_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "GODOT_PROJECT_ROOT", tmp_path.resolve())

    # WHY: The AI must NEVER be able to escape the project folder using '..'.
    with pytest.raises(ValueError, match="INVALID_PATH"):
        config.resolve_safe_path("res://../../Windows/System32/cmd.exe")


def test_resolve_safe_path_requires_res_prefix(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "GODOT_PROJECT_ROOT", tmp_path.resolve())

    # WHY: Reject raw OS paths like 'C:/...' so all tools use uniform Godot 'res://' paths.
    with pytest.raises(ValueError, match="INVALID_PATH"):
        config.resolve_safe_path("C:/secret/file.txt")


# --- TEST CASE 2: Schema Contracts (tests schemas.py) ---
def test_bridge_request_generates_unique_ids():
    req1 = BridgeRequest(operation="ping")
    req2 = BridgeRequest(operation="ping")

    # WHY: Every request needs a unique ID to match responses accurately.
    assert req1.id.startswith("req-")
    assert req1.id != req2.id


def test_bridge_response_rejects_invalid_status():
    # WHY: Only "success" or "error" are valid; anything else must fail validation.
    with pytest.raises(Exception):
        BridgeResponse(id="req-123", status="maybe")


# --- TEST CASE 3: Offline Godot Handling (tests bridge_client.py) ---
@pytest.mark.asyncio
async def test_bridge_returns_clean_error_when_godot_closed(monkeypatch):
    # WHY: Point to an unused port so we simulate Godot being closed.
    monkeypatch.setattr("godotpilot.bridge_client.BRIDGE_PORT", 6599)
    client = GodotBridgeClient()

    resp = await client.send("ping")

    assert resp.status == "error"
    assert resp.error_code == "EDITOR_NOT_CONNECTED"
    assert client._ws is None  # WHY: Ensure broken socket is reset for future retries.