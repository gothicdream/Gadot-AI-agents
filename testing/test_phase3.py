r"""
End-to-end automated test for Phase 3 (Mutations + Headless Run/Debug Loop).
Run from project root:
    $env:GODOT_PROJECT = "C:\Users\GCS.ABHISHEK\Documents\testing-mcp"
    $env:GODOT_BIN = "C:\Python projects\godot-2d-agent\Godot_v4.8-stable_win64_console.exe"
    python testing/test_phase3.py
"""

import asyncio
import json
import os
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

results: list[tuple[str, bool, str]] = []

# WHY: Seed an intentional GDScript compile error to prove runner.py catches real bugs.
BAD_SCRIPT = """extends CharacterBody2D

func _ready() -> void:
\tprint(this_variable_does_not_exist)
"""

GOOD_SCRIPT = """extends CharacterBody2D

func _ready() -> void:
\tprint("Phase 3 test player ready!")
"""


def record(name: str, passed: bool, detail: str = "") -> None:
    results.append((name, passed, detail))
    print(f"[{'PASS' if passed else 'FAIL'}] {name}" + (f" -> {detail}" if detail else ""))


async def call_json(session: ClientSession, tool: str, args: dict) -> dict:
    """Helper to call an MCP tool and parse its JSON text response."""
    res = await session.call_tool(tool, args)
    return json.loads(res.content[0].text)


async def main() -> None:
    print("=== GodotPilot Phase 3 End-to-End Test ===\n")
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "godotpilot.mcp_server"],
        env=os.environ.copy(),
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()

            # 1. Verify all 11 tools are registered
            tools = [t.name for t in (await s.list_tools()).tools]
            expected = {
                "godot_ping", "godot_get_project_info", "godot_scan_project",
                "godot_read_file", "godot_get_scene_tree", "godot_create_scene",
                "godot_add_node", "godot_write_script", "godot_attach_script",
                "godot_save_scene", "godot_run_project",
            }
            record("1. All 11 MCP tools registered", expected.issubset(set(tools)), f"count={len(tools)}")

            # 2. Create scene & add child nodes
            c_res = await call_json(s, "godot_create_scene", {
                "scene_path": "res://scenes/phase3_test.tscn",
                "root_type": "CharacterBody2D",
            })
            record("2. Create CharacterBody2D scene", c_res.get("status") == "success", str(c_res.get("data")))

            n1 = await call_json(s, "godot_add_node", {"node_type": "Sprite2D", "node_name": "Sprite2D"})
            n2 = await call_json(s, "godot_add_node", {"node_type": "CollisionShape2D", "node_name": "CollisionShape2D"})
            record("3. Add Sprite2D & CollisionShape2D", n1.get("status") == "success" and n2.get("status") == "success")

            # 3. Verify live scene tree shows the new nodes
            tree = await call_json(s, "godot_get_scene_tree", {})
            children = [c["name"] for c in tree.get("data", {}).get("root", {}).get("children", [])]
            record("4. Scene tree reflects new nodes", "Sprite2D" in children and "CollisionShape2D" in children, f"children={children}")

            # 4. Write BROKEN script, attach, and save
            w_bad = await call_json(s, "godot_write_script", {"res_path": "res://scripts/phase3_test.gd", "content": BAD_SCRIPT})
            att = await call_json(s, "godot_attach_script", {"script_path": "res://scripts/phase3_test.gd"})
            sav = await call_json(s, "godot_save_scene", {})
            record(
                "5. Write broken script, attach & save",
                all(x.get("status") == "success" for x in (w_bad, att, sav)),
            )

            # 5. Run headless -> MUST fail and report the seeded error
            run_bad = await call_json(s, "godot_run_project", {"scene_res_path": "res://scenes/phase3_test.tscn"})
            err_count = run_bad.get("data", {}).get("error_count", 0)
            record(
                "6. Headless runner catches seeded error",
                run_bad.get("status") == "error" and err_count > 0,
                f"error_count={err_count}",
            )

            # 6. Fix script -> verify diff & .bak backup are returned
            w_good = await call_json(s, "godot_write_script", {"res_path": "res://scripts/phase3_test.gd", "content": GOOD_SCRIPT})
            has_bak = w_good.get("data", {}).get("backup") is not None
            has_diff = "---" in w_good.get("data", {}).get("diff", "")
            record("7. Fix script produces diff + .bak backup", w_good.get("status") == "success" and has_bak and has_diff)

            # 7. Re-run headless -> MUST succeed with 0 errors
            run_good = await call_json(s, "godot_run_project", {"scene_res_path": "res://scenes/phase3_test.tscn"})
            record(
                "8. Re-run passes with 0 errors",
                run_good.get("status") == "success" and run_good.get("data", {}).get("error_count") == 0,
                f"exit_code={run_good.get('data', {}).get('exit_code')}",
            )

            # 8. Safety boundary check on write_script
            bad_write = await call_json(s, "godot_write_script", {"res_path": "res://project.godot", "content": "hacked"})
            record("9. write_script blocks non-.gd files", bad_write.get("error_code") == "VALIDATION_FAILED")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nSummary: {passed}/{len(results)} checks passed.")
    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())