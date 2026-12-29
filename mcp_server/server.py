import sys
from mcp.server import MCPServer

mcp = MCPServer("Godot-MCP")


@mcp.tool()
def get_server_status() -> dict:
    """Return the MCP server status."""

    return {
        "status": "running",
        "server": "Godot-MCP",
        "godot_connected": False
    }


@mcp.tool()
def calculate_position(
    x: int,
    y: int,
    move_x: int,
    move_y: int
) -> dict:
    """Calculate the new position."""

    return {
        "x": x + move_x,
        "y": y + move_y
    }


if __name__ == "__main__":

    print(
        "Starting Godot MCP Server...",
        file=sys.stderr,
        flush=True
    )

    mcp.run()