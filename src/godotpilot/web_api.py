import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from google.genai import types
from google.genai.errors import ServerError
from mcp import StdioServerParameters
from pydantic import BaseModel

from . import config
from .agent_loop import SYSTEM_INSTRUCTION
from .bridge_client import GodotBridgeClient
from .config import GODOT_BIN, set_project_root
from .git_safety import git_status
from .mcp_server import mcp as local_mcp

load_dotenv()

app = FastAPI(title="GodotPilot Web API")

# WHY: Allow the Vite dev server (port 5173) to call this FastAPI server (port 8000).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

bridge = GodotBridgeClient()

# WHY: Keep ONE ADK runner + session alive in memory so chat remembers context
# and doesn't respawn the MCP server on every message (saves ~1-2s per request).
_runner: InMemoryRunner | None = None
_session_id: str | None = None


async def _get_runner() -> tuple[InMemoryRunner, str]:
    global _runner, _session_id
    if _runner is None:
        mcp_tools = McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command=sys.executable,
                    args=["-m", "godotpilot.mcp_server"],
                    env=os.environ.copy(),
                )
            )
        )
        # WHY: Web mode omits terminal `input()` approval so HTTP requests never hang.
        agent = LlmAgent(
            name="godot_pilot",
            model="gemini-2.5-flash",
            instruction=SYSTEM_INSTRUCTION,
            tools=[mcp_tools],
        )
        _runner = InMemoryRunner(agent=agent, app_name="godotpilot")
        session = await _runner.session_service.create_session(
            app_name="godotpilot", user_id="web_user"
        )
        _session_id = session.id
    return _runner, _session_id  # type: ignore[return-value]


class ChatRequest(BaseModel):
    prompt: str


# WHY: Top-level model (was accidentally indented inside chat() before).
class ProjectSelectRequest(BaseModel):
    project_path: str


@app.get("/api/health")
async def health_check() -> dict:
    """Live diagnostics for the dashboard's Agent Health tab."""
    checks = []

    # 1. Godot Editor WebSocket Bridge
    t0 = time.perf_counter()
    ping = await bridge.send("ping")
    ms = round((time.perf_counter() - t0) * 1000, 1)
    checks.append({
        "name": "Godot Editor Bridge",
        "status": "healthy" if ping.status == "success" else "error",
        "detail": f"Godot {ping.data.get('godot_version')}" if ping.status == "success" else (ping.error or "Disconnected"),
        "latency_ms": ms,
    })

    # 2. MCP Server Tool Registry
    tool_count = len(local_mcp._tool_manager.list_tools())
    checks.append({
        "name": "MCP Server",
        "status": "healthy" if tool_count > 0 else "error",
        "detail": f"{tool_count} tools registered",
    })

    # 3. Gemini API Configuration
    has_key = bool(os.getenv("GEMINI_API_KEY"))
    checks.append({
        "name": "Gemini ADK Agent",
        "status": "healthy" if has_key else "error",
        "detail": "Model: gemini-2.5-flash (API key loaded)" if has_key else "Missing GEMINI_API_KEY",
    })

    # 4. Headless Runner & Git Safety
    git_res = git_status()
    bin_ok = Path(GODOT_BIN).exists()
    checks.append({
        "name": "Headless Runner & Git",
        "status": "healthy" if (bin_ok and git_res.get("status") == "success") else "error",
        # WHY: Read config.GODOT_PROJECT_ROOT dynamically so project switches reflect here too.
        "detail": f"Project: {config.GODOT_PROJECT_ROOT.name} | Git: {git_res.get('data', {}).get('branch', 'N/A')}",
    })

    overall = "healthy" if all(c["status"] == "healthy" for c in checks) else "degraded"
    return {"overall": overall, "checks": checks}


@app.post("/api/chat")
async def chat(req: ChatRequest) -> dict:
    """Forwards a dashboard prompt to Google ADK -> MCP -> Godot."""
    runner, session_id = await _get_runner()
    content = types.Content(role="user", parts=[types.Part(text=req.prompt)])

    tools_called: list[str] = []
    reply_parts: list[str] = []

    try:
        async for event in runner.run_async(
            user_id="web_user", session_id=session_id, new_message=content
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.function_call:
                        tools_called.append(part.function_call.name)
                    elif part.text and event.is_final_response():
                        reply_parts.append(part.text)
    except ServerError as exc:
        return {"reply": f"Gemini API temporarily busy (503): {exc}", "tools_called": tools_called}

    return {
        "reply": "\n".join(reply_parts) or "Done (no text response).",
        "tools_called": tools_called,
    }


@app.get("/api/project")
def get_active_project() -> dict:
    """Returns the currently selected Godot project path and folder name."""
    return {
        "project_path": str(config.GODOT_PROJECT_ROOT),
        "project_name": config.GODOT_PROJECT_ROOT.name,
        "valid": (config.GODOT_PROJECT_ROOT / "project.godot").exists(),
    }


@app.post("/api/project")
def select_project(req: ProjectSelectRequest) -> dict:
    """Switches the active Godot project and resets the ADK/MCP session."""
    global _runner, _session_id
    try:
        new_root = set_project_root(req.project_path)
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}

    # WHY: Resetting _runner forces the next chat message to spawn mcp_server
    # with the new GODOT_PROJECT environment variable.
    _runner = None
    _session_id = None

    return {
        "status": "success",
        "project_path": str(new_root),
        "project_name": new_root.name,
    }