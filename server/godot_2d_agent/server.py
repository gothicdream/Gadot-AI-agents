"""Godot 2D Agent: MCP server.

Editor tools go through the plugin's WebSocket bridge (live editor, undo/redo).
Run/validate/playtest tools launch Godot as a subprocess so the agent gets real logs.
"""
import asyncio
import base64
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP, Image

from . import templates
from .bridge import EditorBridge

PROJECT = Path(os.environ.get("GODOT_PROJECT", ".")).resolve()
GODOT_BIN = os.environ.get("GODOT_BIN", "godot")
TEXT_EXT = {".gd", ".tscn", ".tres", ".cfg", ".json", ".md", ".txt", ".gdshader", ".csv"}

mcp = FastMCP(
    "godot-2d-agent",
    instructions=(
        "Tools for building 2D games in the Godot 4.3+ editor. Workflow: inspect "
        "(get_scene_tree), build (create_scene, add_node, set_property, scaffold_player), "
        "then verify (validate_script, run_game, playtest_screenshot) and fix. Node paths "
        "are relative to the open scene's root ('.' is the root). Prefer editor tools over "
        "write_file for scenes that are open in the editor."
    ),
)
bridge = EditorBridge(os.environ.get("GODOT_BRIDGE_URL", "ws://127.0.0.1:6505"))


async def ed(command: str, **params):
    return await bridge.call(command, **params)


# ------------------------------------------------------------------ helpers

def _fs(path: str) -> Path:
    """Map res:// or relative path to a filesystem path, refusing anything outside the project."""
    rel = path[6:] if path.startswith("res://") else path
    full = (PROJECT / rel).resolve()
    if full != PROJECT and PROJECT not in full.parents:
        raise ValueError(f"Path escapes the project: {path}")
    if ".godot" in full.relative_to(PROJECT).parts:
        raise ValueError("The .godot cache folder is off limits.")
    return full


def _write_text(path: str, content: str) -> str:
    full = _fs(path)
    if full.suffix not in TEXT_EXT:
        raise ValueError(f"Only these file types can be written: {sorted(TEXT_EXT)}")
    if full.name == "project.godot":
        raise ValueError("Edit project settings with dedicated tools, not write_file.")
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(content, encoding="utf-8")
    return "res://" + full.relative_to(PROJECT).as_posix()


async def _rescan() -> None:
    try:
        await ed("rescan")
    except Exception:
        pass  # editor may not be open; files are still on disk


async def _run_godot(args: list[str], timeout: float):
    try:
        proc = await asyncio.create_subprocess_exec(
            GODOT_BIN, "--path", str(PROJECT), *args,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
    except FileNotFoundError:
        raise RuntimeError(
            f"Godot binary '{GODOT_BIN}' not found. Set the GODOT_BIN environment variable."
        )
    timed_out = False
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        out, _ = await proc.communicate()
        timed_out = True
    return proc.returncode, out.decode("utf-8", errors="replace"), timed_out


def _digest(log: str) -> dict:
    lines = log.splitlines()
    problems = [l for l in lines if re.search(r"ERROR|WARNING|Parse Error", l)]
    return {"problems": problems[:50], "log_tail": "\n".join(lines[-80:])}


# ------------------------------------------------------------ scene / nodes

@mcp.tool()
async def ping() -> Any:
    """Check the connection to the Godot editor plugin; returns Godot version and open scene."""
    return await ed("ping")


@mcp.tool()
async def get_scene_tree() -> Any:
    """Return the open scene as a tree of {name, type, path, script, children}."""
    return await ed("get_scene_tree")


@mcp.tool()
async def create_scene(path: str, root_type: str = "Node2D", root_name: str = "Root") -> Any:
    """Create a new .tscn (e.g. res://scenes/level1.tscn) with the given root node type and open it."""
    result = await ed("create_scene", path=path, root_type=root_type, root_name=root_name)
    await asyncio.sleep(0.5)  # let the editor finish switching scenes
    return result


@mcp.tool()
async def open_scene(path: str) -> Any:
    """Open an existing scene in the editor."""
    result = await ed("open_scene", path=path)
    await asyncio.sleep(0.5)
    return result


@mcp.tool()
async def save_scene() -> Any:
    """Save the currently open scene."""
    return await ed("save_scene")


@mcp.tool()
async def add_node(
    parent: str, type: str, name: str, properties: dict[str, Any] | None = None
) -> Any:
    """Add a node under `parent` ('.' = scene root). `properties` sets initial values. Accepts
    [x, y] for Vector2, '#rrggbb' or color names for Color, 'res://...' for resources."""
    return await ed("add_node", parent=parent, type=type, name=name, properties=properties or {})


@mcp.tool()
async def set_property(node: str, property: str, value: Any) -> Any:
    """Set a property on a node (undoable). Example: node='Player', property='position', value=[100, 50]."""
    return await ed("set_property", node=node, property=property, value=value)


@mcp.tool()
async def get_node_properties(node: str = ".", filter: str = "") -> Any:
    """List editable properties of a node, optionally filtered by substring."""
    return await ed("get_node_properties", node=node, filter=filter)


@mcp.tool()
async def delete_node(node: str) -> Any:
    """Delete a node (undoable). The scene root cannot be deleted."""
    return await ed("delete_node", node=node)


@mcp.tool()
async def attach_script(node: str, script: str) -> Any:
    """Attach an existing res:// script to a node."""
    return await ed("attach_script", node=node, script=script)


# ------------------------------------------------------------------- 2D art

@mcp.tool()
async def add_collision_shape(
    parent: str, shape: str = "rectangle", size: list[float] | None = None,
    offset: list[float] | None = None, name: str = "CollisionShape2D",
) -> Any:
    """Add a CollisionShape2D to a physics body/area. shape: rectangle|circle|capsule.
    size is [w, h] (circle uses w as diameter)."""
    return await ed(
        "add_collision_shape", parent=parent, shape=shape,
        size=size or [16, 16], offset=offset or [0, 0], name=name,
    )


@mcp.tool()
async def setup_animated_sprite(
    parent: str, texture: str, frame_width: int, frame_height: int,
    animations: dict[str, Any], name: str = "AnimatedSprite2D",
) -> Any:
    """Slice a spritesheet into an AnimatedSprite2D. animations example:
    {"idle": {"frames": [0,1,2,3], "fps": 6, "loop": true}, "run": {"frames": [4,5,6,7], "fps": 12}}.
    Frame indices count left-to-right, top-to-bottom."""
    return await ed(
        "setup_animated_sprite", parent=parent, texture=texture, frame_width=frame_width,
        frame_height=frame_height, animations=animations, name=name,
    )


@mcp.tool()
async def create_tileset(path: str, texture: str, tile_size: int = 16, solid: bool = False) -> Any:
    """Build a TileSet .tres from a tile-atlas image. solid=true gives every tile a full-tile
    collision box (blank tiles included; refine in the TileSet editor)."""
    return await ed("create_tileset", path=path, texture=texture, tile_size=tile_size, solid=solid)


@mcp.tool()
async def tilemap_set_cells(layer: str, cells: list[list[int]]) -> Any:
    """Paint tiles on a TileMapLayer. cells = [[x, y, source_id, atlas_x, atlas_y], ...];
    source_id -1 erases. The layer needs a tile_set first (set_property)."""
    return await ed("tilemap_set_cells", layer=layer, cells=cells)


@mcp.tool()
async def tilemap_fill_rect(
    layer: str, x: int, y: int, width: int, height: int,
    source_id: int = 0, atlas_x: int = 0, atlas_y: int = 0,
) -> Any:
    """Fill a rectangle of cells with one tile (handy for floors and walls). source_id -1 erases."""
    cells = [[x + i, y + j, source_id, atlas_x, atlas_y] for j in range(height) for i in range(width)]
    return await ed("tilemap_set_cells", layer=layer, cells=cells)


@mcp.tool()
async def scaffold_player(
    kind: str = "platformer",
    scene_path: str = "res://scenes/player.tscn",
    script_path: str = "res://scripts/player.gd",
    sprite_texture: str | None = None,
    collision_size: list[float] | None = None,
) -> Any:
    """One-shot player: writes a tuned controller script, creates the input actions, and builds a
    Player scene (Sprite2D, CollisionShape2D, Camera2D). kind: platformer|topdown.
    Without sprite_texture, a placeholder (res://icon.svg) is used."""
    if kind not in templates.SCRIPTS:
        raise ValueError("kind must be 'platformer' or 'topdown'")
    _write_text(script_path, templates.SCRIPTS[kind])
    for action, keys in templates.ACTIONS[kind].items():
        await ed("add_input_action", action=action, keys=keys)
    await ed("create_scene", path=scene_path, root_type="CharacterBody2D", root_name="Player")
    await asyncio.sleep(0.6)
    await _rescan()
    await asyncio.sleep(0.3)
    if kind == "topdown":
        await ed("set_property", node=".", property="motion_mode", value=1)  # floating
    sprite_props: dict[str, Any] = {}
    if sprite_texture:
        sprite_props["texture"] = sprite_texture
    elif (PROJECT / "icon.svg").exists():
        sprite_props = {"texture": "res://icon.svg", "scale": [0.18, 0.18]}
    await ed("add_node", parent=".", type="Sprite2D", name="Sprite", properties=sprite_props)
    await ed(
        "add_collision_shape", parent=".", shape="rectangle",
        size=collision_size or ([14, 24] if sprite_texture else [22, 22]), offset=[0, 0],
        name="CollisionShape2D",
    )
    await ed(
        "add_node", parent=".", type="Camera2D", name="Camera2D",
        properties={"position_smoothing_enabled": True},
    )
    await ed("attach_script", node=".", script=script_path)
    await ed("save_scene")
    return {"scene": scene_path, "script": script_path, "kind": kind,
            "next": "Add a floor (StaticBody2D + CollisionShape2D or a TileMapLayer), then run_game."}


# ------------------------------------------------------------------ project

@mcp.tool()
async def add_input_action(action: str, keys: list[str]) -> Any:
    """Add or replace an input action using key names like 'A', 'Left', 'Space', 'Shift'."""
    return await ed("add_input_action", action=action, keys=keys)


@mcp.tool()
async def add_autoload(name: str, path: str) -> Any:
    """Register a singleton script/scene (e.g. name='GameState', path='res://scripts/game_state.gd')."""
    return await ed("add_autoload", name=name, path=path)


@mcp.tool()
def list_project_files(subdir: str = "", pattern: str = "*") -> list[str]:
    """List project files (max 500) as res:// paths. pattern is a glob such as '*.tscn'."""
    base = _fs(subdir) if subdir else PROJECT
    out: list[str] = []
    for f in sorted(base.rglob(pattern)):
        if f.is_file() and ".godot" not in f.relative_to(PROJECT).parts:
            out.append("res://" + f.relative_to(PROJECT).as_posix())
            if len(out) >= 500:
                break
    return out


@mcp.tool()
def read_file(path: str) -> str:
    """Read a text file (script, scene, resource) from the project. Limited to 200 KB."""
    full = _fs(path)
    if full.suffix not in TEXT_EXT:
        raise ValueError(f"Only text files can be read: {sorted(TEXT_EXT)}")
    if full.stat().st_size > 200_000:
        raise ValueError("File is larger than 200 KB.")
    return full.read_text(encoding="utf-8")


@mcp.tool()
async def write_file(path: str, content: str) -> str:
    """Create or overwrite a text file (e.g. a .gd script). Then call validate_script for scripts.
    Do not use on a .tscn that is open in the editor; use the node tools instead."""
    written = _write_text(path, content)
    await _rescan()
    return f"Wrote {written}"


# ------------------------------------------------------ run / verify / observe

@mcp.tool()
async def validate_script(path: str) -> dict:
    """Parse-check a GDScript file with Godot (headless). Returns ok flag and compiler messages."""
    code, log, timed_out = await _run_godot(["--headless", "--check-only", "--script", path], 30)
    return {"ok": code == 0 and not timed_out, "output": log.strip()[-3000:]}


@mcp.tool()
async def run_game(scene: str = "", seconds: float = 5.0) -> dict:
    """Run the game headless for a few seconds and return errors/warnings plus the log tail.
    scene: res:// path, or empty for the main scene. Use this after every change."""
    frames = int(seconds * 60)
    args = ["--headless", "--quit-after", str(frames)] + ([scene] if scene else [])
    code, log, timed_out = await _run_godot(args, seconds * 3 + 20)
    return {"exit_code": code, "timed_out": timed_out, **_digest(log)}


@mcp.tool()
async def playtest_screenshot(scene: str = "", seconds: float = 3.0) -> list:
    """Run the game with rendering and return the last frame as an image (Movie Maker mode).
    Needs a display/GPU, so it will not work on a headless server."""
    tmp = Path(tempfile.mkdtemp(prefix="g2a_"))
    fps = 30
    args = ["--write-movie", str(tmp / "frame.png"), "--fixed-fps", str(fps),
            "--quit-after", str(int(seconds * fps))] + ([scene] if scene else [])
    try:
        _, log, _ = await _run_godot(args, seconds * 4 + 30)
        frames = sorted(tmp.glob("frame*.png"))
        if not frames:
            raise RuntimeError("No frames were captured. Log tail:\n" + _digest(log)["log_tail"])
        data = frames[-1].read_bytes()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [Image(data=data, format="png"), "Last frame after %.1fs of play." % seconds]


@mcp.tool()
async def screenshot_editor() -> Image:
    """Screenshot the editor's 2D viewport (what the open scene looks like)."""
    r = await ed("screenshot_editor")
    return Image(data=base64.b64decode(r["png_base64"]), format="png")


@mcp.tool()
async def play(which: str = "main") -> Any:
    """Start the game inside the editor. which: 'main', 'current', or a res:// scene path."""
    return await ed("play", which=which)


@mcp.tool()
async def stop() -> Any:
    """Stop the game running from the editor."""
    return await ed("stop")


# ------------------------------------------------------------------ prompts

@mcp.prompt()
def design_game(idea: str) -> str:
    """Turn a game idea into a scoped 2D design and a build plan."""
    return f"""You are a senior 2D game designer and Godot 4 developer. The game idea: {idea}

1. Write a one-page design: core loop (what the player does every 10 seconds), win/lose
   conditions, 3 mechanics max, and the smallest playable slice (the "vertical slice").
2. Propose a folder layout and the scenes needed. Keep scope tiny; cut anything not in the loop.
3. Build milestone 1 only, using the tools: scaffold_player, a floor or tilemap, one hazard or
   goal. After each step call run_game and fix every error before continuing.
4. Finish with playtest_screenshot and list what feels weak (movement, readability, difficulty).
   Tune the @export values rather than rewriting code."""


@mcp.prompt()
def playtest_and_fix(scene: str = "") -> str:
    """Run the game, find problems, fix them, and verify."""
    target = scene or "the main scene"
    return f"""Playtest {target}. Call run_game and read every error and warning. For each problem:
read the relevant file, fix the root cause, validate_script, then run_game again. When it runs
clean, call playtest_screenshot and report visual or gameplay issues (collisions, camera, scale,
unreachable areas). Do not stop at the first fix; repeat until a clean run."""


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
