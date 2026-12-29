import type { AgentProfile, ChatResponse, HealthResponse } from "./types";

// WHY: Point to our Python FastAPI backend (we'll add web_api.py next).
const API_BASE = "http://127.0.0.1:8000";

const AGENTS: AgentProfile[] = [
  { id: "orchestrator", name: "GodotPilot Orchestrator", role: "Plans & runs MCP tools", badge: "GP" },
  { id: "scene", name: "Scene Builder", role: "Creates scenes & nodes", badge: "SB" },
  { id: "tester", name: "Gameplay Tester", role: "Headless physics & input", badge: "GT" },
  { id: "git", name: "Git Safety", role: "Checkpoints & rollback", badge: "GS" },
];

const chatMessages = document.getElementById("chat-messages")!;
const chatForm = document.getElementById("chat-form") as HTMLFormElement;
const chatInput = document.getElementById("chat-input") as HTMLInputElement;
const toolLog = document.getElementById("tool-log")!;
const healthGrid = document.getElementById("health-grid")!;
const sidebarBridgeStatus = document.getElementById("sidebar-bridge-status")!;

// --- 1. Tab Switching (Chat vs. Agent Health) ---
document.querySelectorAll<HTMLButtonElement>(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-view").forEach((v) => v.classList.remove("active"));

    btn.classList.add("active");
    const targetId = `tab-${btn.dataset.tab}`;
    document.getElementById(targetId)?.classList.add("active");

    if (btn.dataset.tab === "health") {
      loadHealth();
    }
  });
});

// --- 2. Render Agent List + Search ---
function renderAgents(filter = ""): void {
  const list = document.getElementById("agent-list")!;
  list.innerHTML = "";
  AGENTS.filter((a) => a.name.toLowerCase().includes(filter.toLowerCase())).forEach((agent, idx) => {
    const card = document.createElement("div");
    card.className = `agent-card ${idx === 0 ? "active" : ""}`;
    card.innerHTML = `
      <div class="avatar-badge">${agent.badge}</div>
      <div>
        <div style="font-size:13px;font-weight:600">${agent.name}</div>
        <div class="muted">${agent.role}</div>
      </div>
    `;
    card.addEventListener("click", () => {
      document.getElementById("active-agent-name")!.textContent = agent.name;
    });
    list.appendChild(card);
  });
}

(document.getElementById("agent-search") as HTMLInputElement).addEventListener("input", (e) => {
  renderAgents((e.target as HTMLInputElement).value);
});

// --- 3. Chat Messaging ---
function appendMessage(role: "user" | "agent", text: string, tools: string[] = []): void {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = text;

  if (tools.length > 0) {
    const pills = document.createElement("div");
    pills.className = "tool-pills";
    tools.forEach((t) => {
      const span = document.createElement("span");
      span.className = "tool-pill";
      span.textContent = `⚙ ${t}`;
      pills.appendChild(span);
    });
    div.appendChild(pills);

    // Also update right-side tool log
    toolLog.innerHTML = tools.map((t) => `<div class="tool-pill">⚙ ${t}</div>`).join("");
  }

  chatMessages.appendChild(div);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

async function sendCommand(prompt: string): Promise<void> {
  appendMessage("user", prompt);
  chatInput.value = "";

  try {
    const res = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt }),
    });
    const data: ChatResponse = await res.json();
    appendMessage("agent", data.reply, data.tools_called);
  } catch (err) {
    appendMessage("agent", `Could not reach backend (${API_BASE}). Is web_api.py running?`);
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = chatInput.value.trim();
  if (text) sendCommand(text);
});

document.querySelectorAll<HTMLButtonElement>(".action-row").forEach((btn) => {
  btn.addEventListener("click", () => {
    const prompt = btn.dataset.prompt;
    if (prompt) sendCommand(prompt);
  });
});

// --- 4. Agent Health Tab ---
async function loadHealth(): Promise<void> {
  healthGrid.innerHTML = `<div class="muted">Checking Godot Bridge, MCP, Gemini & Git...</div>`;
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    const data: HealthResponse = await res.json();

    healthGrid.innerHTML = data.checks
      .map(
        (c) => `
      <div class="health-card">
        <div class="health-top">
          <strong>${c.name}</strong>
          <span class="status-badge ${c.status === "healthy" ? "status-ok" : "status-err"}">
            ${c.status.toUpperCase()}
          </span>
        </div>
        <div class="muted">${c.detail}</div>
        ${c.latency_ms !== undefined ? `<div class="muted" style="margin-top:6px">Latency: ${c.latency_ms} ms</div>` : ""}
      </div>
    `
      )
      .join("");

    const bridgeOk = data.checks.some((c) => c.name.includes("Godot") && c.status === "healthy");
    sidebarBridgeStatus.textContent = bridgeOk ? "● Bridge Online" : "○ Bridge Offline";
  } catch {
    healthGrid.innerHTML = `<div class="health-card"><strong>Backend Offline</strong><div class="muted">Start web_api.py on port 8000.</div></div>`;
    sidebarBridgeStatus.textContent = "○ API Offline";
  }
}

document.getElementById("refresh-health-btn")?.addEventListener("click", loadHealth);

// Init
renderAgents();
appendMessage("agent", "GodotPilot Dashboard ready. Type a command below or check the Agent Health tab.");
loadHealth();

// --- 5. Project Folder Selector ---
const projectForm = document.getElementById("project-form") as HTMLFormElement;
const projectPathInput = document.getElementById("project-path-input") as HTMLInputElement;
const activeProjectName = document.getElementById("active-project-name")!;
const projectStatus = document.getElementById("project-status")!;

async function loadActiveProject(): Promise<void> {
  try {
    const res = await fetch(`${API_BASE}/api/project`);
    const data = await res.json();
    projectPathInput.value = data.project_path;
    activeProjectName.textContent = data.project_name;
    projectStatus.textContent = data.valid ? "✓ Valid project.godot" : "⚠ No project.godot";
  } catch {
    projectStatus.textContent = "Backend offline";
  }
}

projectForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const project_path = projectPathInput.value.trim();
  if (!project_path) return;

  const res = await fetch(`${API_BASE}/api/project`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_path }),
  });
  const data = await res.json();
  if (data.status === "success") {
    activeProjectName.textContent = data.project_name;
    projectStatus.textContent = "✓ Switched project & reset AI session";
    loadHealth();
  } else {
    projectStatus.textContent = `✗ ${data.error}`;
  }
});