import subprocess
from .config import GODOT_BIN, GODOT_PROJECT_ROOT
import json

def run_godot_headless(scene_res_path: str | None = None, timeout_sec: int = 10) -> dict:
    """
    Runs Godot in headless mode for a few seconds to capture parser & runtime errors.
    """
    if not (GODOT_PROJECT_ROOT / "project.godot").exists():
        return {"status": "error", "error_code": "PROJECT_NOT_FOUND", "error": "No project.godot found."}

    # WHY: --headless avoids opening a GUI window; --quit-after 3 auto-exits after 3s.
    cmd = [GODOT_BIN, "--headless", "--path", str(GODOT_PROJECT_ROOT), "--quit-after", "3"]
    if scene_res_path:
        if not scene_res_path.startswith("res://"):
            return {"status": "error", "error_code": "INVALID_PATH", "error": "Scene must start with res://"}
        cmd.append(scene_res_path)

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError:
        return {
            "status": "error",
            "error_code": "GODOT_BIN_NOT_FOUND",
            "error": f"Could not find Godot executable: {GODOT_BIN}. Set GODOT_BIN env var.",
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "error_code": "TIMEOUT",
            "error": f"Godot headless run timed out after {timeout_sec}s.",
        }

    combined = (proc.stdout + "\n" + proc.stderr).strip()
    # WHY: Pull out just the error lines so the AI can spot bugs without reading noise.
    errors = [
        line for line in combined.splitlines()
        if any(tag in line for tag in ("ERROR:", "SCRIPT ERROR:", "Parse Error:"))
    ]

    return {
        "status": "success" if proc.returncode == 0 and not errors else "error",
        "data": {
            "exit_code": proc.returncode,
            "error_count": len(errors),
            "errors": errors[:20],       # Cap to 20 errors to save tokens
            "raw_log_tail": "\n".join(combined.splitlines()[-30:]),
        },
        "error": f"Found {len(errors)} error(s) during Godot run." if errors else None,
    }

def run_gameplay_test(
    scene_res_path: str,
    action: str = "ui_right",
    hold_sec: float = 0.4,
    expect_moved: bool = True,
) -> dict:
    """
    Launches a scene headless, simulates holding an Input action,
    and asserts whether the root Node2D moved.
    """
    if not scene_res_path.startswith("res://") or not scene_res_path.endswith(".tscn"):
        return {"status": "error", "error_code": "INVALID_PATH", "error": "Scene must be res://...tscn"}

    harness_path = GODOT_PROJECT_ROOT / ".godotpilot_test_harness.gd"

    # WHY: Use a temporary SceneTree script so we can test any scene without modifying it.
    harness_code = f"""extends SceneTree

func _init() -> void:
\tcall_deferred("_run_test")

func _run_test() -> void:
\tvar packed := load("{scene_res_path}")
\tif packed == null:
\t\tprint("GODOTPILOT_TEST_RESULT:" + JSON.stringify({{"ok": false, "error": "Failed to load scene"}}))
\t\tquit(1)
\t\treturn

\tvar inst = packed.instantiate()
\troot.add_child(inst)
\tawait process_frame

\tvar start_pos: Vector2 = inst.position if inst is Node2D else Vector2.ZERO
\tInput.action_press("{action}")
\tawait create_timer({hold_sec}).timeout
\tInput.action_release("{action}")
\tawait process_frame

\tvar end_pos: Vector2 = inst.position if inst is Node2D else Vector2.ZERO
\tvar dist := start_pos.distance_to(end_pos)
\tprint("GODOTPILOT_TEST_RESULT:" + JSON.stringify({{
\t\t"ok": true,
\t\t"action": "{action}",
\t\t"start": [start_pos.x, start_pos.y],
\t\t"end": [end_pos.x, end_pos.y],
\t\t"distance_moved": snapped(dist, 0.01)
\t}}))
\tquit(0)
"""
    harness_path.write_text(harness_code, encoding="utf-8")
    try:
        proc = subprocess.run(
            [GODOT_BIN, "--headless", "--path", str(GODOT_PROJECT_ROOT), "-s", "res://.godotpilot_test_harness.gd"],
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:
        return {"status": "error", "error_code": "TEST_RUN_FAILED", "error": str(exc)}
    finally:
        # WHY: Always clean up the temporary harness even if Godot errors out.
        if harness_path.exists():
            harness_path.unlink()

    for line in proc.stdout.splitlines():
        if line.startswith("GODOTPILOT_TEST_RESULT:"):
            payload = json.loads(line.removeprefix("GODOTPILOT_TEST_RESULT:"))
            moved = payload.get("distance_moved", 0) > 0.1
            passed = payload.get("ok", False) and (moved == expect_moved)
            return {
                "status": "success" if passed else "error",
                "data": {**payload, "passed": passed, "expected_moved": expect_moved},
                "error": None if passed else "Gameplay assertion failed.",
            }

    return {
        "status": "error",
        "error_code": "NO_TEST_RESULT",
        "error": "Harness did not output GODOTPILOT_TEST_RESULT.",
        "data": {"stderr": proc.stderr[-500:]},
    }