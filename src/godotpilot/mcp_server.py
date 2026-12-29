import sys
# WHY: In mcp 2.x, FastMCP was renamed to MCPServer.
from mcp.server.mcpserver import MCPServer
from .bridge_client import GodotBridgeClient
from .project_reader import get_project_info, scan_project, read_project_file
from .project_writer import write_script
from .runner import run_godot_headless
from typing import Any
from .git_safety import git_status, git_checkpoint, git_rollback_last


# WHY: MCPServer auto-generates JSON schemas for the AI from Python type hints & docstrings.
mcp = MCPServer("GodotPilot")

# WHY: One shared client instance keeps the WebSocket connection alive across tool calls.
bridge = GodotBridgeClient()


@mcp.tool()
async def godot_ping() -> dict:
    """
    Check if the Godot EditorPlugin is running and return the Godot version.
    Always call this first to verify the editor connection.
    """
    resp = await bridge.send("ping")
    return resp.model_dump()


@mcp.tool()
def godot_get_project_info() -> dict:
    """Return the Godot project root, project name, and main scene."""
    return get_project_info()


@mcp.tool()
def godot_scan_project(max_files: int = 100) -> dict:
    """Return a compact list of scenes (.tscn), scripts (.gd), and resources in the project."""
    return scan_project(max_files=max_files)


@mcp.tool()
def godot_read_file(res_path: str, max_lines: int = 200) -> dict:
    """Read a text file inside the project (must start with 'res://')."""
    return read_project_file(res_path=res_path, max_lines=max_lines)


@mcp.tool()
async def godot_get_scene_tree() -> dict:
    """Inspect the node hierarchy of the currently open scene in the Godot Editor."""
    resp = await bridge.send("get_scene_tree")
    return resp.model_dump()


def main() -> None:
    # WHY: MCP communicates over stdin/stdout. Any debug logs MUST go to stderr,
    # otherwise they corrupt the JSON-RPC stream!
    print("Starting GodotPilot MCP Server...", file=sys.stderr, flush=True)
    mcp.run()

@mcp.tool()
async def godot_create_scene(scene_path: str, root_type: str = "Node2D") -> dict:
    """Create a new .tscn scene with the given root node type and open it in the editor."""
    resp = await bridge.send("create_scene", {"scene_path": scene_path, "root_type": root_type})
    return resp.model_dump()


@mcp.tool()
async def godot_add_node(node_type: str, node_name: str, parent_path: str = ".") -> dict:
    """Add a child node (e.g., Sprite2D, CollisionShape2D) to the currently open scene."""
    resp = await bridge.send("add_node", {
        "node_type": node_type,
        "node_name": node_name,
        "parent_path": parent_path,
    })
    return resp.model_dump()


@mcp.tool()
def godot_write_script(res_path: str, content: str) -> dict:
    """Create or update a .gd script file, returning a unified diff and backup name."""
    return write_script(res_path=res_path, content=content)


@mcp.tool()
async def godot_attach_script(script_path: str, node_path: str = ".") -> dict:
    """Attach an existing .gd script to a node in the active scene ('.' for root)."""
    resp = await bridge.send("attach_script", {"script_path": script_path, "node_path": node_path})
    return resp.model_dump()


@mcp.tool()
async def godot_save_scene() -> dict:
    """Save the currently open scene in the Godot Editor."""
    resp = await bridge.send("save_scene")
    return resp.model_dump()


@mcp.tool()
def godot_run_project(scene_res_path: str | None = None) -> dict:
    """Run Godot headless for 3 seconds and return any parser or runtime errors."""
    return run_godot_headless(scene_res_path=scene_res_path)

@mcp.tool()
async def godot_set_property(node_path: str, property_name: str, value: Any) -> dict:
    """
    Set an allowlisted property on a node in the active scene.
    Examples:
      - node_path='Sprite2D', property_name='position', value=[100, 200]
      - node_path='Sprite2D', property_name='texture', value='res://icon.svg'
      - node_path='CollisionShape2D', property_name='shape', value={'type': 'RectangleShape2D', 'size': [64, 64]}
    """
    resp = await bridge.send("set_property", {
        "node_path": node_path,
        "property_name": property_name,
        "value": value,
    })
    return resp.model_dump()


@mcp.tool()
def godot_git_status() -> dict:
    """Check the Godot project's Git branch and modified/untracked files."""
    return git_status()


@mcp.tool()
def godot_git_checkpoint(message: str) -> dict:
    """Create a safe Git commit checkpoint before or after making changes."""
    return git_checkpoint(message=message)


@mcp.tool()
async def godot_open_scene(scene_path: str) -> dict:
    """Open an existing .tscn scene in the Godot Editor so it becomes the active scene."""
    resp = await bridge.send("open_scene", {"scene_path": scene_path})
    return resp.model_dump()


@mcp.tool()
def godot_git_rollback() -> dict:
    """Safely revert the latest [GodotPilot] Git checkpoint (refuses to touch user commits)."""
    return git_rollback_last()

from .runner import run_godot_headless, run_gameplay_test


@mcp.tool()
def godot_run_gameplay_test(
    scene_res_path: str,
    action: str = "ui_right",
    hold_sec: float = 0.4,
    expect_moved: bool = True,
) -> dict:
    """
    Simulate holding a Godot Input action (e.g., 'ui_right', 'ui_left', 'ui_up', 'ui_down')
    in headless mode and verify whether the scene's root Node2D moved as expected.
    """
    return run_gameplay_test(
        scene_res_path=scene_res_path,
        action=action,
        hold_sec=hold_sec,
        expect_moved=expect_moved,
    )

if __name__ == "__main__":
    main()