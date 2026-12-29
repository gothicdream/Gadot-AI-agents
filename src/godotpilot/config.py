from pathlib import Path
import os
from dotenv import load_dotenv

# WHY: Automatically load .env into os.environ so every script & MCP subprocess
# gets GODOT_PROJECT, GODOT_BIN, and GEMINI_API_KEY without manual $env: commands.
load_dotenv()

# WHY: Centralize settings so you never hardcode paths inside tool functions.
GODOT_PROJECT_ROOT = Path(os.getenv("GODOT_PROJECT", ".")).resolve()
GODOT_BIN = os.getenv("GODOT_BIN", "Godot_v4.8-stable_win64_console.exe")
BRIDGE_HOST = "127.0.0.1"  # WHY: Localhost only—never expose editor control to your LAN.
BRIDGE_PORT = int(os.getenv("GODOT_BRIDGE_PORT", "6505"))
REQUEST_TIMEOUT_SEC = 5.0  # WHY: Prevents the AI from hanging forever if Godot freezes.


def resolve_safe_path(res_path: str) -> Path:
    """
    Converts a Godot 'res://...' path into a real Windows path
    and ensures the AI cannot escape the project folder using '..'.
    """
    if not res_path.startswith("res://"):
        raise ValueError(f"INVALID_PATH: Path must start with 'res://', got '{res_path}'")

    # Strip 'res://' and resolve against the project root
    relative = res_path.removeprefix("res://").lstrip("/")
    target = (GODOT_PROJECT_ROOT / relative).resolve()

    # WHY: Security boundary—block '../../Windows/System32' style traversal.
    if not target.is_relative_to(GODOT_PROJECT_ROOT):
        raise ValueError(f"INVALID_PATH: '{res_path}' escapes the project root.")

    return target

def set_project_root(new_path: str) -> Path:
    """
    Validates and switches the active Godot project folder at runtime.
    """
    candidate = Path(new_path).expanduser().resolve()
    if not (candidate / "project.godot").exists():
        raise ValueError(f"No project.godot found in: {candidate}")

    global GODOT_PROJECT_ROOT
    GODOT_PROJECT_ROOT = candidate
    # WHY: Updating os.environ ensures newly spawned MCP subprocesses inherit the new project!
    os.environ["GODOT_PROJECT"] = str(candidate)
    return candidate