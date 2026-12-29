from pathlib import Path
import configparser
from .config import GODOT_PROJECT_ROOT, resolve_safe_path

# WHY: Skip cache, git, and third-party addon folders so the AI only sees YOUR game files.
IGNORED_DIRS = {".godot", ".git", ".venv", "__pycache__", "addons"}
ALLOWED_EXTENSIONS = {".gd", ".tscn", ".tres", ".cfg", ".godot", ".json", ".md", ".txt"}


def get_project_info() -> dict:
    """Reads project.godot and returns a compact summary of project settings."""
    project_file = GODOT_PROJECT_ROOT / "project.godot"
    if not project_file.exists():
        return {
            "status": "error",
            "error_code": "PROJECT_NOT_FOUND",
            "error": f"No project.godot found at {GODOT_PROJECT_ROOT}",
        }

    # WHY: project.godot uses INI-like sections ([application], [display], etc.).
    # which Python's configparser rejects unless we prepend a dummy [global] header.
    raw_text = project_file.read_text(encoding="utf-8")
    parser = configparser.ConfigParser(strict=False)
    parser.read_string("[global]\n" + raw_text)

    app = parser["application"] if "application" in parser else {}
    return {
        "status": "success",
        "data": {
            "project_root": str(GODOT_PROJECT_ROOT),
            "name": app.get("config/name", "Unknown").strip('"'),
            "main_scene": app.get("run/main_scene", "None").strip('"'),
        },
    }


def scan_project(max_files: int = 100) -> dict:
    """Returns a compact inventory of scenes, scripts, and resources."""
    if not GODOT_PROJECT_ROOT.exists():
        return {"status": "error", "error_code": "PROJECT_NOT_FOUND", "error": "Project root missing."}

    scenes: list[str] = []
    scripts: list[str] = []
    other: list[str] = []

    for path in sorted(GODOT_PROJECT_ROOT.rglob("*")):
        # WHY: Skip ignored directories quickly before inspecting files.
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue

        rel = "res://" + path.relative_to(GODOT_PROJECT_ROOT).as_posix()
        if path.suffix == ".tscn":
            scenes.append(rel)
        elif path.suffix == ".gd":
            scripts.append(rel)
        elif path.suffix in ALLOWED_EXTENSIONS:
            other.append(rel)

        if len(scenes) + len(scripts) + len(other) >= max_files:
            break

    return {
        "status": "success",
        "data": {
            "scenes": scenes,
            "scripts": scripts,
            "other": other,
            "truncated": (len(scenes) + len(scripts) + len(other)) >= max_files,
        },
    }


def read_project_file(res_path: str, max_lines: int = 200) -> dict:
    """Safely reads a text file inside the project root, bounded by max_lines."""
    try:
        target = resolve_safe_path(res_path)
    except ValueError as exc:
        return {"status": "error", "error_code": "INVALID_PATH", "error": str(exc)}

    if not target.exists() or not target.is_file():
        return {"status": "error", "error_code": "FILE_NOT_FOUND", "error": f"File not found: {res_path}"}

    if target.suffix not in ALLOWED_EXTENSIONS:
        return {
            "status": "error",
            "error_code": "UNSUPPORTED_FILE_TYPE",
            "error": f"Reading '{target.suffix}' files is not allowed.",
        }

    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    truncated = len(lines) > max_lines
    content = "\n".join(lines[:max_lines])

    return {
        "status": "success",
        "data": {
            "path": res_path,
            "total_lines": len(lines),
            "truncated": truncated,
            "content": content,
        },
    }