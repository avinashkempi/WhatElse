import {
  Check,
  Compass,
  FileCheck2,
  Layers,
  MessageSquarePlus,
  SearchCheck,
  Sparkles,
} from "lucide-react";
import { AgentStepEvent } from "../api/client";

interface AgentTracePanelProps {
  steps: AgentStepEvent[];
  isStreaming: boolean;
  isAwaitingInput?: boolean;
}

interface NormalizedMilestone {
  key: string;
  stage: string;
  title: string;
  summary?: string;
  highlights: string[];
}

const LEGACY_STAGE_MAP: Record<string, { stage: string; title: string }> = {
  orchestrator: { stage: "route", title: "Understanding your note" },
  freelancer_extractor: { stage: "extract", title: "Capturing project details" },
  real_estate_extractor: { stage: "extract", title: "Capturing property details" },
  generic_fact_extractor: { stage: "extract", title: "Organizing key facts" },
  freelancer_gap_auditor: { stage: "audit", title: "Checking for missing details" },
  real_estate_auditor: { stage: "audit", title: "Checking legal & cost details" },
  generic_gap_finder: { stage: "audit", title: "Finding missing details" },
  clarify_gate: { stage: "clarify", title: "Clarification check" },
  freelancer_strategist: { stage: "draft", title: "Preparing summary & drafts" },
  real_estate_strategist: { stage: "draft", title: "Preparing verdict & drafts" },
};

const UPCOMING_JOURNEY = [
  { stage: "route", title: "Understanding your note" },
  { stage: "extract", title: "Capturing key details" },
  { stage: "audit", title: "Checking for missing details" },
  { stage: "draft", title: "Preparing summary & drafts" },
];

function getStageIcon(stage: string) {
  switch (stage) {
    case "route":
      return Compass;
    case "extract":
      return Layers;
    case "audit":
      return SearchCheck;
    case "clarify":
      return MessageSquarePlus;
    case "draft":
      return FileCheck2;
    default:
      return Sparkles;
  }
}

function normalizeStep(step: AgentStepEvent, idx: number): NormalizedMilestone {
  const legacy = step.agent ? LEGACY_STAGE_MAP[step.agent] : undefined;
  const stage = step.stage || legacy?.stage || "progress";
  const title = step.title || legacy?.title || step.label || "Reviewing details";
  const highlights = Array.isArray(step.highlights) ? step.highlights.slice(0, 3) : [];
  const rawSummary = (step.summary || "").trim();
  const safeSummary =
    rawSummary && !/\b(groq|gemini|llama|gpt|ms|pgvector|schema)\b/i.test(rawSummary)
      ? rawSummary
      : undefined;

  return {
    key: step.event_id || `${stage}-${idx}`,
    stage,
    title,
    summary: safeSummary,
    highlights,
  };
}

export function AgentTracePanel({
  steps,
  isStreaming,
  isAwaitingInput = false,
}: AgentTracePanelProps) {
  const milestones = steps.map(normalizeStep);
  const completedStages = new Set(milestones.map((m) => m.stage));

  // Show remaining upcoming stages calmly while streaming (or awaiting input)
  const upcomingStages =
    isStreaming || isAwaitingInput
      ? UPCOMING_JOURNEY.filter((u) => !completedStages.has(u.stage))
      : [];

  return (
    <section
      aria-label="Briefing progress"
      className="panel flex flex-col overflow-hidden bg-[var(--bg-elevated)]"
    >
      {/* Calm Header */}
      <div className="border-b border-[var(--border-subtle)] px-4 py-3.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-3.5 w-3.5 text-[var(--text-muted)]" aria-hidden="true" />
            <h2 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
              {isStreaming
                ? "Preparing Brief"
                : isAwaitingInput
                  ? "Waiting For Details"
                  : "Briefing Journey"}
            </h2>
          </div>

          {isStreaming ? (
            <span className="inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-[var(--text-primary)]">
              <span className="h-1.5 w-1.5 rounded-full bg-[var(--status-success)]" />
              <span>Live</span>
            </span>
          ) : isAwaitingInput ? (
            <span className="inline-flex items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-[var(--status-warning)]">
              <span className="h-1.5 w-1.5 rounded-full bg-[var(--status-warning)]" />
              <span>Paused</span>
            </span>
          ) : milestones.length > 0 ? (
            <span className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-wider text-[var(--status-success)]">
              <Check className="h-3 w-3" aria-hidden="true" />
              <span>Ready</span>
            </span>
          ) : null}
        </div>

        {isStreaming && (
          <div className="relative mt-3 h-0.5 overflow-hidden rounded-full bg-[var(--border-subtle)]">
            <div className="api-beam h-full w-2/5 rounded-full bg-[var(--accent)]" />
          </div>
        )}
      </div>

      {/* Connected Vertical Milestone Timeline */}
      <div className="p-4 sm:p-5">
        {milestones.length === 0 && !isStreaming ? (
          <div className="flex flex-col items-center justify-center rounded-sm border border-dashed border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-8 text-center">
            <Compass className="h-5 w-5 text-[var(--text-muted)]" aria-hidden="true" />
            <p className="mt-2.5 text-xs font-medium text-[var(--text-primary)]">
              Step-by-step progress appears here
            </p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Record a voice note or pick a sample to watch your brief take shape.
            </p>
          </div>
        ) : (
          <ol className="relative space-y-4">
            {milestones.map((item, idx) => {
              const Icon = getStageIcon(item.stage);
              const isLastCompleted =
                idx === milestones.length - 1 && upcomingStages.length === 0 && !isStreaming;
              const hasLineBelow = !isLastCompleted;

              return (
                <li key={item.key} className="step-enter relative flex gap-3.5">
                  {/* Rail Node & Connector Line */}
                  <div className="relative flex flex-col items-center">
                    <span className="relative z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)]">
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    </span>
                    {hasLineBelow && (
                      <span
                        aria-hidden="true"
                        className="mt-1.5 w-px flex-1 bg-[var(--border-subtle)]"
                      />
                    )}
                  </div>

                  {/* Clean Card Content */}
                  <div className="min-w-0 flex-1 pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-medium text-[var(--text-primary)]">
                        {item.title}
                      </h3>
                      <Check
                        className="h-3.5 w-3.5 shrink-0 text-[var(--status-success)]"
                        aria-hidden="true"
                      />
                    </div>

                    {item.summary && (
                      <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">
                        {item.summary}
                      </p>
                    )}

                    {item.highlights.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {item.highlights.map((chip) => (
                          <span
                            key={chip}
                            className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 text-[11px] text-[var(--text-primary)]"
                          >
                            {chip}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </li>
              );
            })}

            {/* Active / Upcoming Stages while Streaming or Awaiting Input */}
            {upcomingStages.map((upcoming, uIdx) => {
              const Icon = getStageIcon(upcoming.stage);
              const isCurrent = isStreaming && uIdx === 0;
              const isLast = uIdx === upcomingStages.length - 1;

              return (
                <li key={upcoming.stage} className="relative flex gap-3.5">
                  <div className="relative flex flex-col items-center">
                    {isCurrent && (
                      <span
                        aria-hidden="true"
                        className="rail-pulse absolute h-7 w-7 rounded-full border border-[var(--accent)]"
                      />
                    )}
                    <span
                      className={`relative z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border ${
                        isCurrent
                          ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                          : "border-dashed border-[var(--border-strong)] bg-[var(--bg-canvas)] text-[var(--text-muted)] opacity-60"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    </span>
                    {!isLast && (
                      <span
                        aria-hidden="true"
                        className="mt-1.5 w-px flex-1 border-l border-dashed border-[var(--border-subtle)]"
                      />
                    )}
                  </div>

                  <div className="min-w-0 flex-1 pt-1">
                    <p
                      className={`text-xs font-medium ${
                        isCurrent
                          ? "text-[var(--text-primary)]"
                          : "text-[var(--text-muted)] opacity-65"
                      }`}
                    >
                      {upcoming.title}
                    </p>
                    {isCurrent && (
                      <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                        In progress...
                      </p>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}
