<a id="top"></a>

<h1 align="center">GodotPilot</h1>

<p align="center">
  <strong>Write GDScript. Test it in Godot.</strong>
</p>

<p align="center">
  <a href="https://godotengine.org/"><img src="https://img.shields.io/badge/Godot-4.8-478CBF?style=flat-square&amp;logo=godotengine&amp;logoColor=white" alt="Godot 4.8"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&amp;logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="https://google.github.io/adk-docs/"><img src="https://img.shields.io/badge/Google_ADK-Gemini-6366DF?style=flat-square&amp;logo=googlegemini&amp;logoColor=white" alt="Google ADK and Gemini"></a>
  <a href="#mcp-tools"><img src="https://img.shields.io/badge/MCP-17_tools-078674?style=flat-square" alt="17 MCP tools"></a>
  <a href="frontend/"><img src="https://img.shields.io/badge/TypeScript-Vite-356CAC?style=flat-square&amp;logo=typescript&amp;logoColor=white" alt="TypeScript and Vite"></a>
</p>

<p align="center">
  <a href="#quick-start"><strong>Quick&nbsp;start</strong></a> &nbsp;·&nbsp;
  <a href="#movement-test">Movement&nbsp;test</a> &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="#mcp-tools">MCP&nbsp;tools</a> &nbsp;·&nbsp;
  <a href="#tests">Tests</a> &nbsp;·&nbsp;
  <a href="#troubleshooting">Troubleshooting</a>
</p>

**GodotPilot** connects Google ADK and Gemini to a Godot 4.x project through the Model Context Protocol (MCP). From a terminal or browser, you can inspect a project, edit GDScript, run Godot headlessly and check whether a player actually moved.

> **Try asking GodotPilot**
>
> “Find the scene that controls player movement. Read its script, run the scene, then hold `ui_right` for 0.4 seconds. Show me the start and end positions. Leave my scripts and scenes unchanged.”

> [!NOTE]
> The [Python server](src/godotpilot/mcp_server.py) registers **17 tools**. File operations, headless tests and Git run locally. The [editor bridge](addons/godot_2d_agent/plugin.gd) currently handles only `ping`, so the seven [live scene tools](#live-scene-tools) still need editor support.

## Quick start

The steps below use **Windows PowerShell**, **Python 3.11+**, **Git** and **Godot 4.8**. AI chat needs a [Gemini API key](https://aistudio.google.com/apikey). For the dashboard, use [Node.js](https://nodejs.org/) 22 LTS or newer with npm.

### 1. Install the Python package

```powershell
git clone https://github.com/gothicdream/Gadot-AI-agents.git
Set-Location Gadot-AI-agents
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]" "mcp>=2,<3" python-dotenv
```

For the CLI and dashboard, install the agent and web dependencies in the same environment.

```powershell
python -m pip install "google-adk[mcp]" google-genai "mcp>=2,<3" fastapi uvicorn
python -m pip check
```

The server imports `MCPServer` from the v2 SDK. The commands above install v2 and the extra dependencies missing from [pyproject.toml](pyproject.toml).

### 2. Point GodotPilot at your game

Copy the [environment template](.env_example) to `.env` in the repository root. Keep an existing `.env` if you already have one.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env_example .env }
```

Edit both paths and add your key if you plan to use AI chat. `GODOT_PROJECT` is the folder containing your game's `project.godot`. Keep your key out of version control.

```dotenv
GEMINI_API_KEY=your_key_here
GODOT_PROJECT=C:\Games\MyPlatformer
GODOT_BIN=C:\Tools\Godot\Godot_v4.8-stable_win64_console.exe
```

Check that GodotPilot sees the right game before making changes.

```powershell
python -c "from godotpilot.project_reader import get_project_info; print(get_project_info())"
```

**Want to try a local test first?** Jump to the [movement test](#movement-test). It runs without Gemini or an open editor.

### 3. Connect the editor

1. Copy the repository's top-level [`addons/godot_2d_agent/`](addons/godot_2d_agent/) folder into your game's `addons/` directory.
2. Open that game in Godot. Under **Project → Project Settings → Plugins**, enable **GodotPilot Bridge** and close the dialog.
3. Look for `[GodotPilot] Listening on ws://127.0.0.1:6505` in **Output**. Keep the editor open for bridge requests.

The [nested 2D agent](godot-2d-agent/) uses a different message format on the same port. Enable only one bridge at a time.

### 4. Start a session

**Dashboard** &nbsp;·&nbsp; Start the API from the repository root in the activated environment.

```powershell
python -m uvicorn godotpilot.web_api:app --host 127.0.0.1 --port 8000
```

Open a second terminal at the repository root and start Vite.

```powershell
Set-Location frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

Open [localhost:5173](http://localhost:5173). **Chat & Commands** shows the tools used for each request. **Agent Health** shows bridge latency, registered tools, API key presence and local Git and runner checks. Changing the project resets the chat session. Open the same game in Godot to keep the editor in sync.

**CLI** &nbsp;·&nbsp; For interactive approvals, run this from the repository root. Type `exit` to quit.

```powershell
.\.venv\Scripts\Activate.ps1
python -m godotpilot.agent_loop
```

> [!IMPORTANT]
> The dashboard runs tools without terminal prompts. The CLI asks for `y/n` before scene creation, node addition, property changes, script writes, script attachment and rollback. Saving a scene and creating a Git checkpoint do **not** prompt. Use a test project for your first session.

## Movement test

A scene can load without errors while its player stands still. `godot_run_gameplay_test` loads a saved scene in a temporary `SceneTree`, holds an input action, releases it and compares the root node's start and end positions.

<details open>
<summary><strong>Try a two-direction controller in a blank project</strong></summary>

Create a scene with a `Node2D` root. Save it as `res://Probe.tscn`, attach `res://Probe.gd` to the root and save both files.

```gdscript
extends Node2D

func _physics_process(delta: float) -> void:
    position.x += Input.get_axis("ui_left", "ui_right") * 180.0 * delta
```

From the activated Python environment, run the same function the MCP tool calls.

```powershell
python -c "from godotpilot.runner import run_gameplay_test; print(run_gameplay_test('res://Probe.tscn', action='ui_right', hold_sec=0.4))"
```

| Input | Expected result | What to look for |
| --- | --- | --- |
| `ui_right` | Moves right | End X is greater than start X |
| `ui_left` | Moves left | End X is less than start X |
| `ui_up` | Stays still | Pass `expect_moved=False` for this controller |

</details>

The runner treats `distance_moved > 0.1` as movement. It checks displacement in **any** direction, so compare `start` and `end` if direction matters. Test the player scene directly when the level root stays still.

## Architecture

The browser talks to FastAPI. Both FastAPI and the CLI use the same Google ADK instructions and launch the Python MCP server over standard input and output. A WebSocket carries editor requests one at a time.

```mermaid
flowchart TD
    UI["Vite dashboard · 5173"] --> API["FastAPI · 8000"]
    API --> ADK["Google ADK · Gemini"]
    CLI["Interactive CLI"] --> ADK
    ADK -->|MCP over stdio| MCP["MCP server · 17 tools"]
    MCP -->|WebSocket| EDITOR["Editor bridge · 6505"]
    MCP --> RUN["Godot headless"]
    MCP --> FILES["Project files"]
    MCP --> GIT["Git checkpoints"]
```

**Inspect → Checkpoint → Build → Run → Debug → Re-verify**

The [agent instructions](src/godotpilot/agent_loop.py) ask Gemini to inspect existing files, checkpoint Git projects and make focused edits. After each change, the agent should run the affected scene, use the reported errors to guide a fix and retry up to five times. If errors remain, it should report what it tried and ask for help.

<details>
<summary><strong>Dashboard API and model configuration</strong></summary>

| Request | Purpose |
| --- | --- |
| `POST /api/chat` | Send `{"prompt":"List the scenes in this project."}` and receive a reply with tool names. |
| `GET /api/health` | Read component status. The Gemini check only confirms that a key is set. |
| `GET /api/project` | Read the active project. |
| `POST /api/project` | Select a folder using `{"project_path":"C:/Games/MyPlatformer"}`. |

The [CLI](src/godotpilot/agent_loop.py) and [API](src/godotpilot/web_api.py) specify `gemini-2.5-flash`. Google [routes this model ID to Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/deprecations#gemini-2.5-flash-models). Review the provider's migration notes before changing the model in both entry points.

</details>

<details>
<summary><strong>Source map</strong></summary>

| Location | Responsibility |
| --- | --- |
| [`src/godotpilot/`](src/godotpilot/) | Agent, API, MCP registry and Python configuration |
| [`schemas.py`](src/godotpilot/schemas.py) · [`bridge_client.py`](src/godotpilot/bridge_client.py) | Pydantic messages and serialized WebSocket requests |
| [`project_reader.py`](src/godotpilot/project_reader.py) · [`project_writer.py`](src/godotpilot/project_writer.py) | Project scans, bounded reads, backups and diffs |
| [`runner.py`](src/godotpilot/runner.py) · [`git_safety.py`](src/godotpilot/git_safety.py) | Headless runs, gameplay assertions and checkpoints |
| [`frontend/src/`](frontend/src/) | TypeScript dashboard, styles and API types |
| [`addons/godot_2d_agent/`](addons/godot_2d_agent/) | GDScript editor plugin and command helpers |
| [`testing/`](testing/) | Unit tests and integration scripts |

</details>

## MCP tools

The [tool registry](src/godotpilot/mcp_server.py) exposes 17 typed functions. Only `godot_ping` in this first group needs an open editor.

| Tool | What it does |
| --- | --- |
| `godot_ping` | Ask the editor bridge for a pong and the engine version. |
| `godot_get_project_info` | Read the game name, project folder and main scene. |
| `godot_scan_project` | Find scenes, scripts and resources. Skips `.godot/` and `addons/`. |
| `godot_read_file` | Read a supported `res://` text file, up to 200 lines by default. |
| `godot_write_script` | Write a `.gd` file and return a unified diff. Back up an existing file as `.gd.bak`. |
| `godot_run_project` | Run a project or scene headlessly and return errors, exit code and recent logs. |
| `godot_run_gameplay_test` | Hold an input action and test whether the root `Node2D` moved. |
| `godot_git_status` | List the current branch and changed files in the game repository. |
| `godot_git_checkpoint` | Stage changes and create a commit prefixed with `[GodotPilot]` when there are changes. |
| `godot_git_rollback` | Revert a qualifying checkpoint at `HEAD` with a new commit. |

### Live scene tools

<details>
<summary><strong>7 tools registered in Python · editor handlers required</strong></summary>

The bundled [`plugin.gd`](addons/godot_2d_agent/plugin.gd) returns `OPERATION_NOT_SUPPORTED` for these requests. This table describes what the Python tools ask the editor to do.

| Tool | Requested operation |
| --- | --- |
| `godot_get_scene_tree` | Return the active scene's node hierarchy. |
| `godot_create_scene` | Create a `.tscn` with a specified root type. |
| `godot_open_scene` | Make an existing scene active. |
| `godot_add_node` | Add a named child under a selected parent. |
| `godot_set_property` | Change a property such as position, texture or collision shape. |
| `godot_attach_script` | Attach a saved GDScript file to a node. |
| `godot_save_scene` | Save the active scene. |

</details>

### Files and checkpoints

The reader and script writer resolve `res://` paths inside the selected project. Script writes replace the previous `.bak` backup for that file. Review the diff before running generated code.

A checkpoint uses `git add -A` in the **game's repository**. Check `git status --short` and your ignore rules first. Rollback requires a clean working tree and a `HEAD` subject starting with `[GodotPilot]`. It runs `git revert --no-edit HEAD`. It cannot discard uncommitted edits or restore an arbitrary snapshot.

## Tests

Run the offline tests from the repository root. They cover project paths, bridge messages and connection errors.

```powershell
python -m pytest -v testing/test_phase1.py
```

<details>
<summary><strong>Integration checks and dashboard build</strong></summary>

After installing the dashboard dependencies, check TypeScript and build the frontend.

```powershell
npm --prefix frontend run build
```

Both integration scripts require a running editor with additional scene handlers. Phase 2 reads the live tree. Phase 3 creates a test scene, writes an intentionally broken script, fixes it and runs the scene again. Use a disposable project because Phase 3 writes to `res://scenes/phase3_test.tscn` and `res://scripts/phase3_test.gd`.

```powershell
python testing/test_phase2.py
python testing/test_phase3.py
```

</details>

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `EDITOR_NOT_CONNECTED` or `TIMEOUT` | Open the game in the editor, close Project Settings and check the Output panel for port `6505`. |
| Ping succeeds but a scene call fails | Check the [live scene tools](#live-scene-tools). A successful ping confirms connectivity only. |
| `PROJECT_NOT_FOUND` or `GODOT_BIN_NOT_FOUND` | Set the game folder and the full Godot executable path in `.env`, then restart the process. |
| `No module named mcp.server.mcpserver` | Activate `.venv` and repeat the [v2 SDK install](#quick-start). |
| The player stays still | Focus the embedded game viewport and try the arrow keys. For headless tests, verify that the moving node is the scene root. |

---

<p align="center">
  <a href="https://github.com/gothicdream"><strong>@gothicdream</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/gothicdream/Gadot-AI-agents/issues">Report an issue</a> &nbsp;·&nbsp;
  <a href="https://github.com/gothicdream/Gadot-AI-agents/pulls">Pull requests</a>
  &nbsp;·&nbsp; <a href="#top">Back to top ↑</a>
</p>
