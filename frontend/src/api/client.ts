export interface UseCaseMeta {
  id: string;
  title: string;
  description: string;
  examples: string[];
  confidence_threshold: number;
}

export interface AgentStepEvent {
  event_id?: string;
  stage?: string;
  title?: string;
  summary?: string;
  highlights?: string[];
  /* Legacy fallback fields for older saved sessions (never rendered as raw tech metadata) */
  agent?: string;
  label?: string;
}

export interface GapAnswerItem {
  field: string;
  question?: string;
  answer: string;
}

export interface GapItem {
  field: string;
  question: string;
  severity: string;
  why_it_matters: string;
}

export interface RiskFlag {
  title: string;
  severity: string;
  reason: string;
  transcript_evidence?: string;
}

export interface SessionRecord {
  id: string;
  thread_id: string;
  use_case_id: string;
  confidence: number;
  transcript: string;
  structured_output: Record<string, unknown>;
  missing_gaps: GapItem[];
  completeness_score: number;
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface InterruptPayload {
  type: string;
  use_case_id: string;
  completeness_score: number;
  missing_pillars?: string[];
  questions: string[];
  gaps: GapItem[];
}

export interface HealthResponse {
  status: string;
  app: string;
  database: { connected: boolean; pgvector: boolean; error?: string };
  providers: Record<string, { total: number; active: number } | number>;
  default_tts_provider: string;
  observability_provider: string;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export async function checkHealth(): Promise<HealthResponse> {
  return jsonFetch<HealthResponse>("/api/health");
}

export async function listUseCases(): Promise<UseCaseMeta[]> {
  const data = await jsonFetch<{ use_cases: UseCaseMeta[] }>("/api/use-cases");
  return data.use_cases;
}

export async function listSessions(): Promise<SessionRecord[]> {
  const data = await jsonFetch<{ sessions: SessionRecord[] }>("/api/sessions");
  return data.sessions;
}

export async function createSession(
  transcript: string,
  overrideUseCase?: string
): Promise<SessionRecord> {
  const data = await jsonFetch<{ session: SessionRecord }>("/api/sessions", {
    method: "POST",
    body: JSON.stringify({
      transcript,
      override_use_case: overrideUseCase || null,
    }),
  });
  return data.session;
}

export async function updateSession(
  sessionId: string,
  patch: { transcript?: string; structured_output?: Record<string, unknown> }
): Promise<SessionRecord> {
  const data = await jsonFetch<{ session: SessionRecord }>(`/api/sessions/${sessionId}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
  return data.session;
}

export async function deleteSession(sessionId: string): Promise<void> {
  await jsonFetch<{ deleted: boolean }>(`/api/sessions/${sessionId}`, {
    method: "DELETE",
  });
}

export async function transcribeAudio(
  file: Blob | File,
  filename = "recording.webm"
): Promise<{ text: string; language: string; provider: string; model: string }> {
  const form = new FormData();
  form.append("file", file, filename);
  const res = await fetch(apiUrl("/api/transcribe"), {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `Transcription failed (${res.status})`);
  }
  return res.json();
}

export async function synthesizeSpeech(text: string, voice = "en-IN"): Promise<Blob> {
  const res = await fetch(apiUrl("/api/tts"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice }),
  });
  if (!res.ok) {
    throw new Error(`TTS failed (${res.status})`);
  }
  return res.blob();
}

export interface StreamHandlers {
  onRoute?: (data: { use_case_id: string }) => void;
  onAgentStep?: (evt: AgentStepEvent) => void;
  onInterrupt?: (data: { session: SessionRecord; interrupt: InterruptPayload }) => void;
  onComplete?: (data: { session: SessionRecord }) => void;
  onError?: (detail: string) => void;
}

export interface StreamOptions {
  bypassCache?: boolean;
}

export async function streamAgentEndpoint(
  path: string,
  body: Record<string, unknown> | undefined,
  handlers: StreamHandlers,
  options?: StreamOptions
): Promise<void> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (options?.bypassCache) {
    headers["X-Bypass-Cache"] = "true";
  }
  const res = await fetch(apiUrl(path), {
    method: "POST",
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (!res.ok || !res.body) {
    const errText = await res.text();
    throw new Error(errText || `Stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatchBlock = (block: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const rawLine of block.split(/\r?\n/)) {
      if (rawLine.startsWith("event:")) {
        eventName = rawLine.slice(6).trim();
      } else if (rawLine.startsWith("data:")) {
        dataLines.push(rawLine.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const parsed = JSON.parse(dataLines.join("\n"));
    if (eventName === "route") handlers.onRoute?.(parsed);
    else if (eventName === "agent_step") handlers.onAgentStep?.(parsed);
    else if (eventName === "interrupt") handlers.onInterrupt?.(parsed);
    else if (eventName === "complete") handlers.onComplete?.(parsed);
    else if (eventName === "error") handlers.onError?.(parsed.detail || "Agent stream error");
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      if (part.trim()) dispatchBlock(part);
    }
  }
  if (buffer.trim()) dispatchBlock(buffer);
}
