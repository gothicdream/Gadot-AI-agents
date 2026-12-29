import difflib
import shutil
from .config import resolve_safe_path

# WHY: Never let the AI overwrite project.godot or binary assets directly.
WRITABLE_EXTENSIONS = {".gd"}


def write_script(res_path: str, content: str) -> dict:
    """
    Creates or updates a .gd script inside the project root.
    Creates a .bak backup if the file already exists and returns a unified diff.
    """
    try:
        target = resolve_safe_path(res_path)
    except ValueError as exc:
        return {"status": "error", "error_code": "INVALID_PATH", "error": str(exc)}

    if target.suffix not in WRITABLE_EXTENSIONS:
        return {
            "status": "error",
            "error_code": "VALIDATION_FAILED",
            "error": f"Only {WRITABLE_EXTENSIONS} files can be written with this tool.",
        }

    # Ensure parent folders (e.g., res://scripts/) exist
    target.parent.mkdir(parents=True, exist_ok=True)

    old_lines: list[str] = []
    backup_path: str | None = None
    if target.exists():
        old_lines = target.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        # WHY: Simple local safety net—keep a .bak copy before overwriting.
        bak = target.with_suffix(target.suffix + ".bak")
        shutil.copy2(target, bak)
        backup_path = str(bak.name)

    new_lines = content.splitlines(keepends=True)
    diff = "".join(
        difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{res_path}", tofile=f"b/{res_path}")
    )

    target.write_text(content, encoding="utf-8")

    return {
        "status": "success",
        "data": {
            "path": res_path,
            "backup": backup_path,
            "diff": diff or "(new file created)",
        },
    }