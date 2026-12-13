import { wording, workspaceLanguages, fieldName } from "../workspaceLanguage";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Compass,
  HardHat,
  History,
  Languages,
  Mic,
  Moon,
  Paperclip,
  Pencil,
  Plus,
  BriefcaseBusiness,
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
  Brief,
  presentBrief,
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
  listLanguages,
  Language,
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
import { LanguageControls, Translation } from "../components/LanguageControls";
import { useVoiceIntake, VoiceTranscription } from "../hooks/useVoiceIntake";

const DEMO_SAMPLES = {
  generic_kn: "ಮೈಸೂರಿನಲ್ಲಿ ಮುಂದಿನ ತಿಂಗಳು 30 ಜನರಿಗೆ ಛಾಯಾಗ್ರಹಣ ಕಾರ್ಯಾಗಾರ ನಡೆಸಬೇಕು. ಬಜೆಟ್ ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ, ಅರವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ.",
  freelancer:
    "Just got off a call with a D2C skincare founder. They want a Shopify storefront redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, budget around 90k INR, didn't lock revision limits yet.",
  real_estate:
    "ಮೈಸೂರಿನ ವಿಜಯನಗರದಲ್ಲಿ ಎರಡು ಬೆಡ್‌ರೂಮ್ ಮನೆ ಕಟ್ಟಿಸಬೇಕು. ಒಟ್ಟು ನಿರ್ಮಾಣ ವಿಸ್ತೀರ್ಣ 1200 ಚದರ ಅಡಿ. ಬಜೆಟ್ ನಲವತ್ತು ಲಕ್ಷ ರೂಪಾಯಿ. ಸಾಮಗ್ರಿಗಳ ಒಟ್ಟು ವೆಚ್ಚ ಇಪ್ಪತ್ತೈದು ಲಕ್ಷ ರೂಪಾಯಿ. ಕೂಲಿ ಹತ್ತು ಲಕ್ಷ ರೂಪಾಯಿ. ಎಂಟು ತಿಂಗಳಲ್ಲಿ ಮನೆ ಮುಗಿಸಬೇಕು.",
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
  const [languages, setLanguages] = useState<Language[]>([]);
  const [inputLanguage, setInputLanguage] = useState<string>(() =>
    workspaceLanguages.find(code => code === localStorage.getItem("whatelse-language")) ?? "kn-IN"
  );
  const [outputLanguage, setOutputLanguage] = useState("auto");
  const kn = inputLanguage === "kn-IN";
  const intake = wording(inputLanguage);
  const languageName = (code?: string) => languages.find(l => l.code === code)?.native || code;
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
  const context = activeSession?.language_context;
  const conversation = context?.conversation_language;
  const drafts = context?.output_language || conversation;
  const [compact, setCompact] = useState(true);
  const [preview, setPreview] = useState("");
  const [presenting, setPresenting] = useState(false);
  const run = useRef<AbortController | null>(null);
  const [seconds, setSeconds] = useState(0);
  const t = wording(conversation);
  const voice = useVoiceIntake(conversation || inputLanguage);
  const [isStreaming, setIsStreaming] = useState(false);
  useEffect(() => {
    if (!isStreaming) return;
    const start = Date.now();
    setSeconds(0);
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [isStreaming]);
  useEffect(() => () => run.current?.abort(), []);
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
    void listLanguages().then(rows => setLanguages(workspaceLanguages.flatMap(code => rows.filter(row => row.code === code)))).catch(() => setErrorBanner("Unable to load languages. Refresh to retry."));
  }, [refreshMetadata]);

  const clearStagedInputs = useCallback(() => {
    setStagedAnswers({});
    setExtraNote("");
  }, []);

  const attachStreamHandlers = useCallback(
    () => {
      const controller = new AbortController();
      run.current = controller;
      setPreview("");
      return {
      signal: controller.signal,
      onPreview: ({summary}: {summary: string}) => setPreview(summary),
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
        void listSessions().then(setRecentSessions).catch(() => {});
      },
      onComplete: ({ session }: { session: SessionRecord }) => {
        setActiveSession(session);
        setDraftTranscript(session.transcript);
        setInterruptData(null);
        setIsStreaming(false);
        clearStagedInputs();
        setActiveTab(session.structured_output._brief && !session.structured_output._clarification_complete ? "overview" : "followups");
        setLiveStatus("Your brief is ready.");
        void listSessions().then(setRecentSessions).catch(() => {});
      },
      onError: (detail: string) => {
        setErrorBanner(detail);
        setIsStreaming(false);
      },
    }; },
    [clearStagedInputs]
  );

  const runTranscriptPipeline = useCallback(
    async (
      transcriptText: string,
      overrideUseCase?: string,
      options?: { bypassCache?: boolean; speech?: VoiceTranscription; demo?: boolean }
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
        const created = await createSession(cleaned, overrideUseCase, {
          compact: compact && !options?.demo,
          requested_language: options?.demo ? "auto" : inputLanguage,
          output_language: options?.demo ? "auto" : outputLanguage,
          detected_language: options?.speech?.language,
          language_confidence: options?.speech?.confidence,
        });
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
    [attachStreamHandlers, clearStagedInputs, inputLanguage, outputLanguage, compact]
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

  const submitRecording = async (speech: VoiceTranscription) => {
    if (Array.from(speech.text).length > 20000) {
      setQuickInput(speech.text);
      setErrorBanner("Transcript exceeds 20,000 characters. Shorten it before submitting.");
      return;
    }
    await runTranscriptPipeline(speech.text, undefined, { speech, bypassCache: true });
  };

  const handleHeroMicToggle = async () => {
    if (voice.isRecording && recordingTarget?.kind === "hero") {
      setRecordingTarget(null);
      setTranscribingTarget({ kind: "hero" });
      const transcribed = await voice.stopRecording();
      setTranscribingTarget(null);
      if (transcribed?.text) {
        await submitRecording(transcribed);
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
      await submitRecording(transcribed);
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
      setRecentSessions(prev => prev.map(s => s.id === updated.id ? updated : s));
      setEditingTranscript(false);
      setInterruptData(null);
      setAgentSteps([]);
      setLiveStatus("Note saved.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to save note edit");
    }
  };

  const handleSpeakOutput = async (textToSpeak: string, language = drafts || "en-IN") => {
    if (!textToSpeak.trim() || isSpeakingTTS) return;
    setIsSpeakingTTS(true);
    let audioUrl: string | undefined;
    try {
      const audioBlob = await synthesizeSpeech(textToSpeak, language);
      const url = URL.createObjectURL(audioBlob);
      audioUrl = url;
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
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      if ("speechSynthesis" in window) {
        const utter = new SpeechSynthesisUtterance(textToSpeak);
        utter.lang = language;
        utter.onerror = () => setIsSpeakingTTS(false);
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
    setInterruptData(sess.status === "awaiting_input" ? {
      type: "clarification_needed", use_case_id: sess.use_case_id,
      completeness_score: sess.completeness_score, gaps: sess.missing_gaps,
      questions: sess.missing_gaps.map(g => g.question),
    } : null);
    clearStagedInputs();
    setTranscriptExpanded(false);
    setEditingTranscript(false);
    setActiveTab(sess.structured_output._brief ? "overview" : "followups");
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
  const building = Boolean(output.construction);
  const brief = output._brief as Brief | undefined;
  const changePresentation = async (language: string, format?: ReviewFormat) => {
    if (!activeSession || !brief || presenting || isStreaming) return;
    setPresenting(true);
    setErrorBanner(null);
    try {
      const updated = await presentBrief(activeSession.id, brief.version, language, format);
      setActiveSession(prev => prev?.id === updated.id ? updated : prev);
      setRecentSessions(prev => prev.map(s => s.id === updated.id ? updated : s));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Unable to update the brief.");
    } finally {
      setPresenting(false);
    }
  };
  const displayUpdate = (text: string) =>
    text.replace(/^([a-z_]+): /gm, (_, field: string) => fieldName(field, conversation) + " · ");
  const followUps = (output._follow_ups as string[] | undefined) || [];
  const activeUseCaseId = routeUseCaseId || activeSession?.use_case_id || "generic";
  const missingPillars = (output.missing_pillars as string[] | undefined) || [];
  const reviewed = Boolean(output._clarification_complete || followUps.length);
  const gapsList: GapItem[] = reviewed ? [] : activeSession?.missing_gaps ?? [];
  const incomplete = reviewed && (activeSession?.completeness_score ?? 0) < 100;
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
      <header className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              disabled={isStreaming || voice.isRecording || voice.isTranscribing}
              onClick={handleResetSession}
              className="tactile-press inline-flex min-h-10 items-center rounded-sm py-1 text-left"
            >
              <StudioMark />
            </button>
            <span className="hidden items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)] sm:inline-flex">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendReady ? "bg-[var(--status-success)]" : "bg-[var(--status-warning)]"
                }`}
                aria-hidden="true"
              />
              <span>{backendReady ? "Ready" : "Connecting"}</span>
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {activeSession && (
              <button
                type="button"
                aria-label="New brief"
                disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                onClick={handleResetSession}
                className="tactile-press inline-flex min-h-10 items-center gap-1.5 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3 py-1.5 font-mono text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface)] disabled:opacity-45"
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
              aria-label="History"
              aria-haspopup="dialog"
              disabled={isStreaming || voice.isRecording || voice.isTranscribing}
              className="tactile-press inline-flex min-h-10 items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 font-mono text-xs font-medium text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-surface)] disabled:opacity-45"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">History</span>
            </button>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
              className="tactile-press inline-flex h-10 w-10 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-surface)]"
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
          <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2 text-center font-mono text-xs text-[var(--text-primary)]">
            <span className="mr-2 inline-block h-1.5 w-1.5 rounded-full bg-[var(--status-warning)] align-middle" aria-hidden="true" />
            Starting workspace... the first request may take a moment.
          </div>
        )}
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        {/* Saved Sessions Drawer */}
        <dialog
          ref={historyDialog}
          {...({ closedby: "any" } as Record<string, string>)}
          className="history-drawer"
          aria-labelledby="history-title"
          onClick={(event) => {
            if ("closedBy" in HTMLDialogElement.prototype) return;
            const dialog = event.currentTarget;
            if (event.target !== dialog) return;
            const rect = dialog.getBoundingClientRect();
            const inDialog =
              rect.top <= event.clientY &&
              event.clientY <= rect.top + rect.height &&
              rect.left <= event.clientX &&
              event.clientX <= rect.left + rect.width;
            if (!inDialog) dialog.close();
          }}
        >
          <header>
            <h2 className="font-editorial" id="history-title">Saved briefs</h2>
            <button
              type="button"
              aria-label="Close history"
              onClick={() => historyDialog.current?.close()}
              className="tactile-press inline-flex h-10 w-10 items-center justify-center rounded-sm border border-[var(--border-subtle)] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
            >
              <X size={18} aria-hidden="true" />
            </button>
          </header>
          <div className="history-drawer-body">
            {historyError && (
              <p
                role="alert"
                className="mb-3 rounded-sm border border-[var(--status-danger)] bg-[var(--bg-surface)] px-3 py-2 text-xs text-[var(--status-danger)]"
              >
                {historyError}
              </p>
            )}
            {recentSessions.length === 0 ? (
              <p className="py-6 text-sm text-[var(--text-muted)]">No saved briefs yet.</p>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)]">
                {recentSessions.map((sess) => {
                  const ucTitle =
                    useCases.find((u) => u.id === sess.use_case_id)?.title || sess.use_case_id;
                  const decisions = Object.entries(sess.review_states ?? {});
                  return (
                    <li key={sess.id} className="flex items-start justify-between gap-3 py-4">
                      <button
                        type="button"
                        onClick={() => handleLoadSession(sess)}
                        className="min-w-0 flex-1 rounded-sm py-0.5 text-left"
                      >
                        <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                          <span>{ucTitle}</span>
                          {sess.updated_at && (
                            <time dateTime={sess.updated_at}>
                              {new Date(sess.updated_at).toLocaleDateString()}
                            </time>
                          )}
                        </div>
                        <p className="truncate text-sm text-[var(--text-primary)]">
                          {sess.language_context?.conversation_language && (
                            <strong>{languageName(sess.language_context.conversation_language)} · </strong>
                          )}
                          <bdi>{sess.transcript}</bdi>
                        </p>
                        {decisions.length > 0 && (
                          <div className="history-decisions">
                            {decisions.map(([format, state]) => (
                              <span key={format} data-state={state}>
                                {formatLabels[format as ReviewFormat]} · {stateLabels[state]}
                              </span>
                            ))}
                          </div>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteSession(sess.id)}
                        aria-label={`Delete brief ${sess.id}`}
                        className="tactile-press inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-sm text-[var(--text-muted)] hover:bg-[var(--bg-surface)] hover:text-[var(--status-danger)]"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </dialog>

        {/* Error Alert */}
        {combinedError && (
          <div
            role="alert"
            className="mb-5 flex items-center justify-between gap-3 rounded-sm border border-[var(--status-danger)] bg-[var(--bg-elevated)] px-4 py-2.5 text-sm text-[var(--status-danger)]"
          >
            <span className="min-w-0">{combinedError}</span>
            <button
              type="button"
              onClick={() => {
                setErrorBanner(null);
                voice.clearError();
              }}
              className="shrink-0 rounded-sm px-2.5 py-1 font-mono text-xs underline hover:bg-[var(--bg-surface)]"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Hero Voice Intake */}
        {!activeSession ? (
          <section className="intake step-enter">
            <h1 className="font-editorial">{inputLanguage === "hi-IN" ? <>खुलकर बोलें। <em>जानें क्या बाकी है।</em></> : kn ? <>ಮುಕ್ತವಾಗಿ ಮಾತನಾಡಿ. <em>ಏನು ಬಾಕಿ ಇದೆ ಎಂದು ತಿಳಿಯಿರಿ.</em></> : <>Speak freely. <em>Spot what’s missing.</em></>}</h1>
            <p className="intake-intro">{inputLanguage === "hi-IN" ? "बोलकर सारांश बनाएं, बाकी सवालों के जवाब दें और ग्राहक की मंज़ूरी लें।" : kn ? "ನಿಮ್ಮ ಮಾತುಗಳಿಂದ ಸಾರಾಂಶ ರಚಿಸಿ, ಉಳಿದ ಪ್ರಶ್ನೆಗಳನ್ನು ಗುರುತಿಸಿ ಮತ್ತು ಗ್ರಾಹಕರ ಅನುಮೋದನೆ ಪಡೆಯಿರಿ." : "Turn a voice note into a clear brief, catch open questions and get client approval."}</p>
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
                        ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-[var(--status-danger-fg)]"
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
                    <span>{intake("Tap to record", "ರೆಕಾರ್ಡ್ ಮಾಡಲು ಒತ್ತಿ", "रिकॉर्ड करने के लिए दबाएं")}</span>
                  )}
                </div>
              </div>

              <div className="intake-controls">
                <LanguageControls
                  languages={languages}
                  input={inputLanguage}
                  output={outputLanguage}
                  onInput={code => {
                    setInputLanguage(code);
                    setOutputLanguage("auto");
                    localStorage.setItem("whatelse-language", code);
                  }}
                  onOutput={setOutputLanguage}
                  disabled={voice.isRecording || voice.isTranscribing || isStreaming}
                />
                {["auto", ...workspaceLanguages].includes(inputLanguage) &&
                  ["auto", ...workspaceLanguages].includes(outputLanguage) && (
                    <div className="intake-quick-brief">
                      <label className="inline-flex min-h-8 cursor-pointer items-center gap-2 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)]">
                        <input
                          type="checkbox"
                          checked={compact}
                          disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                          onChange={(e) => setCompact(e.target.checked)}
                          className="h-4 w-4 rounded-sm"
                        />
                        <span>{intake("Quick brief · ಕನ್ನಡ / English / हिन्दी", "ತ್ವರಿತ ಸಾರಾಂಶ · ಕನ್ನಡ / English / हिन्दी", "त्वरित सारांश · ಕನ್ನಡ / English / हिन्दी")}</span>
                      </label>
                    </div>
                  )}
              </div>

              <form onSubmit={handleQuickSubmit} className="composer">
                <label htmlFor="quick-note-input" className="visually-hidden">
                  Or type or paste a spoken note
                </label>
                <input
                  id="quick-note-input" lang={inputLanguage}
                  type="text"
                  value={quickInput}
                  onChange={(e) => setQuickInput(e.target.value)}
                  dir="auto"
                  placeholder={intake("Or type or paste a note…", "ನಿಮ್ಮ ಟಿಪ್ಪಣಿ ಇಲ್ಲಿ ಬರೆಯಿರಿ…", "अपना नोट यहाँ लिखें…")}
                  disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                  className="min-w-0 flex-1 bg-transparent px-2 py-1.5 text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                />
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="audio/*"
                  onChange={handleFileUpload}
                  className="hidden"
                />
                <div className="flex shrink-0 items-center gap-2 max-[740px]:w-full max-[740px]:justify-between">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={isStreaming || voice.isTranscribing || voice.isRecording}
                    aria-label={intake("Upload audio clip", "ಆಡಿಯೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ", "ऑडियो अपलोड करें")}
                    className="tactile-press inline-flex min-h-10 items-center gap-1.5 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:bg-[var(--bg-surface)] disabled:opacity-45"
                  >
                    <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{intake("Upload audio", "ಆಡಿಯೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ", "ऑडियो अपलोड करें")}</span>
                  </button>
                  <button
                    type="submit"
                    disabled={!quickInput.trim() || isStreaming || voice.isRecording || voice.isTranscribing}
                    aria-label={intake("Analyze text note", "ವಿಶ್ಲೇಷಿಸಿ", "नोट का विश्लेषण करें")}
                    className="tactile-press inline-flex min-h-10 items-center gap-1.5 rounded-sm bg-[var(--accent)] px-4 py-1.5 text-xs font-semibold text-[var(--accent-fg)] hover:bg-[var(--accent-hover)] disabled:opacity-40"
                  >
                    <span>{intake("Analyze", "ವಿಶ್ಲೇಷಿಸಿ", "विश्लेषण करें")}</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </form>
            </div>
            <div className="example-heading">
              <h2>{demoLiveMode ? "Use cases · live examples (uses API credits)" : "Use cases · saved examples"}</h2>
              <button
                type="button"
                role="switch"
                aria-checked={demoLiveMode}
                disabled={isStreaming}
                onClick={() => setDemoLiveMode((prev) => !prev)}
                className="live-switch"
                title="Live mode processes examples again instead of using saved results"
              >
                <span>Live mode</span>
                <span className="live-switch-track" aria-hidden="true" />
              </button>
            </div>
            <div className="examples">
              {([
                ["freelancer", BriefcaseBusiness, "Freelancers", "Client project scopes, budgets & revision limits", true],
                ["real_estate", HardHat, "Contractors", "ಕನ್ನಡ · House plans, materials & labour", true],
                ["generic", Lightbulb, "General Notes", "Brainstorms, plans & open questions", false],
                ["generic_kn", Lightbulb, "ಕನ್ನಡ · Kannada", "Regional voice briefs & translation", false],
              ] as const).map(([id, Icon, title, description, featured]) => (
                <button
                  type="button"
                  key={id}
                  data-featured={featured ? "true" : undefined}
                  className="example tactile-press"
                  disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                  onClick={() => runTranscriptPipeline(DEMO_SAMPLES[id], undefined, { bypassCache: demoLiveMode, demo: !demoLiveMode })}
                >
                  <Icon size={22} strokeWidth={1.6} aria-hidden="true" />
                  <span className="min-w-0">
                    {featured && <span className="example-eyebrow">Core use case</span>}
                    <strong>{title}</strong>
                    <small>{description}</small>
                  </span>
                  <ArrowUpRight size={17} aria-hidden="true" />
                </button>
              ))}
            </div>
          </section>
        ) : (
          <div className="studio-layout step-enter" lang={conversation}>
            <div className="studio-heading">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <p className="eyebrow">{isStreaming ? "Working on your note" : interruptData ? "Quick check-in" : "Your workspace"}</p>
                {conversation && (
                  <p className="font-mono text-[11px] text-[var(--text-muted)]">
                    {t("Conversation", "ಸಂಭಾಷಣೆ", "बातचीत")} · {languageName(conversation)}
                    {drafts !== conversation && <> · {t("Drafts", "ಕರಡುಗಳು", "मसौदे")} · {languageName(drafts)}</>}
                  </p>
                )}
              </div>
              <h1 className="font-editorial">{activeUseCaseId === "freelancer" ? (t("Project brief", "ಯೋಜನೆಯ ವಿವರ", "परियोजना विवरण")) :
                building ? (t("House construction", "ಮನೆ ನಿರ್ಮಾಣ", "घर का निर्माण")) :
                activeUseCaseId === "real_estate" ? (t("Property visit", "ಆಸ್ತಿ ಭೇಟಿ", "संपत्ति का दौरा")) : (t("Idea brief", "ಯೋಜನೆಯ ಸಾರಾಂಶ", "विचार का सारांश"))}</h1>
            </div>
            <div className="studio-document">
              {brief && !isStreaming && (
                <div className="language-bar mb-3">
                  <span className="font-mono text-xs text-[var(--text-muted)]">
                    {t("Summary", "ಸಾರಾಂಶ", "सारांश")} · v{brief.version}
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    {workspaceLanguages.map((lang) => (
                      <button
                        key={lang}
                        type="button"
                        aria-pressed={drafts === lang}
                        className={drafts === lang ? "review-button compact primary" : "review-button compact"}
                        disabled={presenting || (drafts === lang && !output._translation_pending)}
                        onClick={() => void changePresentation(lang)}
                      >
                        {languageName(lang)}
                      </button>
                    ))}
                    {presenting && (
                      <span role="status" className="font-mono text-xs text-[var(--text-muted)]">
                        {t("Preparing…", "ಸಿದ್ಧಪಡಿಸಲಾಗುತ್ತಿದೆ…", "तैयार हो रहा है…")}
                      </span>
                    )}
                  </div>
                  {!!output._translation_pending && (
                    <p
                      role="alert"
                      className="w-full rounded-md border border-[var(--status-warning)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--status-warning)]"
                    >
                      {wording(drafts)("Translation unavailable. Retry by selecting the language.", "ಅನುವಾದ ಲಭ್ಯವಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಲು ಭಾಷೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ.", "अनुवाद उपलब्ध नहीं है। दोबारा कोशिश के लिए भाषा चुनें।")}
                    </p>
                  )}
                </div>
              )}
              {!brief && conversation && (
                <details className="disclosure-card mb-3">
                  <summary>
                    <span className="inline-flex items-center gap-2">
                      <Languages size={15} className="text-[var(--brand)]" aria-hidden="true" />
                      <span>{t("Change language", "ಭಾಷೆ ಬದಲಿಸಿ", "भाषा बदलें")}</span>
                    </span>
                    <ChevronDown size={15} className="disclosure-chevron" aria-hidden="true" />
                  </summary>
                  <div className="language-disclosure-body">
                    <p>Start a new brief with the original note. Your existing drafts and updates stay in history.</p>
                    <button
                      type="button"
                      disabled={isStreaming || voice.isRecording || voice.isTranscribing}
                      className="review-button compact"
                      onClick={() => {
                        setQuickInput(activeSession.transcript);
                        setInputLanguage(conversation);
                        setOutputLanguage(context?.match_output ? "auto" : drafts || "auto");
                        handleResetSession();
                      }}
                    >
                      Review note and languages
                    </button>
                  </div>
                </details>
              )}
              {isStreaming && (
                <div className="panel p-6" role="status">
                  <div className="relative mb-4 h-0.5 overflow-hidden rounded-full bg-[var(--border-subtle)]">
                    <div className="api-beam h-full w-2/5 rounded-full bg-[var(--brand)]" />
                  </div>
                  <h2 className="font-editorial text-3xl">{agentSteps.at(-1)?.title || t("Preparing your brief…","ಸಾರಾಂಶ ಸಿದ್ಧವಾಗುತ್ತಿದೆ…","सारांश तैयार हो रहा है…")}</h2>
                  <p lang={preview ? drafts : conversation} dir="auto" className="mt-3 text-sm leading-relaxed text-[var(--text-muted)]">
                    {preview || activeSession.transcript}
                  </p>
                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <span className="font-mono text-xs tabular-nums text-[var(--text-muted)]">
                      {formatDuration(seconds)}
                    </span>
                    <button
                      type="button"
                      className="review-button compact"
                      onClick={() => run.current?.abort(new Error("Analysis stopped. Your saved note is available."))}
                    >
                      {t("Stop analysis", "ನಿಲ್ಲಿಸಿ", "विश्लेषण रोकें")}
                    </button>
                  </div>
                </div>
              )}
              {!isStreaming && !interruptData && (activeSession.status !== "completed" || !Object.keys(output).length) && (
                <section className="panel grid gap-4 p-6">
                  <h2 className="font-editorial text-3xl">Your note is saved</h2>
                  <p lang={conversation} dir="auto" className="text-sm leading-relaxed text-[var(--text-muted)]">{activeSession.transcript}</p>
                  <div>
                    <button type="button" className="review-button primary" onClick={() => void retryAnalysis()}>
                      Analyze note
                    </button>
                  </div>
                </section>
              )}
              {/* Interrupt Clarification Flow (Unified Per-Gap Cards + Consolidated Review) */}
              {!isStreaming && interruptData && (
                <section className="space-y-4">
                  <div className="panel border-[var(--status-warning)] p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--status-warning)]">
                          {t("Quick Check-In", "ವಿವರಗಳ ಪರಿಶೀಲನೆ", "विवरण की जाँच")}
                        </p>
                        <h2 className="font-editorial mt-0.5 text-2xl">
                          {t("Record or attach missing details", "ಬಾಕಿ ಇರುವ ವಿವರಗಳನ್ನು ಸೇರಿಸಿ", "बाकी विवरण जोड़ें")}
                        </h2>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleSpeakOutput(interruptData.questions.join(" "), conversation)}
                        disabled={isSpeakingTTS}
                        className="tactile-press inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)]"
                      >
                        <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("Ask aloud", "ಪ್ರಶ್ನೆಗಳನ್ನು ಕೇಳಿ", "सवाल सुनें")}</span>
                      </button>
                    </div>
                    <p className="mt-1.5 text-xs text-[var(--text-muted)]">
                      {t("Answer what you know, then select Review & Update. Choose Why? for context.", "ತಿಳಿದಿರುವ ಉತ್ತರಗಳನ್ನು ಸೇರಿಸಿ, ನಂತರ ಪರಿಶೀಲಿಸಿ ಮತ್ತು ನವೀಕರಿಸಿ. ಕಾರಣ ತಿಳಿಯಲು ಏಕೆ? ಆಯ್ಕೆಮಾಡಿ.", "जो जानकारी है उसे जोड़ें और समीक्षा करके अपडेट करें। कारण के लिए क्यों? चुनें।")}
                    </p>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    {interruptGaps.map((g, idx) => (
                      <MissingDetailCard language={conversation}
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

                  <ConsolidatedReviewBar language={conversation}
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
                        { id: "followups", label: t("Drafts & approvals", "ಕರಡುಗಳು ಮತ್ತು ಅನುಮೋದನೆ", "मसौदे और मंज़ूरी") },
                        { id: "overview", label: t("Overview", "ಸಾರಾಂಶ", "सारांश") },
                        {
                          id: "gaps",
                          label: gapsList.length ? t("Open questions", "ಉಳಿದ ಪ್ರಶ್ನೆಗಳು", "बाकी सवाल")
                            : t("Update details", "ವಿವರಗಳನ್ನು ನವೀಕರಿಸಿ", "विवरण अपडेट करें"),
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
                          onClick={(e) => {
                            setActiveTab(tab.id);
                            e.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" });
                          }}
                          tabIndex={selected ? 0 : -1}
                          onKeyDown={(e) => {
                            let nextIdx = -1;
                            if (e.key === "ArrowRight") nextIdx = (tIdx + 1) % allTabs.length;
                            else if (e.key === "ArrowLeft") nextIdx = (tIdx - 1 + allTabs.length) % allTabs.length;
                            else if (e.key === "Home") nextIdx = 0;
                            else if (e.key === "End") nextIdx = allTabs.length - 1;
                            if (nextIdx === -1) return;
                            e.preventDefault();
                            const next = allTabs[nextIdx].id;
                            setActiveTab(next);
                            const el = document.getElementById("tab-" + next);
                            el?.focus();
                            el?.scrollIntoView({ block: "nearest", inline: "nearest" });
                          }}
                        >
                          <span>{tab.label}</span>
                          {"hasDot" in tab && tab.hasDot && (
                            <span
                              aria-hidden="true"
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
                    className="overview-body"
                  >
                    <div className="overview-summary-head">
                      <h2 className="font-editorial">
                        {activeUseCaseId === "freelancer"
                          ? t("Scope Summary", "ಕೆಲಸದ ಸಾರಾಂಶ", "काम का सारांश")
                          : activeUseCaseId === "real_estate"
                            ? building ? (t("Construction brief", "ನಿರ್ಮಾಣದ ವಿವರಗಳು", "निर्माण का विवरण")) : t("Site Visit Verdict", "ಭೇಟಿಯ ಸಾರಾಂಶ", "दौरे का सारांश")
                            : String(output.detected_category || t("Brief Summary", "ಸಾರಾಂಶ", "सारांश"))}
                      </h2>
                      <p lang={drafts} dir="auto" className="overview-summary-prose" style={building ? { whiteSpace: "pre-line" } : undefined}>
                        {String(output.summary || "")}
                      </p>
                      {!brief && drafts && !!output.summary && <Translation key={activeSession.id + String(output.summary)} text={String(output.summary)} source={drafts} />}
                      {typeof output.scorecard_verdict === "string" &&
                        output.scorecard_verdict && (
                          <div className="overview-verdict">
                            <Compass
                              className="mt-0.5 h-4 w-4 shrink-0"
                              aria-hidden="true"
                            />
                            <span>{output.scorecard_verdict}</span>
                          </div>
                        )}
                    </div>

                    {/* Visual Coverage & Domain Charts */}
                    {brief && (
                      <div className="flex flex-wrap gap-2">
                        <button type="button" className="review-button compact primary" onClick={() => setActiveTab("gaps")}>
                          {t("Add or correct details", "ವಿವರ ಸೇರಿಸಿ ಅಥವಾ ಬದಲಿಸಿ", "विवरण जोड़ें या सुधारें")}{gapsList.length > 0 && ` · ${gapsList.length}`}
                        </button>
                        <button type="button" className="review-button compact" onClick={() => setActiveTab("followups")}>
                          {t("Prepare a draft", "ಕರಡು ರಚಿಸಿ", "मसौदा बनाएं")}
                        </button>
                      </div>
                    )}
                    {brief && brief.version > 1 && (
                      <details className="disclosure-card">
                        <summary>
                          <span>{t("Change history", "ಬದಲಾವಣೆಗಳು", "बदलाव का इतिहास")}</span>
                          <ChevronDown size={15} className="disclosure-chevron" aria-hidden="true" />
                        </summary>
                        <div className="grid gap-3 text-sm">
                          {brief.history.map((turn, index) => (
                            <div key={index} className="space-y-1">
                              <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                                v{index + 1}
                              </div>
                              {conversation !== "en-IN" && followUps.length === brief.version - 1 ? (
                                <p dir="auto" className="whitespace-pre-line">
                                  {index === 0 ? activeSession.transcript : displayUpdate(followUps[index - 1])}
                                </p>
                              ) : Object.entries(turn).map(([key, item]) => (
                                <p key={key} className="text-xs leading-relaxed text-[var(--text-primary)]">
                                  <span className="font-medium capitalize">{key.replaceAll("_", " ")}</span>
                                  <span className="text-[var(--text-muted)]"> · {item.status} · </span>
                                  {item.value}
                                </p>
                              ))}
                            </div>
                          ))}
                        </div>
                      </details>
                    )}
                    <ReadinessVisual
                      language={conversation}
                      useCaseId={activeUseCaseId}
                      score={activeSession.completeness_score}
                      missingPillars={missingPillars}
                      output={output}
                    />

                    {/* Structured Highlights / Deliverables / Facts */}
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
                          <section key={title}>
                            <h3 className="overview-section-label">
                              {title}
                            </h3>
                            <ul className="overview-list-grid">
                              {(list as string[]).map((item) => (
                                <li
                                  key={item}
                                  className="overview-list-item"
                                >
                                  <span className="overview-list-dot" aria-hidden="true" />
                                  <span>{item}</span>
                                </li>
                              ))}
                            </ul>
                          </section>
                        )
                    )}

                    {/* Risk Flags as Clean Visual Cards */}
                    {Array.isArray(output.risk_flags) && output.risk_flags.length > 0 && (
                      <section>
                        <h3 className="overview-section-label">
                          Watch-Outs
                        </h3>
                        <div className="grid gap-2.5 sm:grid-cols-2">
                          {(output.risk_flags as RiskFlag[]).map((r, idx) => (
                            <article
                              key={`${r.title}-${idx}`}
                              data-severity={r.severity}
                              className="overview-risk-card"
                            >
                              <AlertTriangle
                                className={`mt-0.5 h-4 w-4 shrink-0 ${
                                  r.severity === "high"
                                    ? "text-[var(--status-danger)]"
                                    : "text-[var(--status-warning)]"
                                }`}
                                aria-hidden="true"
                              />
                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="text-[13px] font-semibold text-[var(--text-primary)]">
                                    {r.title}
                                  </span>
                                  <span className="overview-risk-badge">
                                    {r.severity}
                                  </span>
                                </div>
                                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-muted)]">
                                  {r.reason}
                                </p>
                              </div>
                            </article>
                          ))}
                        </div>
                      </section>
                    )}

                    {/* Quiet CTA Banner to {t("Missing Details", "ಬಾಕಿ ಇರುವ ವಿವರಗಳು", "बाकी विवरण")} Tab */}
                    {gapsList.length > 0 && (
                      <div className="overview-cta">
                        <div>
                          <p className="text-sm font-semibold text-[var(--text-primary)]">
                            A few details are still missing
                          </p>
                          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                            Record or attach answers in one consolidated update.
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => setActiveTab("gaps")}
                          className="tactile-press inline-flex min-h-9 items-center gap-1.5 rounded-md bg-[var(--accent)] px-3.5 py-2 text-xs font-semibold text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
                        >
                          <span>Fill {t("Missing Details", "ಬಾಕಿ ಇರುವ ವಿವರಗಳು", "बाकी विवरण")}</span>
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
                    className="space-y-5 p-4 sm:p-6"
                  >
                    {gapsList.length === 0 ? (
                      <div className="flex flex-col items-center justify-center rounded-sm border border-dashed border-[var(--border-subtle)] bg-[var(--bg-surface)] px-6 py-8 text-center">
                        <CheckCircle2
                          className="h-6 w-6 text-[var(--status-success)]"
                          aria-hidden="true"
                        />
                        <h2 className="font-editorial mt-2.5 text-2xl">
                          {incomplete
                            ? t("Review complete with the available details", "ಲಭ್ಯವಿರುವ ವಿವರಗಳ ಪರಿಶೀಲನೆ ಮುಗಿದಿದೆ", "उपलब्ध विवरणों की समीक्षा पूरी हुई")
                            : t("All key details are covered", "ಎಲ್ಲ ಪ್ರಮುಖ ವಿವರಗಳು ಲಭ್ಯವಿವೆ", "सभी ज़रूरी विवरण मिल गए हैं")}
                        </h2>
                        <p className="mt-1 max-w-md text-xs text-[var(--text-muted)]">
                          {t("You can still add a voice or text update below.", "ಕೆಳಗೆ ಇನ್ನಷ್ಟು ವಿವರಗಳನ್ನು ಬರೆಯಬಹುದು ಅಥವಾ ದಾಖಲಿಸಬಹುದು.", "आप नीचे और जानकारी लिख या रिकॉर्ड कर सकते हैं।")}
                        </p>
                      </div>
                    ) : (
                      <>
                        <div className="flex flex-wrap items-end justify-between gap-2">
                          <div>
                            <h2 className="font-editorial text-2xl">{t("Missing Details", "ಬಾಕಿ ಇರುವ ವಿವರಗಳು", "बाकी विवरण")}</h2>
                            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                              {t("Record or type your answers and update the brief in one go.", "ಉತ್ತರಗಳನ್ನು ಬರೆಯಿರಿ ಅಥವಾ ದಾಖಲಿಸಿ, ನಂತರ ಸಾರಾಂಶವನ್ನು ನವೀಕರಿಸಿ.", "अपने उत्तर लिखें या रिकॉर्ड करें और सारांश अपडेट करें।")}
                            </p>
                          </div>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-2">
                          {gapsList.map((g, idx) => (
                            <MissingDetailCard language={conversation}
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

                    <ConsolidatedReviewBar language={conversation}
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
                      onSkip={brief && gapsList.length ? handleSkipInterrupt : undefined}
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
                    {incomplete && (
                      <p className="px-4 pt-4 text-sm text-[var(--text-muted)] sm:px-6">
                        {t("Review complete. Check coverage in Overview or add details at any time.", "ಪರಿಶೀಲನೆ ಮುಗಿದಿದೆ. ಸಾರಾಂಶದಲ್ಲಿ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ ಅಥವಾ ಯಾವಾಗ ಬೇಕಾದರೂ ವಿವರ ಸೇರಿಸಿ.", "समीक्षा पूरी हुई। सारांश देखें या कभी भी विवरण जोड़ें।")}
                      </p>
                    )}
                    {brief && (
                      <div className="flex flex-wrap items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3 sm:px-6">
                        <span className="mr-1 font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          {t("Prepare", "ಕರಡು ರಚಿಸಿ", "तैयार करें")}
                        </span>
                        {(["whatsapp", "email", "note"] as const).map((format) => (
                          <button
                            key={format}
                            type="button"
                            className="review-button compact"
                            disabled={presenting}
                            onClick={() => void changePresentation(drafts || "en-IN", format)}
                          >
                            {formatLabels[format]}
                          </button>
                        ))}
                      </div>
                    )}
                    <FollowUpDraftCards
                      key={activeSession.id + (drafts || "")}
                      session={activeSession}
                      isSpeakingTTS={isSpeakingTTS}
                      onSpeak={(text) => void handleSpeakOutput(text)}
                    />
                  </div>
                </div>
              )}
            </div>

            <aside className="context-rail">
              {!isStreaming && !interruptData && activeSession.status === "completed" && Object.keys(output).length > 0 && (
                <section className="coverage">
                  <div className="flex items-center gap-3">
                    <ReadinessRing score={activeSession.completeness_score} size={44} />
                    <div>
                      <h2>{t("Brief coverage", "ವಿವರಗಳ ಸ್ಥಿತಿ", "विवरण की स्थिति")}</h2>
                      <p>{activeSession.completeness_score}% {t("complete", "ಪೂರ್ಣ", "पूरा")}</p>
                    </div>
                  </div>
                  {gapsList.length > 0 && activeTab !== "gaps" && (
                    <>
                      <p className="eyebrow">{t("Open question", "ಬಾಕಿ ಪ್ರಶ್ನೆ", "बाकी सवाल")}</p>
                      <p className="text-sm text-[var(--text-primary)]">
                        {(gapsList.find((g) => g.severity === "critical") ?? gapsList[0]).question}
                      </p>
                      <button
                        type="button"
                        className="text-link"
                        onClick={() => {
                          setActiveTab("gaps");
                          const tab = document.getElementById("tab-gaps");
                          tab?.focus();
                          tab?.scrollIntoView({ block: "start" });
                        }}
                      >
                        {t("Review details", "ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ", "विवरण देखें")} · {gapsList.length}
                        <ArrowRight size={15} aria-hidden="true" />
                      </button>
                    </>
                  )}
                </section>
              )}

              {/* Brief settings */}
              <div className="rail-card brief-context">
                <div className="flex items-center justify-between gap-3">
                  <label
                    htmlFor="switch-use-case"
                    className="shrink-0 font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]"
                  >
                    Focus
                  </label>
                  <select
                    id="switch-use-case"
                    value={activeUseCaseId}
                    disabled={isStreaming}
                    onChange={(e) => handleSwitchUseCase(e.target.value)}
                    className="studio-select min-w-0 flex-1 font-medium"
                  >
                    {(useCases.length > 0
                      ? useCases
                      : [
                          { id: "freelancer", title: "Freelancer Brief" },
                          { id: "real_estate", title: "Real Estate & Construction" },
                          { id: "generic", title: "Universal Gap Finder" },
                        ]
                    ).map((uc) => (
                      <option key={uc.id} value={uc.id}>
                        {uc.title}
                      </option>
                    ))}
                  </select>
                </div>

                {((typeof output._cache_hit === "string" && output._cache_hit) ||
                  (activeTab === "overview" && typeof output.summary === "string" && output.summary)) && (
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] pt-2.5">
                    {typeof output._cache_hit === "string" && output._cache_hit ? (
                      <span
                        title="Served from cache with 0 LLM tokens"
                        className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]"
                      >
                        {output._cache_hit === "demo" ? "Cached Demo" : "Cached"}
                      </span>
                    ) : (
                      <span />
                    )}
                    {activeTab === "overview" && typeof output.summary === "string" && output.summary && (
                      <button
                        type="button"
                        onClick={() => handleSpeakOutput(String(output.summary))}
                        disabled={isSpeakingTTS}
                        className="tactile-press inline-flex min-h-8 items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-40"
                      >
                        <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{isSpeakingTTS ? "Playing..." : "Listen to summary"}</span>
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* Compact Collapsible Note Strip */}
              <div className="rail-card note-block">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setTranscriptExpanded((v) => !v)}
                    aria-expanded={transcriptExpanded}
                    className="flex min-h-8 min-w-0 flex-1 items-center gap-2 text-left"
                  >
                    <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                      Your Note
                    </span>

                    {transcriptExpanded ? (
                      <ChevronUp className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="ml-auto h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" aria-hidden="true" />
                    )}
                  </button>

                  {!editingTranscript ? (
                    <button
                      type="button"
                      onClick={() => {
                        setTranscriptExpanded(true);
                        setEditingTranscript(true);
                      }}
                      className="inline-flex min-h-8 shrink-0 items-center gap-1 rounded-sm px-2 py-1 font-mono text-[11px] text-[var(--text-muted)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
                    >
                      <Pencil className="h-3 w-3" aria-hidden="true" />
                      <span>Edit</span>
                    </button>
                  ) : (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setDraftTranscript(activeSession.transcript);
                          setEditingTranscript(false);
                        }}
                        className="inline-flex min-h-8 items-center rounded-sm px-2 py-1 font-mono text-[11px] text-[var(--text-muted)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={handleSaveTranscriptEdit}
                        className="inline-flex min-h-8 items-center rounded-sm bg-[var(--accent)] px-2.5 py-1 font-mono text-[11px] font-medium text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
                      >
                        Save
                      </button>
                    </div>
                  )}
                </div>

                {(transcriptExpanded || editingTranscript) && (
                  <div className="mt-2.5 border-t border-[var(--border-subtle)] pt-2.5">
                    {editingTranscript ? (
                      <div>
                        <label htmlFor="edit-transcript-note" className="visually-hidden">
                          Edit your note
                        </label>
                        <textarea
                          id="edit-transcript-note"
                          dir="auto"
                          lang={conversation}
                          value={draftTranscript}
                          onChange={(e) => setDraftTranscript(e.target.value)}
                          rows={4}
                          className="w-full rounded-sm border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-2.5 text-sm leading-relaxed text-[var(--text-primary)]"
                        />
                      </div>
                    ) : (
                      <>
                        <p dir="auto" lang={conversation} className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
                          {activeSession.transcript}
                        </p>
                        {conversation && <Translation key={activeSession.id + activeSession.transcript} text={activeSession.transcript} source={conversation} />}
                      </>
                    )}

                    {followUps.length > 0 && (
                      <div className="mt-2.5 space-y-1 border-t border-[var(--border-subtle)] pt-2">
                        <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                          {t("Added updates", "ಸೇರಿಸಿದ ವಿವರಗಳು", "जोड़ी गई जानकारी")}
                        </span>
                        <ul className="space-y-1 text-xs text-[var(--text-muted)]">
                          {followUps.map((f, i) => (
                            <li key={`${f}-${i}`} className="whitespace-pre-line">
                              {conversation && <strong>{languageName(conversation)} · </strong>}
                              <bdi lang={conversation}>{displayUpdate(f)}</bdi>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <details className="trace" key={isStreaming ? "live" : "done"} open={isStreaming}>
                <summary>
                  <span>Analysis steps</span>
                  <ChevronDown size={16} aria-hidden="true" />
                </summary>
                <AgentTracePanel steps={agentSteps} isStreaming={isStreaming} isAwaitingInput={Boolean(interruptData)} />
              </details>
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
