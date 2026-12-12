import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  History,
  Mic,
  Moon,
  Paperclip,
  Pencil,
  Send,
  Sparkles,
  Square,
  Sun,
  Trash2,
  Volume2,
} from "lucide-react";
import {
  AgentStepEvent,
  GapItem,
  InterruptPayload,
  RiskFlag,
  SessionRecord,
  UseCaseMeta,
  checkHealth,
  createSession,
  deleteSession,
  listSessions,
  listUseCases,
  streamAgentEndpoint,
  synthesizeSpeech,
  updateSession,
} from "../api/client";
import { CopyButton } from "../components/CopyButton";
import { useVoiceIntake } from "../hooks/useVoiceIntake";

const DEMO_SAMPLES = {
  freelancer:
    "Just got off a call with a D2C skincare founder. They want a Shopify storefront redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, didn't lock budget yet.",
  generic:
    "Thinking about running a weekend AI builders meetup in Indiranagar next month with 40 seats, lightning demos, and coffee sponsors, but haven't locked venue or pricing.",
};

const STEPPER_STAGES = [
  { id: "listening", label: "Listening" },
  { id: "routing", label: "Routing" },
  { id: "extracting", label: "Extracting" },
  { id: "auditing", label: "Auditing Gaps" },
  { id: "ready", label: "Ready" },
];

function stageIndexFromState(
  isRecording: boolean,
  isTranscribing: boolean,
  isStreaming: boolean,
  steps: AgentStepEvent[],
  session: SessionRecord | null
): number {
  if (isRecording || isTranscribing) return 0;
  if (session?.status === "completed") return 4;
  const lastAgent = steps[steps.length - 1]?.agent || "";
  if (lastAgent.includes("strategist") || lastAgent.includes("gap_finder")) return 4;
  if (lastAgent.includes("auditor") || lastAgent.includes("clarify")) return 3;
  if (lastAgent.includes("extractor")) return 2;
  if (lastAgent.includes("orchestrator") || isStreaming) return 1;
  return -1;
}

function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function Workspace() {
  const voice = useVoiceIntake();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null);

  const [isDark, setIsDark] = useState(() =>
    document.documentElement.classList.contains("dark")
  );
  const [wakingBackend, setWakingBackend] = useState(false);
  const [backendReady, setBackendReady] = useState(false);

  const [useCases, setUseCases] = useState<UseCaseMeta[]>([]);
  const [recentSessions, setRecentSessions] = useState<SessionRecord[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);

  const [quickInput, setQuickInput] = useState("");
  const [activeSession, setActiveSession] = useState<SessionRecord | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [agentSteps, setAgentSteps] = useState<AgentStepEvent[]>([]);
  const [routeInfo, setRouteInfo] = useState<{
    use_case_id: string;
    confidence: number;
    reasoning: string;
  } | null>(null);
  const [interruptData, setInterruptData] = useState<InterruptPayload | null>(null);
  const [clarifyReply, setClarifyReply] = useState("");

  const [editingTranscript, setEditingTranscript] = useState(false);
  const [draftTranscript, setDraftTranscript] = useState("");
  const [isSpeakingTTS, setIsSpeakingTTS] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState("");

  const toggleTheme = () => {
    const nextDark = !isDark;
    setIsDark(nextDark);
    document.documentElement.classList.toggle("dark", nextDark);
    try {
      localStorage.setItem("whatelse_theme", nextDark ? "dark" : "light");
    } catch {
      /* ignore storage errors */
    }
  };

  const refreshMetadata = useCallback(async () => {
    const slowTimer = window.setTimeout(() => setWakingBackend(true), 2000);
    try {
      await checkHealth();
      setBackendReady(true);
      const [ucs, sess] = await Promise.all([listUseCases(), listSessions()]);
      setUseCases(ucs);
      setRecentSessions(sess);
    } catch {
      setErrorBanner("Unable to reach WhatElse backend. Check that FastAPI is running.");
    } finally {
      window.clearTimeout(slowTimer);
      setWakingBackend(false);
    }
  }, []);

  useEffect(() => {
    void refreshMetadata();
  }, [refreshMetadata]);

  const attachStreamHandlers = useCallback(() => ({
    onRoute: (data: { use_case_id: string; confidence: number; reasoning: string }) => {
      setRouteInfo(data);
      setLiveStatus(`Routed to ${data.use_case_id}`);
    },
    onAgentStep: (evt: AgentStepEvent) => {
      setAgentSteps((prev) => [...prev, evt]);
      setLiveStatus(evt.label);
    },
    onInterrupt: ({
      session,
      interrupt,
    }: {
      session: SessionRecord;
      interrupt: InterruptPayload;
    }) => {
      setActiveSession(session);
      setDraftTranscript(session.transcript);
      setInterruptData(interrupt);
      setIsStreaming(false);
      setLiveStatus("Additional details needed before finalizing.");
    },
    onComplete: ({ session }: { session: SessionRecord }) => {
      setActiveSession(session);
      setDraftTranscript(session.transcript);
      setInterruptData(null);
      setIsStreaming(false);
      setLiveStatus("Analysis ready.");
      void listSessions().then(setRecentSessions).catch(() => {});
    },
    onError: (detail: string) => {
      setErrorBanner(detail);
      setIsStreaming(false);
    },
  }), []);

  const runTranscriptPipeline = useCallback(
    async (transcriptText: string, overrideUseCase?: string) => {
      const cleaned = transcriptText.trim();
      if (!cleaned) return;

      setErrorBanner(null);
      setInterruptData(null);
      setAgentSteps([]);
      setRouteInfo(null);
      setIsStreaming(true);
      setLiveStatus("Creating session and routing...");

      try {
        const created = await createSession(cleaned, overrideUseCase);
        setActiveSession(created);
        setDraftTranscript(created.transcript);

        const query = overrideUseCase
          ? `?override_use_case=${encodeURIComponent(overrideUseCase)}`
          : "";
        await streamAgentEndpoint(
          `/api/sessions/${created.id}/stream${query}`,
          undefined,
          attachStreamHandlers()
        );
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "Failed to run agent pipeline");
        setIsStreaming(false);
      }
    },
    [attachStreamHandlers]
  );

  const handleMicToggle = async () => {
    if (voice.isRecording) {
      const transcribed = await voice.stopRecording();
      if (transcribed?.text) {
        await runTranscriptPipeline(transcribed.text);
      }
      return;
    }
    await voice.startRecording();
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const transcribed = await voice.transcribeFile(file);
    if (transcribed?.text) {
      await runTranscriptPipeline(transcribed.text);
    }
  };

  const handleQuickSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickInput.trim() || isStreaming) return;
    const text = quickInput;
    setQuickInput("");
    await runTranscriptPipeline(text);
  };

  const handleResume = async (answerText: string) => {
    if (!activeSession || isStreaming) return;
    setErrorBanner(null);
    setIsStreaming(true);
    setLiveStatus("Resuming agent workflow...");
    try {
      await streamAgentEndpoint(
        `/api/sessions/${activeSession.id}/resume`,
        { answer: answerText },
        attachStreamHandlers()
      );
      setClarifyReply("");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Resume failed");
      setIsStreaming(false);
    }
  };

  const handleClarifyVoice = async () => {
    if (voice.isRecording) {
      const res = await voice.stopRecording();
      if (res?.text) {
        setClarifyReply(res.text);
      }
      return;
    }
    await voice.startRecording();
  };

  const handleSwitchUseCase = async (newUseCaseId: string) => {
    if (!activeSession || isStreaming || newUseCaseId === activeSession.use_case_id) return;
    setErrorBanner(null);
    setInterruptData(null);
    setAgentSteps([]);
    setIsStreaming(true);
    setLiveStatus(`Switching to ${newUseCaseId}...`);
    try {
      await streamAgentEndpoint(
        `/api/sessions/${activeSession.id}/switch-use-case`,
        { use_case_id: newUseCaseId },
        attachStreamHandlers()
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to switch use case");
      setIsStreaming(false);
    }
  };

  const handleSaveTranscriptEdit = async () => {
    if (!activeSession || !draftTranscript.trim()) return;
    try {
      const updated = await updateSession(activeSession.id, {
        transcript: draftTranscript.trim(),
      });
      setActiveSession(updated);
      setEditingTranscript(false);
      setLiveStatus("Transcript updated.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to save transcript edit");
    }
  };

  const handleSpeakOutput = async (textToSpeak: string) => {
    if (!textToSpeak.trim() || isSpeakingTTS) return;
    setIsSpeakingTTS(true);
    try {
      const audioBlob = await synthesizeSpeech(textToSpeak);
      const url = URL.createObjectURL(audioBlob);
      const audio = new Audio(url);
      audioPlayerRef.current = audio;
      audio.onended = () => {
        URL.revokeObjectURL(url);
        setIsSpeakingTTS(false);
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        setIsSpeakingTTS(false);
      };
      await audio.play();
    } catch {
      if ("speechSynthesis" in window) {
        const utter = new SpeechSynthesisUtterance(textToSpeak);
        utter.onend = () => setIsSpeakingTTS(false);
        window.speechSynthesis.speak(utter);
      } else {
        setIsSpeakingTTS(false);
      }
    }
  };

  const handleLoadSession = (sess: SessionRecord) => {
    setActiveSession(sess);
    setDraftTranscript(sess.transcript);
    setRouteInfo({
      use_case_id: sess.use_case_id,
      confidence: sess.confidence,
      reasoning: "",
    });
    setInterruptData(null);
    setAgentSteps([]);
    setHistoryOpen(false);
  };

  const handleDeleteSession = async (id: string) => {
    try {
      await deleteSession(id);
      setRecentSessions((prev) => prev.filter((s) => s.id !== id));
      if (activeSession?.id === id) setActiveSession(null);
    } catch {
      /* ignore */
    }
  };

  const activeStageIdx = stageIndexFromState(
    voice.isRecording,
    voice.isTranscribing,
    isStreaming,
    agentSteps,
    activeSession
  );

  const output = (activeSession?.structured_output || {}) as Record<string, unknown>;
  const activeUseCaseId = routeInfo?.use_case_id || activeSession?.use_case_id || "generic";
  const activeUseCaseTitle =
    useCases.find((u) => u.id === activeUseCaseId)?.title || activeUseCaseId;
  const confidencePct = Math.round(
    ((routeInfo?.confidence ?? activeSession?.confidence ?? 0) || 0) * 100
  );

  const combinedError = errorBanner || voice.error;

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Centralized Polite Status Region */}
      <div className="visually-hidden" aria-live="polite">
        {liveStatus}
      </div>

      {/* Top Navigation Chrome */}
      <header className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="font-editorial text-2xl tracking-tight">WhatElse</span>
            <span className="hidden rounded-sm border border-[var(--border-subtle)] px-2 py-0.5 font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)] sm:inline-block">
              Voice Agent
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setHistoryOpen((v) => !v)}
              aria-expanded={historyOpen}
              className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)]"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              <span>History ({recentSessions.length})</span>
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
              className="tactile-press inline-flex h-8 w-8 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:border-[var(--border-strong)]"
            >
              {isDark ? (
                <Sun className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        {wakingBackend && !backendReady && (
          <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2 text-center font-mono text-xs text-[var(--status-warning)]">
            Waking AI engine on free tier... first request may take ~30s.
          </div>
        )}
      </header>

      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
        {/* Recent Sessions Drawer */}
        {historyOpen && (
          <section className="panel mb-6 p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                Saved Sessions (Neon Postgres)
              </h2>
              <button
                type="button"
                onClick={() => setHistoryOpen(false)}
                className="font-mono text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                Close
              </button>
            </div>
            {recentSessions.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No saved sessions yet.</p>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)]">
                {recentSessions.map((sess) => (
                  <li
                    key={sess.id}
                    className="flex items-center justify-between gap-3 py-2.5"
                  >
                    <button
                      type="button"
                      onClick={() => handleLoadSession(sess)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                        <span>{sess.use_case_id}</span>
                        <span>·</span>
                        <span>{sess.completeness_score}%</span>
                      </div>
                      <p className="truncate text-sm text-[var(--text-primary)]">
                        {sess.transcript}
                      </p>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteSession(sess.id)}
                      aria-label={`Delete session ${sess.id}`}
                      className="p-1.5 text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {/* Centerpiece Voice-First Studio Intake Deck */}
        <section className="panel studio-grid p-6 sm:p-10">
          <div className="mx-auto flex max-w-2xl flex-col items-center text-center">
            <p className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
              Speak freely · Auto-routed multi-agent analysis
            </p>
            <h1 className="font-editorial mt-2 text-4xl tracking-tight sm:text-5xl">
              Speak your thought. Spot what&apos;s missing.
            </h1>

            {/* Primary Mic Control */}
            <div className="relative mt-8 flex items-center justify-center">
              {voice.isRecording && (
                <span
                  aria-hidden="true"
                  className="mic-pulse-ring absolute h-24 w-24 rounded-full border border-[var(--status-danger)]"
                />
              )}
              <button
                type="button"
                onClick={handleMicToggle}
                disabled={voice.isTranscribing || isStreaming}
                aria-label={voice.isRecording ? "Stop recording" : "Tap to speak"}
                className={`tactile-press relative flex h-24 w-24 items-center justify-center rounded-full border transition-colors ${
                  voice.isRecording
                    ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-white"
                    : "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
                } disabled:opacity-50`}
              >
                {voice.isRecording ? (
                  <Square className="h-8 w-8 fill-current" aria-hidden="true" />
                ) : (
                  <Mic className="h-9 w-9" aria-hidden="true" />
                )}
              </button>
            </div>

            {/* Live Waveform / Recording State */}
            <div className="mt-4 flex min-h-6 items-center gap-2 font-mono text-xs text-[var(--text-muted)]">
              {voice.isRecording ? (
                <>
                  <span className="flex h-4 items-end gap-0.5" aria-hidden="true">
                    <span className="eq-bar h-3.5 w-1 bg-[var(--status-danger)]" />
                    <span className="eq-bar h-4 w-1 bg-[var(--status-danger)]" />
                    <span className="eq-bar h-2.5 w-1 bg-[var(--status-danger)]" />
                    <span className="eq-bar h-4 w-1 bg-[var(--status-danger)]" />
                    <span className="eq-bar h-3 w-1 bg-[var(--status-danger)]" />
                  </span>
                  <span className="text-[var(--status-danger)]">
                    Recording {formatDuration(voice.durationSec)} — tap to finish
                  </span>
                </>
              ) : voice.isTranscribing ? (
                <span>Transcribing audio via Groq Whisper...</span>
              ) : (
                <span>Tap the mic to speak, or drop an audio clip</span>
              )}
            </div>

            {/* Compact Text Input + Audio Upload */}
            <form
              onSubmit={handleQuickSubmit}
              className="mt-6 flex w-full items-center gap-2 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-1.5"
            >
              <label htmlFor="quick-note-input" className="visually-hidden">
                Or type or paste a spoken note
              </label>
              <input
                id="quick-note-input"
                type="text"
                value={quickInput}
                onChange={(e) => setQuickInput(e.target.value)}
                placeholder="Or type / paste a quick brief or idea..."
                disabled={isStreaming || voice.isRecording}
                className="min-w-0 flex-1 bg-transparent px-2.5 py-1.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
              />
              <input
                ref={fileInputRef}
                type="file"
                accept="audio/*"
                onChange={handleFileUpload}
                className="hidden"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isStreaming || voice.isTranscribing}
                aria-label="Upload audio clip"
                className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
              >
                <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Audio</span>
              </button>
              <button
                type="submit"
                disabled={!quickInput.trim() || isStreaming}
                aria-label="Analyze text note"
                className="tactile-press inline-flex items-center gap-1 rounded-sm bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] hover:bg-[var(--accent-hover)] disabled:opacity-40"
              >
                <span>Run</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </form>

            {/* Hackathon Demo Mode Samples */}
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
              <span className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                Demo Mode:
              </span>
              <button
                type="button"
                disabled={isStreaming || voice.isRecording}
                onClick={() => runTranscriptPipeline(DEMO_SAMPLES.freelancer)}
                className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-50"
              >
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                <span>Try Freelancer Sample</span>
              </button>
              <button
                type="button"
                disabled={isStreaming || voice.isRecording}
                onClick={() => runTranscriptPipeline(DEMO_SAMPLES.generic)}
                className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-50"
              >
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                <span>Try Generic Idea Sample</span>
              </button>
            </div>
          </div>
        </section>

        {/* Error Alert */}
        {combinedError && (
          <div
            role="alert"
            className="mt-4 flex items-center justify-between rounded-sm border border-[var(--status-danger)] bg-[var(--bg-elevated)] px-4 py-2.5 text-sm text-[var(--status-danger)]"
          >
            <span>{combinedError}</span>
            <button
              type="button"
              onClick={() => {
                setErrorBanner(null);
                voice.clearError();
              }}
              className="font-mono text-xs underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Live Multi-Agent SSE Stepper */}
        {(activeStageIdx >= 0 || isStreaming) && (
          <section className="panel mt-6 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <ol className="flex flex-wrap items-center gap-2 sm:gap-4">
                {STEPPER_STAGES.map((stage, idx) => {
                  const done = activeStageIdx > idx || (idx === 4 && activeStageIdx === 4);
                  const current = activeStageIdx === idx && isStreaming;
                  return (
                    <li
                      key={stage.id}
                      className={`flex items-center gap-1.5 font-mono text-xs ${
                        done
                          ? "text-[var(--status-success)]"
                          : current
                            ? "font-semibold text-[var(--text-primary)]"
                            : "text-[var(--text-muted)]"
                      }`}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{stage.label}</span>
                      {idx < STEPPER_STAGES.length - 1 && (
                        <span className="ml-1 text-[var(--border-strong)]">→</span>
                      )}
                    </li>
                  );
                })}
              </ol>

              {agentSteps.length > 0 && (
                <span className="font-mono text-[11px] text-[var(--text-muted)]">
                  {agentSteps[agentSteps.length - 1]?.label}
                </span>
              )}
            </div>

            {isStreaming && (
              <div className="relative mt-3 h-0.5 overflow-hidden bg-[var(--border-subtle)]">
                <div className="api-beam h-full w-1/3 bg-[var(--accent)]" />
              </div>
            )}
          </section>
        )}

        {/* Active Session Results */}
        {activeSession && (
          <section className="mt-6 space-y-5">
            {/* Route Override Pill + Completeness Meter */}
            <div className="panel flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-medium text-[var(--text-primary)]">
                  Detected: {activeUseCaseTitle}
                  {confidencePct > 0 ? ` (${confidencePct}%)` : ""}
                </span>
                <span className="text-[var(--border-strong)]">·</span>
                <label htmlFor="switch-use-case" className="font-mono text-xs text-[var(--text-muted)]">
                  Switch:
                </label>
                <select
                  id="switch-use-case"
                  value={activeUseCaseId}
                  disabled={isStreaming}
                  onChange={(e) => handleSwitchUseCase(e.target.value)}
                  className="rounded-sm border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
                >
                  {(useCases.length > 0
                    ? useCases
                    : [
                        { id: "freelancer", title: "Freelancer Brief" },
                        { id: "generic", title: "Universal Gap Finder" },
                      ]
                  ).map((uc) => (
                    <option key={uc.id} value={uc.id}>
                      {uc.title}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center gap-3 font-mono text-xs">
                <span
                  className={
                    activeSession.completeness_score >= 70
                      ? "text-[var(--status-success)]"
                      : "text-[var(--status-warning)]"
                  }
                >
                  Readiness: {activeSession.completeness_score}%
                </span>
                {typeof output.summary === "string" && output.summary && (
                  <button
                    type="button"
                    onClick={() => handleSpeakOutput(String(output.summary))}
                    disabled={isSpeakingTTS}
                    className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-2 py-1 text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)]"
                  >
                    <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{isSpeakingTTS ? "Playing..." : "Listen"}</span>
                  </button>
                )}
              </div>
            </div>

            {/* Tap-to-Edit Transcript Pill */}
            <div className="panel panel-muted px-4 py-3">
              <div className="mb-1.5 flex items-center justify-between">
                <span className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                  Spoken Transcript (Tap to Fix STT Errors)
                </span>
                {!editingTranscript ? (
                  <button
                    type="button"
                    onClick={() => setEditingTranscript(true)}
                    className="inline-flex items-center gap-1 font-mono text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <Pencil className="h-3 w-3" aria-hidden="true" />
                    <span>Edit</span>
                  </button>
                ) : (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setDraftTranscript(activeSession.transcript);
                        setEditingTranscript(false);
                      }}
                      className="font-mono text-xs text-[var(--text-muted)]"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={handleSaveTranscriptEdit}
                      className="rounded-sm bg-[var(--accent)] px-2 py-0.5 font-mono text-xs text-[var(--accent-fg)]"
                    >
                      Save
                    </button>
                  </div>
                )}
              </div>
              {editingTranscript ? (
                <textarea
                  value={draftTranscript}
                  onChange={(e) => setDraftTranscript(e.target.value)}
                  rows={3}
                  className="w-full rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-2 text-sm text-[var(--text-primary)]"
                />
              ) : (
                <p
                  onClick={() => setEditingTranscript(true)}
                  className="cursor-pointer text-sm text-[var(--text-primary)]"
                >
                  {activeSession.transcript}
                </p>
              )}
            </div>

            {/* Stateful Interrupt Clarification Card */}
            {interruptData && (
              <div className="panel border-[var(--status-warning)] p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-editorial text-2xl">
                    Quick Follow-Up Before Drafting ({interruptData.completeness_score}% ready)
                  </h2>
                  <button
                    type="button"
                    onClick={() => handleSpeakOutput(interruptData.questions.join(" "))}
                    className="inline-flex items-center gap-1 font-mono text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Ask aloud</span>
                  </button>
                </div>

                {interruptData.missing_pillars && interruptData.missing_pillars.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {interruptData.missing_pillars.map((pillar) => (
                      <span
                        key={pillar}
                        className="rounded-sm border border-[var(--border-strong)] px-2 py-0.5 font-mono text-[11px] text-[var(--status-warning)]"
                      >
                        Missing: {pillar}
                      </span>
                    ))}
                  </div>
                )}

                <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm">
                  {interruptData.questions.map((q) => (
                    <li key={q}>{q}</li>
                  ))}
                </ul>

                <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={clarifyReply}
                    onChange={(e) => setClarifyReply(e.target.value)}
                    placeholder="Speak or type missing details (e.g. Budget 75k, 3 weeks, 2 revisions)..."
                    className="min-w-0 flex-1 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleClarifyVoice}
                      aria-label={voice.isRecording ? "Stop answer recording" : "Speak answer"}
                      className={`tactile-press inline-flex items-center gap-1 rounded-sm border px-3 py-2 font-mono text-xs ${
                        voice.isRecording
                          ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-white"
                          : "border-[var(--border-strong)] bg-[var(--bg-elevated)]"
                      }`}
                    >
                      <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{voice.isRecording ? "Stop" : "Speak"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={!clarifyReply.trim() || isStreaming}
                      onClick={() => handleResume(clarifyReply)}
                      className="tactile-press inline-flex items-center gap-1 rounded-sm bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-[var(--accent-fg)] disabled:opacity-40"
                    >
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Resume</span>
                    </button>
                    <button
                      type="button"
                      disabled={isStreaming}
                      onClick={() => handleResume("skip")}
                      className="rounded-sm border border-[var(--border-subtle)] px-3 py-2 font-mono text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      Skip &amp; Draft
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* Structured Final Output */}
            {activeSession.status === "completed" && Object.keys(output).length > 0 && (
              <div className="space-y-4">
                {/* Summary */}
                <div className="panel p-5">
                  <h2 className="font-editorial text-2xl">
                    {activeUseCaseId === "freelancer"
                      ? "Scope Summary"
                      : `${String(output.detected_category || "Structured Summary")}`}
                  </h2>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--text-primary)]">
                    {String(output.summary || "")}
                  </p>

                  {/* Key Metadata Pills for Freelancer */}
                  {activeUseCaseId === "freelancer" && (
                    <div className="mt-4 grid gap-2 sm:grid-cols-3">
                      <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5">
                        <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          Timeline
                        </div>
                        <div className="mt-0.5 text-sm font-medium">
                          {String(output.timeline || "Not specified")}
                        </div>
                      </div>
                      <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5">
                        <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          Budget
                        </div>
                        <div className="mt-0.5 text-sm font-medium">
                          {String(output.budget || "Not specified")}
                        </div>
                      </div>
                      <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5">
                        <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          Revisions
                        </div>
                        <div className="mt-0.5 text-sm font-medium">
                          {String(output.revision_terms || "Not specified")}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Deliverables or Key Facts */}
                  {Array.isArray(output.deliverables) && output.deliverables.length > 0 && (
                    <div className="mt-4">
                      <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                        Verified Deliverables
                      </h3>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">
                        {(output.deliverables as string[]).map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {Array.isArray(output.key_facts) && output.key_facts.length > 0 && (
                    <div className="mt-4">
                      <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                        Key Facts
                      </h3>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">
                        {(output.key_facts as string[]).map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {/* Missing Gaps & Risk Flags */}
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="panel p-5">
                    <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                      Missing Details &amp; Questions
                    </h3>
                    {((output.gaps as GapItem[]) || []).length === 0 ? (
                      <p className="mt-2 text-sm text-[var(--text-muted)]">No critical gaps flagged.</p>
                    ) : (
                      <ul className="mt-2.5 space-y-3">
                        {((output.gaps as GapItem[]) || []).map((g, idx) => (
                          <li
                            key={`${g.field}-${idx}`}
                            className="border-l-2 border-[var(--status-warning)] pl-3"
                          >
                            <div className="font-mono text-xs font-medium">{g.field}</div>
                            <p className="text-sm">{g.question}</p>
                            <p className="text-xs text-[var(--text-muted)]">{g.why_it_matters}</p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div className="panel p-5">
                    <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                      {activeUseCaseId === "freelancer"
                        ? "Risk Flags & Critic Checks"
                        : "Suggested Next Steps"}
                    </h3>
                    {activeUseCaseId === "freelancer" ? (
                      <ul className="mt-2.5 space-y-3">
                        {((output.risk_flags as RiskFlag[]) || []).map((r, idx) => (
                          <li
                            key={`${r.title}-${idx}`}
                            className="flex items-start gap-2 text-sm"
                          >
                            <AlertTriangle
                              className="mt-0.5 h-4 w-4 shrink-0 text-[var(--status-warning)]"
                              aria-hidden="true"
                            />
                            <div>
                              <div className="font-medium">
                                {r.title}{" "}
                                <span className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                                  ({r.severity})
                                </span>
                              </div>
                              <p className="text-xs text-[var(--text-muted)]">{r.reason}</p>
                            </div>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <ul className="mt-2.5 list-disc space-y-1.5 pl-5 text-sm">
                        {((output.suggested_next_steps as string[]) || []).map((step) => (
                          <li key={step}>{step}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                {/* 1-Click Copyable Closing Action */}
                {typeof output.whatsapp_follow_up === "string" && output.whatsapp_follow_up && (
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="panel p-5">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                          WhatsApp Client Follow-Up
                        </h3>
                        <CopyButton
                          text={String(output.whatsapp_follow_up)}
                          label="Copy WhatsApp"
                          ariaLabel="Copy WhatsApp client follow-up message"
                        />
                      </div>
                      <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
                        {String(output.whatsapp_follow_up)}
                      </pre>
                    </div>

                    <div className="panel p-5">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                          Email Follow-Up
                        </h3>
                        <CopyButton
                          text={`Subject: ${String(output.email_subject || "")}\n\n${String(
                            output.email_follow_up || ""
                          )}`}
                          label="Copy Email"
                          ariaLabel="Copy email client follow-up message"
                        />
                      </div>
                      {typeof output.email_subject === "string" && (
                        <p className="mb-2 font-mono text-xs text-[var(--text-muted)]">
                          Subject: {output.email_subject}
                        </p>
                      )}
                      <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
                        {String(output.email_follow_up || "")}
                      </pre>
                    </div>
                  </div>
                )}

                {typeof output.draft_action_message === "string" &&
                  output.draft_action_message && (
                    <div className="panel p-5">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                          Shareable Action Summary
                        </h3>
                        <CopyButton
                          text={String(output.draft_action_message)}
                          label="Copy Note"
                          ariaLabel="Copy shareable action summary"
                        />
                      </div>
                      <p className="whitespace-pre-wrap text-sm leading-relaxed">
                        {String(output.draft_action_message)}
                      </p>
                    </div>
                  )}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
