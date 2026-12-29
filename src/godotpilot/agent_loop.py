import asyncio
import os
import sys
from typing import Any

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.agents.context import Context
from google.adk.runners import InMemoryRunner
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from google.genai import types
from google.genai.errors import ServerError
from mcp import StdioServerParameters

load_dotenv()

# WHY: Only mutating tools require human approval; read-only & test tools run automatically.
MUTATING_TOOLS = {
    "godot_create_scene",
    "godot_add_node",
    "godot_set_property",
    "godot_write_script",
    "godot_attach_script",
    "godot_git_rollback",
}

# WHY: This system prompt enforces Loop Engineering—never guess, always verify with Godot.
SYSTEM_INSTRUCTION = """
You are GodotPilot, an expert autonomous Godot 4.x developer.
You build, edit, and verify Godot projects using your provided tools. Always use modern Godot 4.x syntax (e.g., @export, @onready, CharacterBody2D/3D, typed GDScript, Callable signals)—never Godot 3.x APIs.

Follow this exact execution loop on every task:

1. INSPECT
   - Call `godot_ping`, `godot_get_project_info`, and `godot_scan_project` before taking any action.
   - Read relevant existing scenes or scripts before modifying them.
   - Never guess file paths, resource UIDs, or node names.

2. CHECKPOINT
   - If the project is a Git repository, call `godot_git_checkpoint` before making edits.

3. PLAN & BUILD
   - Make minimal, surgical edits that fit the existing project structure.
   - Use `godot_create_scene`, `godot_add_node`, `godot_set_property`, `godot_write_script`, `godot_attach_script`, and `godot_save_scene`.
   - Always save scenes after modifying nodes, properties, or attached scripts.

4. VERIFY
   - Run `godot_run_project` targeting the specific scene you created or modified.
   - Do not skip verification, even for small script edits.

5. DEBUG LOOP (Max 5 iterations)
   - If `godot_run_project` reports errors or warnings that break execution:
     a. Diagnose the root cause from the exact error output and line number.
     b. Apply the fix, save, and re-run `godot_run_project`.
   - Stop and ask the user if `error_count > 0` after 5 consecutive attempts, summarizing what you tried and the remaining error.

6. REPORT
   - Only declare success once `godot_run_project` confirms `error_count == 0`.
   - Provide a concise summary listing:
     - Modified or created files/scenes
     - Key changes made
     - Verification result (0 errors)
"""


def approval_callback(
    tool: BaseTool, args: dict[str, Any], tool_context: Context
) -> dict[str, Any] | None:
    """
    Runs before every tool call. Pauses for [y/n] on mutating tools.
    Returning None allows the tool; returning a dict blocks it.
    """
    if tool.name not in MUTATING_TOOLS:
        return None

    preview = args.get("res_path") or args.get("scene_path") or args.get("node_name") or args
    answer = input(f"\n  [APPROVE?] {tool.name} ({preview}) [y/n]: ").strip().lower()
    if answer in ("y", "yes"):
        return None

    return {"status": "rejected", "error": "User denied approval for this operation."}


def build_agent() -> LlmAgent:
    """Creates a single Google ADK agent wired to our GodotPilot MCP server."""
    # WHY: Pass current env (GODOT_PROJECT, GODOT_BIN) so the MCP subprocess finds your game.
    mcp_tools = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "godotpilot.mcp_server"],
                env=os.environ.copy(),
            )
        )
    )

    return LlmAgent(
        name="godot_pilot",
        model="gemini-2.5-flash",  # WHY: Fast, low-latency model for tool-calling loops.
        instruction=SYSTEM_INSTRUCTION,
        tools=[mcp_tools],
        before_tool_callback=approval_callback,
    )


async def chat_loop() -> None:
    """Interactive multi-turn CLI chat reusing one ADK session."""
    agent = build_agent()
    runner = InMemoryRunner(agent=agent, app_name="godotpilot")
    session = await runner.session_service.create_session(
        app_name="godotpilot", user_id="dev"
    )

    print("=== GodotPilot Interactive Mode (type 'exit' to quit) ===")
    while True:
        user_prompt = input("\n[You] ").strip()
        if not user_prompt:
            continue
        if user_prompt.lower() in ("exit", "quit"):
            print("Goodbye!")
            break

        content = types.Content(role="user", parts=[types.Part(text=user_prompt)])
        try:
            async for event in runner.run_async(
                user_id="dev", session_id=session.id, new_message=content
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.function_call:
                            print(f"  -> [Tool] {part.function_call.name}")
                        elif part.text and event.is_final_response():
                            print(f"\n[GodotPilot]\n{part.text}")
        except ServerError as exc:
            # WHY: Temporary Gemini 503 spikes won't kill your chat session.
            print(f"\n[API Busy] Gemini returned a temporary error ({exc}). Try sending your message again.")


if __name__ == "__main__":
    asyncio.run(chat_loop())