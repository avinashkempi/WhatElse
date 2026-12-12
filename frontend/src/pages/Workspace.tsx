import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  History,
  Mic,
  Moon,
  Paperclip,
  Pencil,
  Plus,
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
import { AgentTracePanel } from "../components/AgentTracePanel";
import { CopyButton } from "../components/CopyButton";
import { useVoiceIntake } from "../hooks/useVoiceIntake";

const DEMO_SAMPLES = {
  freelancer:
    "Just got off a call with a D2C skincare founder. They want a Shopify storefront redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, budget around 90k INR, didn't lock revision limits yet.",
  real_estate:
    "Visited a 3 BHK apartment in Whitefield today, 1,450 sq ft carpet area, builder asking 1.35 Cr. Great natural light and walking distance to metro, but they haven't shared the RERA ID or car parking cost yet.",
  generic:
    "Thinking about running a weekend AI builders meetup in Indiranagar next month with 40 seats, lightning demos, and coffee sponsors, but haven't locked venue or pricing.",
};

function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function Workspace() {
  const voice = useVoiceIntake();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [isDark, setIsDark] = useState(() =>
    document.documentElement.classList.contains("dark")
  );
  const [wakingBackend, setWakingBackend] = useState(false);
  const [backendReady, setBackendReady] = useState(false);

  const [useCases, setUseCases] = useState<UseCaseMeta[]>([]);
  const [recentSessions, setRecentSessions] = useState<SessionRecord[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);

  const [quickInput, setQuickInput] = useState("");
  const [refineInput, setRefineInput] = useState("");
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
  const [activeTab, setActiveTab] = useState<"overview" | "followups">("overview");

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

  const attachStreamHandlers = useCallback(
    () => ({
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
    }),
    []
  );

  const runTranscriptPipeline = useCallback(
    async (transcriptText: string, overrideUseCase?: string) => {
      const cleaned = transcriptText.trim();
      if (!cleaned) return;

      setErrorBanner(null);
      setInterruptData(null);
      setAgentSteps([]);
      setRouteInfo(null);
      setActiveTab("overview");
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

  const handleRefineSubmit = async (followUpText: string) => {
    if (!activeSession || !followUpText.trim() || isStreaming) return;
    setErrorBanner(null);
    setAgentSteps([]);
    setIsStreaming(true);
    setLiveStatus("Updating analysis with your follow-up...");
    try {
      await streamAgentEndpoint(
        `/api/sessions/${activeSession.id}/refine`,
        { follow_up: followUpText.trim() },
        attachStreamHandlers()
      );
      setRefineInput("");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Follow-up update failed");
      setIsStreaming(false);
    }
  };

  const handleVoiceReply = async (target: "clarify" | "refine") => {
    if (voice.isRecording) {
      const res = await voice.stopRecording();
      if (res?.text) {
        if (target === "clarify") setClarifyReply(res.text);
        else await handleRefineSubmit(res.text);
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
    const savedTrace = (sess.structured_output?._agent_trace || []) as AgentStepEvent[];
    setAgentSteps(savedTrace);
    setInterruptData(null);
    setActiveTab("overview");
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

  const handleResetSession = () => {
    setActiveSession(null);
    setAgentSteps([]);
    setRouteInfo(null);
    setInterruptData(null);
    setErrorBanner(null);
    setActiveTab("overview");
  };

  const output = (activeSession?.structured_output || {}) as Record<string, unknown>;
  const followUps = (output._follow_ups as string[] | undefined) || [];
  const activeUseCaseId = routeInfo?.use_case_id || activeSession?.use_case_id || "generic";
  const activeUseCaseTitle =
    useCases.find((u) => u.id === activeUseCaseId)?.title || activeUseCaseId;
  const confidencePct = Math.round(
    ((routeInfo?.confidence ?? activeSession?.confidence ?? 0) || 0) * 100
  );
  const priceMetrics = (output.price_metrics || {}) as Record<string, unknown>;
  const riskMetrics = (output.risk_metrics || {}) as Record<string, unknown>;
  const combinedError = errorBanner || voice.error;

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <div className="visually-hidden" aria-live="polite">
        {liveStatus}
      </div>

      {/* Top Navigation Chrome */}
      <header className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handleResetSession}
              className="font-editorial text-2xl tracking-tight"
            >
              WhatElse
            </button>
            <span className="hidden items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] px-2 py-0.5 font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)] sm:inline-flex">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendReady ? "bg-[var(--status-success)]" : "bg-[var(--status-warning)]"
                }`}
              />
              <span>{backendReady ? "Agents Online" : "Connecting"}</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            {activeSession && (
              <button
                type="button"
                onClick={handleResetSession}
                className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:bg-[var(--bg-surface)]"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>New Brief</span>
              </button>
            )}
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

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        {/* History Drawer */}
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
                  <li key={sess.id} className="flex items-center justify-between gap-3 py-2.5">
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

        {/* Error Alert */}
        {combinedError && (
          <div
            role="alert"
            className="mb-5 flex items-center justify-between rounded-sm border border-[var(--status-danger)] bg-[var(--bg-elevated)] px-4 py-2.5 text-sm text-[var(--status-danger)]"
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

        {/* Hero Voice Studio (When No Session Is Active) */}
        {!activeSession ? (
          <section className="panel studio-grid mx-auto max-w-3xl p-8 sm:p-12">
            <div className="mx-auto flex max-w-xl flex-col items-center text-center">
              <p className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                Voice-first · Multi-agent analysis
              </p>
              <h1 className="font-editorial mt-2 text-4xl tracking-tight sm:text-5xl">
                Speak freely. Spot what&apos;s missing.
              </h1>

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
                      Recording {formatDuration(voice.durationSec)} — tap to analyze
                    </span>
                  </>
                ) : voice.isTranscribing ? (
                  <span>Transcribing audio via Groq Whisper...</span>
                ) : (
                  <span>Tap mic to speak — routes automatically to the right agents</span>
                )}
              </div>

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
                  placeholder="Or type / paste a brief, site visit note, or idea..."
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

              <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
                <span className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                  Try Sample:
                </span>
                <button
                  type="button"
                  disabled={isStreaming || voice.isRecording}
                  onClick={() => runTranscriptPipeline(DEMO_SAMPLES.freelancer)}
                  className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-50"
                >
                  <Sparkles className="h-3 w-3" aria-hidden="true" />
                  <span>Freelancer Brief</span>
                </button>
                <button
                  type="button"
                  disabled={isStreaming || voice.isRecording}
                  onClick={() => runTranscriptPipeline(DEMO_SAMPLES.real_estate)}
                  className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-50"
                >
                  <Sparkles className="h-3 w-3" aria-hidden="true" />
                  <span>Real Estate Visit</span>
                </button>
                <button
                  type="button"
                  disabled={isStreaming || voice.isRecording}
                  onClick={() => runTranscriptPipeline(DEMO_SAMPLES.generic)}
                  className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-50"
                >
                  <Sparkles className="h-3 w-3" aria-hidden="true" />
                  <span>Generic Idea</span>
                </button>
              </div>
            </div>
          </section>
        ) : (
          /* Two-Column Studio Workspace (Active Session + Interactive Trace Panel) */
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Left Column: Structured Brief, Gaps & Multi-Turn Follow-Up */}
            <div className="space-y-4 lg:col-span-7">
              <h1 className="visually-hidden">WhatElse Analysis Workspace</h1>

              {/* Route Override + Readiness Header */}
              <div className="panel flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-medium text-[var(--text-primary)]">
                    {activeUseCaseTitle}
                    {confidencePct > 0 ? ` (${confidencePct}%)` : ""}
                  </span>
                  <span className="text-[var(--border-strong)]">·</span>
                  <label
                    htmlFor="switch-use-case"
                    className="font-mono text-xs text-[var(--text-muted)]"
                  >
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
                          { id: "real_estate", title: "Real Estate Site Visit" },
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

              {/* Tap-to-Edit Transcript */}
              <div className="panel panel-muted px-4 py-3">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                    Spoken Transcript
                    {followUps.length > 0 ? ` · ${followUps.length} follow-up(s)` : ""}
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
                {followUps.length > 0 && (
                  <ul className="mt-2 space-y-1 border-t border-[var(--border-subtle)] pt-2 text-xs text-[var(--text-muted)]">
                    {followUps.map((f, i) => (
                      <li key={`${f}-${i}`}>+ {f}</li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Smart Interrupt Card */}
              {interruptData && (
                <div className="panel border-[var(--status-warning)] p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="font-editorial text-2xl">
                      Quick Follow-Up Needed ({interruptData.completeness_score}% ready)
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
                      placeholder="Speak or type missing details..."
                      className="min-w-0 flex-1 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 py-2 text-sm"
                    />
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleVoiceReply("clarify")}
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
                        Skip
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {/* Completed Output with Accessible Tabs */}
              {activeSession.status === "completed" && Object.keys(output).length > 0 && (
                <div className="panel">
                  <div
                    role="tablist"
                    aria-label="Analysis views"
                    className="flex border-b border-[var(--border-subtle)] px-4"
                  >
                    <button
                      type="button"
                      role="tab"
                      id="tab-overview"
                      aria-selected={activeTab === "overview"}
                      onClick={() => setActiveTab("overview")}
                      onKeyDown={(e) => {
                        if (e.key === "ArrowRight") setActiveTab("followups");
                      }}
                      className={`relative px-3 py-3 font-mono text-xs ${
                        activeTab === "overview"
                          ? "border-b-2 border-[var(--accent)] font-semibold text-[var(--text-primary)]"
                          : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      Overview &amp; Gaps
                    </button>
                    <button
                      type="button"
                      role="tab"
                      id="tab-followups"
                      aria-selected={activeTab === "followups"}
                      onClick={() => setActiveTab("followups")}
                      onKeyDown={(e) => {
                        if (e.key === "ArrowLeft") setActiveTab("overview");
                      }}
                      className={`relative px-3 py-3 font-mono text-xs ${
                        activeTab === "followups"
                          ? "border-b-2 border-[var(--accent)] font-semibold text-[var(--text-primary)]"
                          : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      Follow-Up Drafts
                    </button>
                  </div>

                  {/* Tab 1: Overview & Gaps */}
                  <div
                    role="tabpanel"
                    aria-labelledby="tab-overview"
                    hidden={activeTab !== "overview"}
                    className="space-y-5 p-5"
                  >
                    <div>
                      <h2 className="font-editorial text-2xl">
                        {activeUseCaseId === "freelancer"
                          ? "Scope Summary"
                          : activeUseCaseId === "real_estate"
                            ? "Site Visit Verdict"
                            : String(output.detected_category || "Structured Summary")}
                      </h2>
                      <p className="mt-2 text-sm leading-relaxed">
                        {String(output.summary || "")}
                      </p>
                      {typeof output.scorecard_verdict === "string" &&
                        output.scorecard_verdict && (
                          <p className="mt-2 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 font-mono text-xs">
                            Verdict: {output.scorecard_verdict}
                          </p>
                        )}
                    </div>

                    {/* Domain Metrics Row */}
                    {activeUseCaseId === "freelancer" && (
                      <div className="grid gap-2 sm:grid-cols-4">
                        {[
                          ["Timeline", output.timeline || "TBD"],
                          ["Budget", output.budget || "TBD"],
                          ["Revisions", output.revision_terms || "Uncapped"],
                          ["Creep Risk", riskMetrics.scope_creep_risk || "medium"],
                        ].map(([k, v]) => (
                          <div
                            key={String(k)}
                            className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5"
                          >
                            <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                              {String(k)}
                            </div>
                            <div className="mt-0.5 text-xs font-semibold uppercase">
                              {String(v)}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {activeUseCaseId === "real_estate" && (
                      <div className="grid gap-2 sm:grid-cols-4">
                        {[
                          ["Config", output.configuration || output.property_type || "TBD"],
                          ["Location", output.location || "TBD"],
                          ["Asking / Budget", output.asking_or_budget || "TBD"],
                          [
                            "Price / sq.ft",
                            priceMetrics.price_per_sqft_inr
                              ? `₹${Number(priceMetrics.price_per_sqft_inr).toLocaleString()}`
                              : "N/A",
                          ],
                        ].map(([k, v]) => (
                          <div
                            key={String(k)}
                            className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5"
                          >
                            <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                              {String(k)}
                            </div>
                            <div className="mt-0.5 text-xs font-semibold">{String(v)}</div>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Verified Highlights / Deliverables / Key Facts */}
                    {(
                      [
                        ["Verified Deliverables", output.deliverables],
                        ["Visit Highlights", output.highlights],
                        ["Observed Issues", output.stated_issues],
                        ["Key Facts", output.key_facts],
                      ] as const
                    ).map(
                      ([title, list]) =>
                        Array.isArray(list) &&
                        list.length > 0 && (
                          <div key={title}>
                            <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                              {title}
                            </h3>
                            <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">
                              {(list as string[]).map((item) => (
                                <li key={item}>{item}</li>
                              ))}
                            </ul>
                          </div>
                        )
                    )}

                    {/* Gaps & Risk Flags */}
                    <div className="grid gap-4 border-t border-[var(--border-subtle)] pt-4 md:grid-cols-2">
                      <div>
                        <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                          Missing Details &amp; Questions
                        </h3>
                        <ul className="mt-2 space-y-2.5">
                          {((output.gaps as GapItem[]) || []).map((g, idx) => (
                            <li
                              key={`${g.field}-${idx}`}
                              className="border-l-2 border-[var(--status-warning)] pl-3"
                            >
                              <div className="font-mono text-xs font-medium">{g.field}</div>
                              <p className="text-sm">{g.question}</p>
                              <p className="text-xs text-[var(--text-muted)]">
                                {g.why_it_matters}
                              </p>
                            </li>
                          ))}
                        </ul>
                      </div>

                      <div>
                        <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                          {activeUseCaseId === "generic"
                            ? "Suggested Next Steps"
                            : "Risk Flags"}
                        </h3>
                        {activeUseCaseId === "generic" ? (
                          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
                            {((output.suggested_next_steps as string[]) || []).map((step) => (
                              <li key={step}>{step}</li>
                            ))}
                          </ul>
                        ) : (
                          <ul className="mt-2 space-y-2.5">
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
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Tab 2: Follow-Up Drafts */}
                  <div
                    role="tabpanel"
                    aria-labelledby="tab-followups"
                    hidden={activeTab !== "followups"}
                    className="space-y-4 p-5"
                  >
                    {typeof output.whatsapp_follow_up === "string" &&
                      output.whatsapp_follow_up && (
                        <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                              WhatsApp Message
                            </h3>
                            <CopyButton
                              text={String(output.whatsapp_follow_up)}
                              label="Copy WhatsApp"
                              ariaLabel="Copy WhatsApp follow-up message"
                            />
                          </div>
                          <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
                            {String(output.whatsapp_follow_up)}
                          </pre>
                        </div>
                      )}

                    {typeof output.email_follow_up === "string" && output.email_follow_up && (
                      <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                        <div className="mb-2 flex items-center justify-between gap-2">
                          <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                            Email Follow-Up
                          </h3>
                          <CopyButton
                            text={`Subject: ${String(output.email_subject || "")}\n\n${String(
                              output.email_follow_up
                            )}`}
                            label="Copy Email"
                            ariaLabel="Copy email follow-up message"
                          />
                        </div>
                        {typeof output.email_subject === "string" && (
                          <p className="mb-2 font-mono text-xs text-[var(--text-muted)]">
                            Subject: {output.email_subject}
                          </p>
                        )}
                        <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
                          {String(output.email_follow_up)}
                        </pre>
                      </div>
                    )}

                    {typeof output.draft_action_message === "string" &&
                      output.draft_action_message && (
                        <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <h3 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                              Shareable Action Note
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
                </div>
              )}

              {/* Multi-Turn Conversational Follow-Up Bar */}
              {activeSession.status === "completed" && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void handleRefineSubmit(refineInput);
                  }}
                  className="panel flex items-center gap-2 p-2"
                >
                  <label htmlFor="refine-input" className="visually-hidden">
                    Speak or type a follow-up update
                  </label>
                  <input
                    id="refine-input"
                    type="text"
                    value={refineInput}
                    onChange={(e) => setRefineInput(e.target.value)}
                    disabled={isStreaming || voice.isRecording}
                    placeholder="Add a follow-up update (e.g. 'Builder shared RERA ID PRM/123 and 3L parking')..."
                    className="min-w-0 flex-1 bg-transparent px-2.5 py-1.5 text-sm focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => handleVoiceReply("refine")}
                    disabled={isStreaming}
                    aria-label={voice.isRecording ? "Stop follow-up voice" : "Speak follow-up"}
                    className={`tactile-press inline-flex items-center gap-1 rounded-sm border px-2.5 py-1.5 font-mono text-xs ${
                      voice.isRecording
                        ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-white"
                        : "border-[var(--border-subtle)] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{voice.isRecording ? "Stop" : "Speak"}</span>
                  </button>
                  <button
                    type="submit"
                    disabled={!refineInput.trim() || isStreaming}
                    className="tactile-press inline-flex items-center gap-1 rounded-sm bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Update</span>
                  </button>
                </form>
              )}
            </div>

            {/* Right Column: Rich Interactive Agent Trace Panel */}
            <div className="lg:col-span-5">
              <AgentTracePanel
                steps={agentSteps}
                isStreaming={isStreaming}
                routeReasoning={routeInfo?.reasoning}
              />
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
