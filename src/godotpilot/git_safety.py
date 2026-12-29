import subprocess
from .config import GODOT_PROJECT_ROOT


def _run_git(args: list[str]) -> subprocess.CompletedProcess:
    """Runs a read-only or safe git command inside the Godot project folder."""
    return subprocess.run(
        ["git", *args],
        cwd=str(GODOT_PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def git_status() -> dict:
    """Returns the current branch and list of changed/untracked files."""
    if not (GODOT_PROJECT_ROOT / ".git").exists():
        return {
            "status": "error",
            "error_code": "GIT_NOT_INITIALIZED",
            "error": f"No .git repo found in {GODOT_PROJECT_ROOT}. Run 'git init' there first.",
        }

    branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    status_out = _run_git(["status", "--short"]).stdout.strip()
    files = [line for line in status_out.splitlines() if line.strip()]

    return {
        "status": "success",
        "data": {
            "branch": branch,
            "clean": len(files) == 0,
            "changed_files": files,
        },
    }


def git_checkpoint(message: str) -> dict:
    """
    Creates a safe Git commit checkpoint before or after assistant edits.
    Never runs destructive commands like reset --hard or clean -fd.
    """
    if not (GODOT_PROJECT_ROOT / ".git").exists():
        return {
            "status": "error",
            "error_code": "GIT_NOT_INITIALIZED",
            "error": f"No .git repo found in {GODOT_PROJECT_ROOT}.",
        }

    # WHY: Stage project files (excluding .godot cache if not in .gitignore) and commit.
    add_proc = _run_git(["add", "-A"])
    if add_proc.returncode != 0:
        return {"status": "error", "error_code": "GIT_ERROR", "error": add_proc.stderr.strip()}

    commit_proc = _run_git(["commit", "-m", f"[GodotPilot] {message}"])
    # Note: git commit returns 1 if there is nothing new to commit—handle that cleanly.
    if commit_proc.returncode != 0 and "nothing to commit" not in commit_proc.stdout.lower():
        return {"status": "error", "error_code": "GIT_ERROR", "error": commit_proc.stderr.strip()}

    short_sha = _run_git(["rev-parse", "--short", "HEAD"]).stdout.strip()
    return {
        "status": "success",
        "data": {
            "checkpoint_id": short_sha,
            "message": f"[GodotPilot] {message}",
        },
    }
    
def git_rollback_last() -> dict:
    """
Safely reverts ONLY the latest [GodotPilot] checkpoint commit.
Refuses if there are uncommitted user changes or if the last commit was made by the user.
"""
    if not (GODOT_PROJECT_ROOT / ".git").exists():
        return {"status": "error", "error_code": "GIT_NOT_INITIALIZED", "error": "No .git repo found."}

    # 1. Never overwrite uncommitted user work
    status_out = _run_git(["status", "--short"]).stdout.strip()
    if status_out:
        return {
            "status": "error",
            "error_code": "ROLLBACK_REFUSED",
            "error": "Working tree has uncommitted changes. Commit or stash your work before rolling back.",
        }

    # 2. Only revert commits created by GodotPilot
    last_msg = _run_git(["log", "-1", "--pretty=%s"]).stdout.strip()
    if not last_msg.startswith("[GodotPilot]"):
        return {
            "status": "error",
            "error_code": "ROLLBACK_REFUSED",
            "error": f"Last commit ('{last_msg}') was not created by GodotPilot. Refusing to revert user history.",
        }

    # 3. Safe non-destructive revert
    rev_proc = _run_git(["revert", "--no-edit", "HEAD"])
    if rev_proc.returncode != 0:
        return {"status": "error", "error_code": "GIT_ERROR", "error": rev_proc.stderr.strip()}

    new_sha = _run_git(["rev-parse", "--short", "HEAD"]).stdout.strip()
    return {
        "status": "success",
        "data": {"reverted_commit": last_msg, "new_head": new_sha},
    }