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

export interface Language {
  code: string;
  name: string;
  native: string;
  direct: boolean;
}

export interface LanguagePreferences {
  compact?: boolean;
  requested_language: string;
  output_language: string;
  detected_language?: string;
  language_confidence?: number | null;
}

export function listLanguages() {
  return jsonFetch<Language[]>("/api/languages");
}

export function translateText(text: string, source: string, target: string) {
  return jsonFetch<{ text: string }>("/api/translate", {
    method: "POST", body: JSON.stringify({ text, source, target }),
  });
}

export interface SessionRecord {
  language_context?: LanguagePreferences & {
    match_output?: boolean;
    conversation_language?: string;
    source?: string;
  };
  review_states?: Partial<Record<ReviewFormat, ReviewState>>;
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

function workspaceKey() {
  const saved = localStorage.getItem("whatelse_workspace");
  if (saved) return saved;
  const key = Array.from(crypto.getRandomValues(new Uint8Array(32)), (n) =>
    n.toString(16).padStart(2, "0")
  ).join("");
  localStorage.setItem("whatelse_workspace", key);
  return key;
}

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(path), {
    cache: "no-store",
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(path.startsWith("/api/sessions") ? { "X-Workspace-Key": workspaceKey() } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const body = await res.text();
    let detail;
    try { detail = JSON.parse(body).detail; } catch { /* plain response */ }
    if (typeof detail === "string") throw new Error(detail);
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
  overrideUseCase?: string,
  preferences?: LanguagePreferences
): Promise<SessionRecord> {
  const data = await jsonFetch<{ session: SessionRecord }>("/api/sessions", {
    method: "POST",
    body: JSON.stringify({
      transcript,
      ...preferences,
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
  filename = "recording.webm",
  language = "auto"
): Promise<{ text: string; language: string; confidence: number | null; provider: string; model: string }> {
  const form = new FormData();
  form.append("file", file, filename);
  form.append("language", language);
  const res = await fetch(apiUrl("/api/transcribe"), {
    method: "POST",
    body: form,
    signal: AbortSignal.timeout(45000),
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `Transcription failed (${res.status})`);
  }
  return res.json();
}

export async function synthesizeSpeech(text: string, language = "en-IN"): Promise<Blob> {
  const res = await fetch(apiUrl("/api/tts"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, language }),
  });
  if (!res.ok) {
    throw new Error(`TTS failed (${res.status})`);
  }
  return res.blob();
}

export interface Brief {
  version: number;
  history: Record<string, { value: string; status: string }>[];
  summaries: Record<string, string>;
}

export async function presentBrief(id: string, version: number, language: string, format?: ReviewFormat) {
  const data = await jsonFetch<{ session: SessionRecord }>(`/api/sessions/${id}/presentation`, {
    method: "POST", body: JSON.stringify({ version, language, format }),
    signal: AbortSignal.timeout(20000),
  });
  return data.session;
}

export interface StreamHandlers {
  signal?: AbortSignal;
  onPreview?: (data: { summary: string }) => void;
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
  const headers: Record<string, string> = { "Content-Type": "application/json", "X-Workspace-Key": workspaceKey() };
  if (options?.bypassCache) {
    headers["X-Bypass-Cache"] = "true";
  }
  const res = await fetch(apiUrl(path), {
    method: "POST",
    headers,
    signal: handlers.signal,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (!res.ok || !res.body) {
    const errText = await res.text();
    throw new Error(errText || `Stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  let finished = false;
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
    if (["complete", "interrupt", "error"].includes(eventName)) finished = true;
    if (eventName === "preview") handlers.onPreview?.(parsed);
    else if (eventName === "route") handlers.onRoute?.(parsed);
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
  if (!finished) throw new Error("The connection ended early. Reopen the note or retry.");
}

export const formatLabels = {
  scope: "Scope summary", visit: "Visit recap", email: "Email",
  whatsapp: "WhatsApp", note: "Action note",
};
export const stateLabels = {
  draft: "Draft", pending: "In review", changes: "Changes requested",
  approved: "Approved", finalized: "Finalized", expired: "Link expired", revoked: "Link revoked",
};
export type ReviewFormat = keyof typeof formatLabels;
export type ReviewState = keyof typeof stateLabels;
export interface Revision {
  format: ReviewFormat;
  version: number;
  state: ReviewState;
  body: string;
  token?: string;
  feedback?: string;
  expires_at?: string;
  decided_at?: string;
  finalized_at?: string;
}
export interface ReviewAction {
  format: ReviewFormat;
  version: number;
  state: ReviewState;
  action: "save" | "request" | "revoke" | "finalize";
  body?: string;
}
export function reviews(id: string, action?: ReviewAction) {
  return jsonFetch<Revision[]>(`/api/sessions/${id}/reviews`,
    action ? { method: "POST", body: JSON.stringify(action) } : {});
}
export function guestReview(token: string, decision?: "approved" | "changes", feedback?: string) {
  return jsonFetch<Revision>("/api/review", {
    method: "POST", credentials: "omit", body: JSON.stringify({ token, decision, feedback }),
  });
}
