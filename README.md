# Godot 2D Agent

An MCP server plus a Godot 4 editor plugin that lets an AI agent (Claude Desktop, Claude Code, or any MCP client) build, run, and fix **2D games** in the Godot editor.

```
AI client  <-- stdio (MCP) -->  server/ (Python)  <-- WebSocket 127.0.0.1:6505 -->  addons/godot_2d_agent (editor plugin)
                                     |
                                     +-- runs `godot --headless` for validate / run / playtest
```

## Requirements

- Godot **4.3 or newer** (uses `TileMapLayer` and the `EditorInterface` singleton). Tested on 4.4.1.
- Python 3.10+

## Install

1. **Plugin.** Copy `addons/godot_2d_agent/` into your project's `addons/` folder. In Godot: *Project > Project Settings > Plugins* and enable **Godot 2D Agent**. The Output panel prints `listening on 127.0.0.1:6505`.
2. **Server.**
   ```bash
   cd server
   pip install -e .
   ```
3. **Connect your AI client.**

   Claude Code:
   ```bash
   claude mcp add godot-2d -e GODOT_PROJECT=/path/to/your/project -e GODOT_BIN=/path/to/godot -- python -m godot_2d_agent.server
   ```
   Claude Desktop (`claude_desktop_config.json`):
   ```json
   {
     "mcpServers": {
       "godot-2d": {
         "command": "python",
         "args": ["-m", "godot_2d_agent.server"],
         "env": {
           "GODOT_PROJECT": "/path/to/your/project",
           "GODOT_BIN": "/path/to/godot"
         }
       }
     }
   }
   ```
4. Keep the project open in the Godot editor while you work.

## Tools

| Group | Tools |
|---|---|
| Inspect | `ping`, `get_scene_tree`, `get_node_properties`, `list_project_files`, `read_file`, `screenshot_editor` |
| Build scenes | `create_scene`, `open_scene`, `save_scene`, `add_node`, `set_property`, `delete_node`, `attach_script` |
| 2D content | `add_collision_shape`, `setup_animated_sprite`, `create_tileset`, `tilemap_set_cells`, `tilemap_fill_rect`, `scaffold_player` |
| Project | `add_input_action`, `add_autoload`, `write_file` |
| Verify | `validate_script`, `run_game`, `playtest_screenshot`, `play`, `stop` |

Prompts: `design_game` (idea to scoped design and milestone 1) and `playtest_and_fix` (run, read errors, fix, repeat).

Editor changes (add/set/delete/attach) go through Godot's undo system, so **Ctrl+Z works** on anything the agent did.

## Try it

- "Use design_game: a one-screen platformer where you collect 5 coins before the timer ends."
- "Scaffold a platformer player, make a level with a tilemap floor and two floating platforms, then run the game and fix any errors."
- "Slice res://hero.png (16x16 frames, idle = 0-3, run = 4-9) into an animated sprite on the player."

## Safety

- The bridge listens on `127.0.0.1` only.
- File tools are limited to the project folder, block `..` traversal and `.godot/`, and only allow text extensions. `project.godot` is not writable via `write_file`.
- Anything written with `write_file` is not undoable; use version control (git) in your project.

## Tested vs. not tested

Tested against Godot 4.4.1 headless: plugin loads, all editor commands in the main flow (scene, nodes, properties, tileset, tilemap fill, animated sprite, player scaffold, save), script validation, and run/error capture.

Not tested yet: `playtest_screenshot` and `screenshot_editor` (need a display/GPU), `add_autoload`, `play`/`stop`, and Windows/macOS paths. Movie Maker frame naming may differ by version; if `playtest_screenshot` finds no frames, check the log it returns.

## Known limits

- `create_tileset(solid=true)` gives every tile a full-tile collision box, including blank ones.
- `tilemap_set_cells` is not undoable; call `save_scene` afterwards.
- One editor connection at a time; commands run one by one.

## Roadmap

1. Physics-layer and one-way platform helpers; tile terrain auto-tiling.
2. `create_ui_scene` helpers (HUD, menus) with Control layout presets.
3. Input simulation for scripted playtests (record a run, replay, assert).
4. Audio bus and SFX hookup; simple particle presets.
5. A `tune_game_feel` tool that sweeps `@export` values and reports screenshots.
