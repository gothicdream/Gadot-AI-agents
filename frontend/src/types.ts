export interface AgentProfile {
  id: string;
  name: string;
  role: string;
  badge: string;
}

export interface ChatResponse {
  reply: string;
  tools_called: string[];
}

export interface HealthItem {
  name: string;
  status: "healthy" | "error";
  detail: string;
  latency_ms?: number;
}

export interface HealthResponse {
  overall: "healthy" | "degraded";
  checks: HealthItem[];
}