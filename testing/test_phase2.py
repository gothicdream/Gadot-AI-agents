
import asyncio
import os
import subprocess
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from godotpilot.bridge_client import GodotBridgeClient
from godotpilot.project_reader import get_project_info, read_project_file, scan_project

results: list[tuple[str, bool, str]] = []


def record(name: str, passed: bool, detail: str = "") -> None:
    """Stores each check result so we can print a clean summary at the end."""
    results.append((name, passed, detail))
    icon = "PASS" if passed else "FAIL"
    print(f"[{icon}] {name}" + (f" -> {detail}" if detail else ""))


def check_pytest() -> None:
    # WHY: Always verify offline unit tests first (fast, catches regressions).
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        capture_output=True,
        text=True,
    )
    record("Unit Tests (pytest)", proc.returncode == 0, proc.stdout.strip().splitlines()[-1])


def check_phase2_reader() -> None:
    # WHY: Verify Phase 2 Python-side project inspection without needing WebSockets.
    info = get_project_info()
    record(
        "Phase 2: get_project_info",
        info.get("status") == "success",
        f"name={info.get('data', {}).get('name')}",
    )

    scan = scan_project()
    scripts = scan.get("data", {}).get("scripts", [])
    # WHY: Ensure ignored folders like addons/ are excluded from the AI's project map.
    no_addons = not any(p.startswith("res://addons/") for p in scripts)
    record(
        "Phase 2: scan_project (skips addons/)",
        scan.get("status") == "success" and no_addons,
        f"scenes={len(scan.get('data', {}).get('scenes', []))}, scripts={len(scripts)}",
    )

    bad_read = read_project_file("res://../../Windows/win.ini")
    record(
        "Phase 2: read_project_file blocks traversal",
        bad_read.get("error_code") == "INVALID_PATH",
        bad_read.get("error_code", ""),
    )


async def check_live_bridge() -> None:
    # WHY: Verify live WebSocket communication with the open Godot 4.8 Editor.
    client = GodotBridgeClient()

    ping_resp = await client.send("ping")
    record(
        "Phase 1: Live Godot ping",
        ping_resp.status == "success",
        str(ping_resp.data or ping_resp.error),
    )

    deny_resp = await client.send("delete_everything")
    record(
        "Phase 1: Allowlist rejects unknown op",
        deny_resp.status == "error" and deny_resp.error_code == "OPERATION_NOT_SUPPORTED",
        str(deny_resp.error_code),
    )

    tree_resp = await client.send("get_scene_tree")
    record(
        "Phase 2: Live get_scene_tree",
        tree_resp.status == "success",
        f"scene={tree_resp.data.get('scene_path') if tree_resp.data else None}",
    )


async def check_mcp_stdio() -> None:
    # WHY: Verify the full MCPServer over stdin/stdout using the exact .venv Python.
    env = os.environ.copy()
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "godotpilot.mcp_server"],
        env=env,
    )
    try:
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                tool_names = [t.name for t in tools.tools]
                res = await session.call_tool("godot_ping", {})
                ok = "godot_ping" in tool_names and "pong" in str(res.content)
                record("Phase 1+2: MCP stdio end-to-end", ok, f"tools={tool_names}")
    except Exception as exc:
        record("Phase 1+2: MCP stdio end-to-end", False, repr(exc))


async def main() -> None:
    print("=== GodotPilot Automated Verification ===\n")
    check_pytest()
    check_phase2_reader()
    await check_live_bridge()
    await check_mcp_stdio()

    passed_count = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\nSummary: {passed_count}/{total} checks passed.")
    if passed_count != total:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())