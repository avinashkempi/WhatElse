import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Compass,
  History,
  Layers,
  Mic,
  Moon,
  Paperclip,
  Pencil,
  Plus,
  BriefcaseBusiness,
  House,
  Lightbulb,
  ArrowUpRight,
  Square,
  Sun,
  Trash2,
  X,
  Volume2,
} from "lucide-react";
import {
  AgentStepEvent,
  GapAnswerItem,
  GapItem,
  InterruptPayload,
  RiskFlag,
  SessionRecord,
  UseCaseMeta,
  checkHealth,
  createSession,
  deleteSession,
  listSessions,
  formatLabels,
  stateLabels,
  ReviewFormat,
  listUseCases,
  streamAgentEndpoint,
  synthesizeSpeech,
  updateSession,
} from "../api/client";
import { StudioMark, Waveform } from "../components/StudioMark";
import { AgentTracePanel } from "../components/AgentTracePanel";
import { ConsolidatedReviewBar } from "../components/ConsolidatedReviewBar";
import { FollowUpDraftCards } from "../components/FollowUpDraftCards";
import { MissingDetailCard } from "../components/MissingDetailCard";
import { ReadinessRing, ReadinessVisual } from "../components/ReadinessVisual";
import { useVoiceIntake } from "../hooks/useVoiceIntake";

const DEMO_SAMPLES = {
  freelancer:
    "Just got off a call with a D2C skincare founder. They want a Shopify storefront redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, budget around 90k INR, didn't lock revision limits yet.",
  real_estate:
    "Visited a 3 BHK apartment in Whitefield today, 1,450 sq ft carpet area, builder asking 1.35 Cr. Great natural light and walking distance to metro, but they haven't shared the RERA ID or car parking cost yet.",
  generic:
    "Thinking about running a weekend AI builders meetup in Indiranagar next month with 40 seats, lightning demos, and coffee sponsors, but haven't locked venue or pricing.",
};

type WorkspaceTab = "overview" | "gaps" | "followups";
type VoiceTarget = { kind: "hero" } | { kind: "gap"; field: string } | { kind: "extra" } | null;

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
  const historyDialog = useRef<HTMLDialogElement>(null);
  const [historyError, setHistoryError] = useState("");

  const [quickInput, setQuickInput] = useState("");
  const [activeSession, setActiveSession] = useState<SessionRecord | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [agentSteps, setAgentSteps] = useState<AgentStepEvent[]>([]);
  const [routeUseCaseId, setRouteUseCaseId] = useState<string | null>(null);
  const [interruptData, setInterruptData] = useState<InterruptPayload | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("overview");

  // Per-gap staged audio/text answers & optional consolidated note
  const [stagedAnswers, setStagedAnswers] = useState<Record<string, string>>({});
  const [extraNote, setExtraNote] = useState("");
  const [recordingTarget, setRecordingTarget] = useState<VoiceTarget>(null);
  const [transcribingTarget, setTranscribingTarget] = useState<VoiceTarget>(null);

  const [transcriptExpanded, setTranscriptExpanded] = useState(false);
  const [editingTranscript, setEditingTranscript] = useState(false);
  const [draftTranscript, setDraftTranscript] = useState("");
  const [isSpeakingTTS, setIsSpeakingTTS] = useState(false);
  const [demoLiveMode, setDemoLiveMode] = useState(false);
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

  const clearStagedInputs = useCallback(() => {
    setStagedAnswers({});
    setExtraNote("");
  }, []);

  const attachStreamHandlers = useCallback(
    () => ({
      onRoute: (data: { use_case_id: string }) => {
        setRouteUseCaseId(data.use_case_id);
        setLiveStatus(`Organized as ${data.use_case_id}`);
      },
      onAgentStep: (evt: AgentStepEvent) => {
        setAgentSteps((prev) => [...prev, evt]);
        setLiveStatus(evt.title || evt.label || "Updating progress");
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
        clearStagedInputs();
        setLiveStatus("Additional details needed before finalizing.");
      },
      onComplete: ({ session }: { session: SessionRecord }) => {
        setActiveSession(session);
        setDraftTranscript(session.transcript);
        setInterruptData(null);
        setIsStreaming(false);
        clearStagedInputs();
        setActiveTab("followups");
        setLiveStatus("Your brief is ready.");
        void listSessions().then(setRecentSessions).catch(() => {});
      },
      onError: (detail: string) => {
        setErrorBanner(detail);
        setIsStreaming(false);
      },
    }),
    [clearStagedInputs]
  );

  const runTranscriptPipeline = useCallback(
    async (
      transcriptText: string,
      overrideUseCase?: string,
      options?: { bypassCache?: boolean }
    ) => {
      const cleaned = transcriptText.trim();
      if (!cleaned) return;

      setErrorBanner(null);
      setInterruptData(null);
      setAgentSteps([]);
      setRouteUseCaseId(null);
      clearStagedInputs();
      setActiveTab("overview");
      setTranscriptExpanded(false);
      setEditingTranscript(false);
      setIsStreaming(true);
      setLiveStatus("Starting your brief...");

      try {
        const created = await createSession(cleaned, overrideUseCase);
        setActiveSession(created);
        setQuickInput("");
        window.scrollTo(0, 0);
        setDraftTranscript(created.transcript);

        const params = new URLSearchParams();
        if (overrideUseCase) params.set("override_use_case", overrideUseCase);
        if (options?.bypassCache) params.set("use_cache", "false");
        const query = params.toString() ? `?${params.toString()}` : "";
        await streamAgentEndpoint(
          `/api/sessions/${created.id}/stream${query}`,
          undefined,
          attachStreamHandlers(),
          options
        );
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "Failed to prepare your brief");
        setIsStreaming(false);
      }
    },
    [attachStreamHandlers, clearStagedInputs]
  );

  const retryAnalysis = async () => {
    if (!activeSession || isStreaming) return;
    setErrorBanner(null);
    setIsStreaming(true);
    setAgentSteps([]);
    try {
      await streamAgentEndpoint(
        `/api/sessions/${activeSession.id}/stream`, undefined, attachStreamHandlers()
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Unable to analyze note.");
      setIsStreaming(false);
    }
  };

  const handleHeroMicToggle = async () => {
    if (voice.isRecording && recordingTarget?.kind === "hero") {
      setRecordingTarget(null);
      setTranscribingTarget({ kind: "hero" });
      const transcribed = await voice.stopRecording();
      setTranscribingTarget(null);
      if (transcribed?.text) {
        await runTranscriptPipeline(transcribed.text);
      }
      return;
    }
    if (voice.isRecording) return;
    setRecordingTarget({ kind: "hero" });
    await voice.startRecording();
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setTranscribingTarget({ kind: "hero" });
    const transcribed = await voice.transcribeFile(file);
    setTranscribingTarget(null);
    if (transcribed?.text) {
      await runTranscriptPipeline(transcribed.text);
    }
  };

  const handleQuickSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickInput.trim() || isStreaming) return;
    const text = quickInput;
    await runTranscriptPipeline(text);
  };

  const handleToggleGapRecord = async (field: string) => {
    if (voice.isRecording && recordingTarget?.kind === "gap" && recordingTarget.field === field) {
      setRecordingTarget(null);
      setTranscribingTarget({ kind: "gap", field });
      const res = await voice.stopRecording();
      setTranscribingTarget(null);
      if (res?.text) {
        setStagedAnswers((prev) => ({
          ...prev,
          [field]: res.text.trim(),
        }));
        setLiveStatus(`Attached voice note for ${field}. Review and update when ready.`);
      }
      return;
    }
    if (voice.isRecording || voice.isTranscribing) return;
    setRecordingTarget({ kind: "gap", field });
    await voice.startRecording();
  };

  const handleToggleExtraRecord = async () => {
    if (voice.isRecording && recordingTarget?.kind === "extra") {
      setRecordingTarget(null);
      setTranscribingTarget({ kind: "extra" });
      const res = await voice.stopRecording();
      setTranscribingTarget(null);
      if (res?.text) {
        setExtraNote((prev) => (prev.trim() ? `${prev.trim()} ${res.text.trim()}` : res.text.trim()));
        setLiveStatus("Added voice note to your update summary.");
      }
      return;
    }
    if (voice.isRecording || voice.isTranscribing) return;
    setRecordingTarget({ kind: "extra" });
    await voice.startRecording();
  };

  const buildStagedList = (gapList: GapItem[]): GapAnswerItem[] => {
    const entries: GapAnswerItem[] = [];
    for (const [field, answer] of Object.entries(stagedAnswers)) {
      const cleaned = answer.trim();
      if (!cleaned) continue;
      const match = gapList.find((g) => g.field === field);
      entries.push({
        field,
        question: match?.question || "",
        answer: cleaned,
      });
    }
    return entries;
  };

  const handleConsolidatedSubmit = async (gapList: GapItem[], mode: "resume" | "refine") => {
    if (!activeSession || isStreaming) return;
    const answers = buildStagedList(gapList);
    const cleanedExtra = extraNote.trim();
    if (answers.length === 0 && !cleanedExtra) return;

    setErrorBanner(null);
    setAgentSteps([]);
    setIsStreaming(true);
    setLiveStatus("Consolidating your answers and updating the brief...");

    try {
      if (mode === "resume") {
        await streamAgentEndpoint(
          `/api/sessions/${activeSession.id}/resume`,
          {
            answer: cleanedExtra,
            answers,
          },
          attachStreamHandlers()
        );
      } else {
        await streamAgentEndpoint(
          `/api/sessions/${activeSession.id}/refine`,
          {
            follow_up: cleanedExtra,
            answers,
          },
          attachStreamHandlers()
        );
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to update brief");
      setIsStreaming(false);
    }
  };

  const handleSkipInterrupt = async () => {
    if (!activeSession || isStreaming) return;
    setErrorBanner(null);
    setIsStreaming(true);
    setLiveStatus("Finalizing brief with available details...");
    try {
      await streamAgentEndpoint(
        `/api/sessions/${activeSession.id}/resume`,
        { answer: "skip", answers: [] },
        attachStreamHandlers()
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to skip");
      setIsStreaming(false);
    }
  };

  const handleSwitchUseCase = async (newUseCaseId: string) => {
    if (!activeSession || isStreaming || newUseCaseId === activeSession.use_case_id) return;
    setErrorBanner(null);
    setInterruptData(null);
    setAgentSteps([]);
    clearStagedInputs();
    setIsStreaming(true);
    setLiveStatus(`Switching view to ${newUseCaseId}...`);
    try {
      await streamAgentEndpoint(
        `/api/sessions/${activeSession.id}/switch-use-case`,
        { use_case_id: newUseCaseId },
        attachStreamHandlers()
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to switch focus area");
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
      setLiveStatus("Note saved.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to save note edit");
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
    setRouteUseCaseId(sess.use_case_id);
    const savedTrace = (sess.structured_output?._agent_trace || []) as AgentStepEvent[];
    setAgentSteps(savedTrace);
    setInterruptData(null);
    clearStagedInputs();
    setTranscriptExpanded(false);
    setEditingTranscript(false);
    setActiveTab("followups");
    historyDialog.current?.close();
    window.scrollTo(0, 0);
  };

  const handleDeleteSession = async (id: string) => {
    try {
      if (!window.confirm("Delete this brief, all its versions and review links?")) return;
      await deleteSession(id);
      setRecentSessions((prev) => prev.filter((s) => s.id !== id));
      if (activeSession?.id === id) setActiveSession(null);
    } catch {
      setHistoryError("Unable to delete this brief. Try again.");
    }
  };

  const handleResetSession = () => {
    setActiveSession(null);
    setAgentSteps([]);
    setRouteUseCaseId(null);
    setInterruptData(null);
    setErrorBanner(null);
    clearStagedInputs();
    setTranscriptExpanded(false);
    setEditingTranscript(false);
    setActiveTab("overview");
  };

  const output = (activeSession?.structured_output || {}) as Record<string, unknown>;
  const followUps = (output._follow_ups as string[] | undefined) || [];
  const activeUseCaseId = routeUseCaseId || activeSession?.use_case_id || "generic";
  const missingPillars = (output.missing_pillars as string[] | undefined) || [];
  const gapsList: GapItem[] =
    (output.gaps as GapItem[] | undefined) || activeSession?.missing_gaps || [];
  const interruptGaps: GapItem[] = interruptData
    ? interruptData.gaps?.length
      ? interruptData.gaps
      : interruptData.questions.map((q, idx) => ({
          field: `Detail ${idx + 1}`,
          question: q,
          severity: "critical",
          why_it_matters: "Clarifying this helps produce an accurate summary and follow-up.",
        }))
    : [];

  const activeGapsForStaging = interruptData ? interruptGaps : gapsList;
  const stagedAnswersList = buildStagedList(activeGapsForStaging);
  const combinedError = errorBanner || voice.error;

  const isHeroRecording = voice.isRecording && recordingTarget?.kind === "hero";
  const isHeroTranscribing = voice.isTranscribing && transcribingTarget?.kind === "hero";

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <div className="visually-hidden" aria-live="polite">
        {liveStatus}
      </div>

      {/* Compact Top Navigation */}
      <header className="app-bar border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              disabled={isStreaming || voice.isRecording || voice.isTranscribing}
              onClick={handleResetSession}
              className="font-editorial text-2xl tracking-tight"
            >
              <StudioMark />
            </button>
            <span className="hidden items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] px-2 py-0.5 font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)] sm:inline-flex">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendReady ? "bg-[var(--status-success)]" : "bg-[var(--status-warning)]"
                }`}
              />
              <span>{backendReady ? "Ready" : "Connecting"}</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            {activeSession && (
              <button
                type="button"
                aria-label="New brief"
                disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                onClick={handleResetSession}
                className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:bg-[var(--bg-surface)]"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="new-brief-label">New brief</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setHistoryError("");
                historyDialog.current?.showModal();
                void listSessions().then(setRecentSessions).catch(() => setHistoryError("Unable to refresh history."));
              }}
              aria-label="History" aria-haspopup="dialog" disabled={isStreaming || voice.isRecording || voice.isTranscribing}
              className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)]"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">History</span>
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
            Starting workspace... the first request may take a moment.
          </div>
        )}
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        {/* Saved Sessions Drawer */}
        <dialog ref={historyDialog} className="history-drawer" aria-labelledby="history-title"
          onClick={event => {
            if (event.target === event.currentTarget && event.clientX < event.currentTarget.getBoundingClientRect().left) {
              event.currentTarget.close();
            }
          }}>
            <header>
              <h2 className="font-editorial" id="history-title">Saved briefs</h2>
              <button type="button" aria-label="Close history" onClick={() => historyDialog.current?.close()}>
                <X size={20} />
              </button>
            </header>
            {historyError && <p role="alert">{historyError}</p>}
            {recentSessions.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No saved briefs yet.</p>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)]">
                {recentSessions.map((sess) => {
                  const ucTitle =
                    useCases.find((u) => u.id === sess.use_case_id)?.title || sess.use_case_id;
                  const decisions = Object.entries(sess.review_states ?? {});
                  return (
                    <li key={sess.id} className="flex items-center justify-between gap-3 py-2.5">
                      <button
                        type="button"
                        onClick={() => handleLoadSession(sess)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                          <span>{ucTitle}</span>
                          {sess.updated_at && <time dateTime={sess.updated_at}>{new Date(sess.updated_at).toLocaleDateString()}</time>}
                        </div>
                        <p className="mt-0.5 truncate text-sm text-[var(--text-primary)]">
                          {sess.transcript}
                        </p>
                        {decisions.length > 0 && <div className="history-decisions">
                          {decisions.map(([format, state]) => (
                            <span key={format} data-state={state}>{formatLabels[format as ReviewFormat]} · {stateLabels[state]}</span>
                          ))}
                        </div>}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteSession(sess.id)}
                        aria-label={`Delete brief ${sess.id}`}
                        className="p-1.5 text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
        </dialog>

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

        {/* Hero Voice Intake */}
        {!activeSession ? (
          <section className="intake step-enter">
            <h1 className="font-editorial">Speak freely. <em>Spot what’s missing.</em></h1>
            <p className="intake-intro">Turn a voice note into a clear brief, catch open questions and get client approval.</p>
            <div className="panel recorder">
              <div className="studio-grid capture">
                <div className="mic-stage">
                  <Waveform recording={isHeroRecording} />
                {isHeroRecording && (
                  <span
                    aria-hidden="true"
                    className="mic-pulse-ring absolute h-24 w-24 rounded-full border border-[var(--status-danger)]"
                  />
                )}
                <button
                  type="button"
                  onClick={handleHeroMicToggle}
                  disabled={voice.isTranscribing || isStreaming}
                  aria-label={isHeroRecording ? "Stop recording" : "Tap to speak"}
                  className={`record-button tactile-press relative flex h-24 w-24 items-center justify-center rounded-full border transition-colors ${
                    isHeroRecording
                      ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-white"
                      : "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
                  } disabled:opacity-50`}
                >
                  {isHeroRecording ? (
                    <Square className="h-8 w-8 fill-current" aria-hidden="true" />
                  ) : (
                    <Mic className="h-9 w-9" aria-hidden="true" />
                  )}
                </button>
              </div>

              <div className="capture-label" role="status">
                {isHeroRecording ? (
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
                ) : isHeroTranscribing ? (
                  <span>Listening and transcribing...</span>
                ) : (
                  <span>Tap to record</span>
                )}
              </div>

              </div>
              <form onSubmit={handleQuickSubmit} className="composer">
                <label htmlFor="quick-note-input" className="visually-hidden">
                  Or type or paste a spoken note
                </label>
                <input
                  id="quick-note-input"
                  type="text"
                  value={quickInput}
                  onChange={(e) => setQuickInput(e.target.value)}
                  placeholder="Or type or paste a note…"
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
                  disabled={isStreaming || voice.isTranscribing || voice.isRecording}
                  aria-label="Upload audio clip"
                  className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                >
                  <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Upload audio</span>
                </button>
                <button
                  type="submit"
                  disabled={!quickInput.trim() || isStreaming || voice.isRecording || voice.isTranscribing}
                  aria-label="Analyze text note"
                  className="tactile-press inline-flex items-center gap-1 rounded-sm bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] hover:bg-[var(--accent-hover)] disabled:opacity-40"
                >
                  <span>Analyze</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </form>
            </div>
            <div className="example-heading">
              <h2>Try an example</h2>
              <button type="button" role="switch" aria-checked={demoLiveMode} disabled={isStreaming}
                onClick={() => setDemoLiveMode(prev => !prev)}
                title="Live mode processes examples again instead of using saved results">
                Live mode <span aria-hidden="true" />
              </button>
            </div>
            <div className="examples">
              {([
                ["freelancer", BriefcaseBusiness, "Freelancer Brief", "Shopify redesign"],
                ["real_estate", House, "Real Estate Visit", "Whitefield apartment"],
                ["generic", Lightbulb, "Generic Idea", "Weekend meetup"],
              ] as const).map(([id, Icon, title, example]) => (
                <button type="button" key={id} className="example tactile-press"
                  disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                  onClick={() => runTranscriptPipeline(DEMO_SAMPLES[id], undefined, { bypassCache: demoLiveMode })}>
                  <Icon size={23} strokeWidth={1.55} aria-hidden="true" />
                  <span><strong>{example}</strong><small>{title}</small></span>
                  <ArrowUpRight size={17} aria-hidden="true" />
                </button>
              ))}
            </div>
          </section>
        ) : (
          <div className="studio-layout step-enter">
            <div className="studio-heading">
              <p className="eyebrow">{isStreaming ? "Working on your note" : interruptData ? "Quick check-in" : "Your workspace"}</p>
              <h1 className="font-editorial">{activeUseCaseId === "freelancer" ? "Project brief" :
                activeUseCaseId === "real_estate" ? "Property visit" : "Idea brief"}</h1>
            </div>
            <div className="studio-document">
              {isStreaming && <div className="panel p-6" role="status">
                <h2 className="font-editorial text-3xl">{agentSteps.at(-1)?.title || "Preparing your brief…"}</h2>
                <p className="mt-3 text-sm text-ink-muted">{activeSession.transcript}</p>
              </div>}
              {!isStreaming && !interruptData && (activeSession.status !== "completed" || !Object.keys(output).length) && (
                <section className="panel grid gap-4 p-6">
                  <h2 className="font-editorial text-3xl">Your note is saved</h2>
                  <p>{activeSession.transcript}</p>
                  <button className="review-button primary" onClick={() => void retryAnalysis()}>Analyze note</button>
                </section>
              )}
              {/* Interrupt Clarification Flow (Unified Per-Gap Cards + Consolidated Review) */}
              {!isStreaming && interruptData && (
                <section className="space-y-4">
                  <div className="panel border-[var(--status-warning)] p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--status-warning)]">
                          Quick Check-In
                        </p>
                        <h2 className="font-editorial mt-0.5 text-2xl">
                          Record or attach missing details
                        </h2>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleSpeakOutput(interruptData.questions.join(" "))}
                        disabled={isSpeakingTTS}
                        className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)]"
                      >
                        <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Ask aloud</span>
                      </button>
                    </div>
                    <p className="mt-1.5 text-xs text-[var(--text-muted)]">
                      Answer what you know, then select Review &amp; Update. Choose Why? for context.
                    </p>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    {interruptGaps.map((g, idx) => (
                      <MissingDetailCard
                        key={`${g.field}-${idx}`}
                        gap={g}
                        attachedAnswer={stagedAnswers[g.field] || ""}
                        isRecordingThis={
                          voice.isRecording &&
                          recordingTarget?.kind === "gap" &&
                          recordingTarget.field === g.field
                        }
                        isTranscribingThis={
                          voice.isTranscribing &&
                          transcribingTarget?.kind === "gap" &&
                          transcribingTarget.field === g.field
                        }
                        micBusyElsewhere={
                          (voice.isRecording &&
                            !(recordingTarget?.kind === "gap" && recordingTarget.field === g.field)) ||
                          voice.isTranscribing
                        }
                        disabled={isStreaming}
                        onToggleRecord={() => void handleToggleGapRecord(g.field)}
                        onChangeAnswer={(next) =>
                          setStagedAnswers((prev) => ({ ...prev, [g.field]: next }))
                        }
                        onClearAnswer={() =>
                          setStagedAnswers((prev) => {
                            const copy = { ...prev };
                            delete copy[g.field];
                            return copy;
                          })
                        }
                      />
                    ))}
                  </div>

                  <ConsolidatedReviewBar
                    stagedAnswers={stagedAnswersList}
                    extraNote={extraNote}
                    onChangeExtraNote={setExtraNote}
                    onRemoveStagedAnswer={(field) =>
                      setStagedAnswers((prev) => {
                        const copy = { ...prev };
                        delete copy[field];
                        return copy;
                      })
                    }
                    onSubmitConsolidated={() => void handleConsolidatedSubmit(interruptGaps, "resume")}
                    onSkip={() => void handleSkipInterrupt()}
                    onToggleExtraRecord={() => void handleToggleExtraRecord()}
                    isRecordingExtra={voice.isRecording && recordingTarget?.kind === "extra"}
                    isTranscribingExtra={
                      voice.isTranscribing && transcribingTarget?.kind === "extra"
                    }
                    micBusyElsewhere={
                      (voice.isRecording && recordingTarget?.kind !== "extra") ||
                      voice.isTranscribing
                    }
                    isStreaming={isStreaming}
                    isInterruptMode
                  />
                </section>
              )}

              {/* Completed Output with 3 Focused Tabs */}
              {!isStreaming && activeSession.status === "completed" && Object.keys(output).length > 0 && (
                <div className="panel">
                  <div
                    role="tablist"
                    aria-label="Brief sections"
                    className="brief-tabs"
                  >
                    {(
                      [
                        { id: "followups", label: "Drafts & approvals" },
                        { id: "overview", label: "Overview" },
                        {
                          id: "gaps",
                          label: "Open questions",
                          hasDot: gapsList.length > 0,
                        },
                      ] as const
                    ).map((tab, tIdx, allTabs) => {
                      const selected = activeTab === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          role="tab"
                          id={`tab-${tab.id}`}
                          aria-selected={selected}
                          onClick={() => setActiveTab(tab.id)}
                          tabIndex={selected ? 0 : -1}
                          onKeyDown={(e) => {
                            const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
                            if (!delta) return;
                            e.preventDefault();
                            const next = allTabs[(tIdx + delta + allTabs.length) % allTabs.length].id;
                            setActiveTab(next);
                            document.getElementById("tab-" + next)?.focus();
                          }}
                          className={`relative inline-flex items-center gap-2 px-3 py-3 font-mono text-xs transition-colors ${
                            selected
                              ? "border-b-2 border-[var(--accent)] font-semibold text-[var(--text-primary)]"
                              : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          <span>{tab.label}</span>
                          {"hasDot" in tab && tab.hasDot && (
                            <span
                              aria-label="Items need attention"
                              className="h-1.5 w-1.5 rounded-full bg-[var(--status-warning)]"
                            />
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {/* TAB 1: OVERVIEW (Visuals + Cards, Minimal Text) */}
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
                            : String(output.detected_category || "Brief Summary")}
                      </h2>
                      <p className="mt-2 text-sm leading-relaxed text-[var(--text-primary)]">
                        {String(output.summary || "")}
                      </p>
                      {typeof output.scorecard_verdict === "string" &&
                        output.scorecard_verdict && (
                          <div className="mt-3 flex items-start gap-2 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-xs leading-relaxed text-[var(--text-primary)]">
                            <Compass
                              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
                              aria-hidden="true"
                            />
                            <span>{output.scorecard_verdict}</span>
                          </div>
                        )}
                    </div>

                    {/* Visual Coverage & Domain Charts */}
                    <ReadinessVisual
                      useCaseId={activeUseCaseId}
                      score={activeSession.completeness_score}
                      missingPillars={missingPillars}
                      output={output}
                    />

                    {/* Structured Highlights / Deliverables / Facts as Icon Cards */}
                    {(
                      [
                        ["Deliverables", output.deliverables],
                        ["Visit Highlights", output.highlights],
                        ["Observed Issues", output.stated_issues],
                        ["Key Facts", output.key_facts],
                        ["Assumptions Noted", output.assumptions_detected],
                        ["Suggested Next Steps", output.suggested_next_steps],
                      ] as const
                    ).map(
                      ([title, list]) =>
                        Array.isArray(list) &&
                        list.length > 0 && (
                          <div key={title}>
                            <h3 className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                              {title}
                            </h3>
                            <div className="mt-2 grid gap-2 sm:grid-cols-2">
                              {(list as string[]).map((item) => (
                                <div
                                  key={item}
                                  className="flex items-start gap-2 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs leading-relaxed text-[var(--text-primary)]"
                                >
                                  <Layers
                                    className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
                                    aria-hidden="true"
                                  />
                                  <span>{item}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )
                    )}

                    {/* Risk Flags as Clean Visual Cards */}
                    {Array.isArray(output.risk_flags) && output.risk_flags.length > 0 && (
                      <div>
                        <h3 className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          Watch-Outs
                        </h3>
                        <div className="mt-2 grid gap-2.5 sm:grid-cols-2">
                          {(output.risk_flags as RiskFlag[]).map((r, idx) => (
                            <article
                              key={`${r.title}-${idx}`}
                              className="flex items-start gap-2.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3"
                            >
                              <AlertTriangle
                                className={`mt-0.5 h-4 w-4 shrink-0 ${
                                  r.severity === "high"
                                    ? "text-[var(--status-danger)]"
                                    : "text-[var(--status-warning)]"
                                }`}
                                aria-hidden="true"
                              />
                              <div className="min-w-0">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="text-xs font-semibold text-[var(--text-primary)]">
                                    {r.title}
                                  </span>
                                  <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                                    {r.severity}
                                  </span>
                                </div>
                                <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">
                                  {r.reason}
                                </p>
                              </div>
                            </article>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Quiet CTA Banner to Missing Details Tab */}
                    {gapsList.length > 0 && (
                      <div className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 py-3">
                        <div>
                          <p className="text-sm font-medium text-[var(--text-primary)]">
                            A few details are still missing
                          </p>
                          <p className="text-xs text-[var(--text-muted)]">
                            Record or attach answers in one consolidated update.
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => setActiveTab("gaps")}
                          className="tactile-press inline-flex items-center gap-1.5 rounded-sm bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
                        >
                          <span>Fill Missing Details</span>
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    )}
                  </div>

                  {/* TAB 2: MISSING DETAILS (Per-Gap Audio Recording + Consolidated Update) */}
                  <div
                    role="tabpanel"
                    aria-labelledby="tab-gaps"
                    hidden={activeTab !== "gaps"}
                    className="space-y-5 p-5"
                  >
                    {gapsList.length === 0 ? (
                      <div className="flex flex-col items-center justify-center rounded-sm border border-dashed border-[var(--border-subtle)] bg-[var(--bg-surface)] px-6 py-8 text-center">
                        <CheckCircle2
                          className="h-6 w-6 text-[var(--status-success)]"
                          aria-hidden="true"
                        />
                        <h2 className="font-editorial mt-2.5 text-2xl">
                          All key details are covered
                        </h2>
                        <p className="mt-1 max-w-md text-xs text-[var(--text-muted)]">
                          Nothing critical is missing right now. You can still attach an extra
                          voice or text update below to refine your summary and drafts.
                        </p>
                      </div>
                    ) : (
                      <>
                        <div className="flex flex-wrap items-end justify-between gap-2">
                          <div>
                            <h2 className="font-editorial text-2xl">Missing Details</h2>
                            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                              Record or type your answers and update the brief in one go.
                            </p>
                          </div>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-2">
                          {gapsList.map((g, idx) => (
                            <MissingDetailCard
                              key={`${g.field}-${idx}`}
                              gap={g}
                              attachedAnswer={stagedAnswers[g.field] || ""}
                              isRecordingThis={
                                voice.isRecording &&
                                recordingTarget?.kind === "gap" &&
                                recordingTarget.field === g.field
                              }
                              isTranscribingThis={
                                voice.isTranscribing &&
                                transcribingTarget?.kind === "gap" &&
                                transcribingTarget.field === g.field
                              }
                              micBusyElsewhere={
                                (voice.isRecording &&
                                  !(
                                    recordingTarget?.kind === "gap" &&
                                    recordingTarget.field === g.field
                                  )) ||
                                voice.isTranscribing
                              }
                              disabled={isStreaming}
                              onToggleRecord={() => void handleToggleGapRecord(g.field)}
                              onChangeAnswer={(next) =>
                                setStagedAnswers((prev) => ({ ...prev, [g.field]: next }))
                              }
                              onClearAnswer={() =>
                                setStagedAnswers((prev) => {
                                  const copy = { ...prev };
                                  delete copy[g.field];
                                  return copy;
                                })
                              }
                            />
                          ))}
                        </div>
                      </>
                    )}

                    <ConsolidatedReviewBar
                      stagedAnswers={stagedAnswersList}
                      extraNote={extraNote}
                      onChangeExtraNote={setExtraNote}
                      onRemoveStagedAnswer={(field) =>
                        setStagedAnswers((prev) => {
                          const copy = { ...prev };
                          delete copy[field];
                          return copy;
                        })
                      }
                      onSubmitConsolidated={() => void handleConsolidatedSubmit(gapsList, "refine")}
                      onToggleExtraRecord={() => void handleToggleExtraRecord()}
                      isRecordingExtra={voice.isRecording && recordingTarget?.kind === "extra"}
                      isTranscribingExtra={
                        voice.isTranscribing && transcribingTarget?.kind === "extra"
                      }
                      micBusyElsewhere={
                        (voice.isRecording && recordingTarget?.kind !== "extra") ||
                        voice.isTranscribing
                      }
                      isStreaming={isStreaming}
                    />
                  </div>

                  {/* TAB 3: FOLLOW-UP DRAFTS */}
                  <div
                    role="tabpanel"
                    aria-labelledby="tab-followups"
                    hidden={activeTab !== "followups"}
                    className="draft-panel"
                  >
                    <FollowUpDraftCards
                      key={activeSession.id}
                      session={activeSession}
                      isSpeakingTTS={isSpeakingTTS}
                      onSpeak={(text) => void handleSpeakOutput(text)}
                    />
                  </div>
                </div>
              )}
            </div>

            <aside className="context-rail">
              {!isStreaming && !interruptData && activeSession.status === "completed" && Object.keys(output).length > 0 && <section className="coverage">
                <div className="flex items-center gap-3">
                  <ReadinessRing score={activeSession.completeness_score} size={44} />
                  <div><h2>Brief coverage</h2><p>{activeSession.completeness_score}% complete</p></div>
                </div>
                {gapsList.length > 0 && activeTab !== "gaps" && <>
                  <p className="eyebrow">Open question</p>
                  <p>{(gapsList.find(g => g.severity === "critical") ?? gapsList[0]).question}</p>
                  <button className="text-link" onClick={() => {
                    setActiveTab("gaps");
                    const tab = document.getElementById("tab-gaps");
                    tab?.focus();
                    tab?.scrollIntoView({ block: "start" });
                  }}>Review {gapsList.length} {gapsList.length === 1 ? "detail" : "details"} <ArrowRight size={15} /></button>
                </>}
              </section>}
              {/* Brief settings */}
              <div className="brief-context">
                <div className="flex flex-wrap items-center gap-2.5">

                  <div className="flex items-center gap-2">
                    <label
                      htmlFor="switch-use-case"
                      className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]"
                    >
                      Focus
                    </label>
                    <select
                      id="switch-use-case"
                      value={activeUseCaseId}
                      disabled={isStreaming}
                      onChange={(e) => handleSwitchUseCase(e.target.value)}
                      className="rounded-sm border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 py-1 font-sans text-xs font-medium text-[var(--text-primary)]"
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
                </div>

                <div className="flex items-center gap-2">
                  {typeof output._cache_hit === "string" && output._cache_hit && (
                    <span
                      title="Served from cache with 0 LLM tokens"
                      className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]"
                    >
                      {output._cache_hit === "demo" ? "Cached Demo" : "Cached"}
                    </span>
                  )}
                  {activeTab === "overview" && typeof output.summary === "string" && output.summary && (
                    <button
                      type="button"
                      onClick={() => handleSpeakOutput(String(output.summary))}
                      disabled={isSpeakingTTS}
                      className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-40"
                    >
                      <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{isSpeakingTTS ? "Playing..." : "Listen to summary"}</span>
                    </button>
                  )}
                </div>
              </div>

              {/* Compact Collapsible Note Strip */}
              <div className="note-block">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setTranscriptExpanded((v) => !v)}
                    aria-expanded={transcriptExpanded}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  >
                    <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                      Your Note
                    </span>

                    {transcriptExpanded ? (
                      <ChevronUp className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                    ) : (
                      <ChevronDown className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                    )}
                  </button>

                  {!editingTranscript ? (
                    <button
                      type="button"
                      onClick={() => {
                        setTranscriptExpanded(true);
                        setEditingTranscript(true);
                      }}
                      className="inline-flex shrink-0 items-center gap-1 font-mono text-[11px] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      <Pencil className="h-3 w-3" aria-hidden="true" />
                      <span>Edit</span>
                    </button>
                  ) : (
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setDraftTranscript(activeSession.transcript);
                          setEditingTranscript(false);
                        }}
                        className="font-mono text-[11px] text-[var(--text-muted)]"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={handleSaveTranscriptEdit}
                        className="rounded-sm bg-[var(--accent)] px-2 py-0.5 font-mono text-[11px] text-[var(--accent-fg)]"
                      >
                        Save
                      </button>
                    </div>
                  )}
                </div>

                {(transcriptExpanded || editingTranscript) && (
                  <div className="mt-2.5 border-t border-[var(--border-subtle)] pt-2.5">
                    {editingTranscript ? (
                      <textarea
                        value={draftTranscript}
                        onChange={(e) => setDraftTranscript(e.target.value)}
                        rows={3}
                        className="w-full rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-2 text-sm text-[var(--text-primary)]"
                      />
                    ) : (
                      <p className="text-sm leading-relaxed text-[var(--text-primary)]">
                        {activeSession.transcript}
                      </p>
                    )}

                    {followUps.length > 0 && (
                      <div className="mt-2.5 space-y-1 border-t border-[var(--border-subtle)] pt-2">
                        <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          Added updates
                        </span>
                        <ul className="space-y-1 text-xs text-[var(--text-muted)]">
                          {followUps.map((f, i) => (
                            <li key={`${f}-${i}`} className="whitespace-pre-line">
                              + {f}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </div>


              <details className="trace" key={isStreaming ? "live" : "done"} open={isStreaming}>
                <summary>Analysis steps <ChevronDown size={16} /></summary>
                <AgentTracePanel steps={agentSteps} isStreaming={isStreaming} isAwaitingInput={Boolean(interruptData)} />
              </details>
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
