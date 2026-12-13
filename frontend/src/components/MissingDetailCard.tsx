import { useEffect, useId, useState } from "react";
import {
  Calendar,
  Check,
  FileText,
  HelpCircle,
  Keyboard,
  MapPin,
  Mic,
  Pencil,
  RefreshCw,
  ShieldCheck,
  Square,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { GapItem } from "../api/client";

interface MissingDetailCardProps {
  gap: GapItem;
  attachedAnswer: string;
  isRecordingThis: boolean;
  isTranscribingThis: boolean;
  micBusyElsewhere: boolean;
  disabled?: boolean;
  onToggleRecord: () => void;
  onChangeAnswer: (nextAnswer: string) => void;
  onClearAnswer: () => void;
}

function getFieldIcon(field: string) {
  const lower = field.toLowerCase();
  if (/(budget|price|cost|payment|fee|parking|sponsor|money|inr)/.test(lower)) return Wallet;
  if (/(time|date|deadline|possession|schedule|month|week)/.test(lower)) return Calendar;
  if (/(rera|legal|title|oc|approval|compliance|contract|scope|exclusion)/.test(lower))
    return ShieldCheck;
  if (/(revision|feedback|iteration)/.test(lower)) return RefreshCw;
  if (/(owner|team|stakeholder|client|people|vendor)/.test(lower)) return Users;
  if (/(location|area|address|venue|site)/.test(lower)) return MapPin;
  if (/(acceptance|criteria|done|handover)/.test(lower)) return FileText;
  return HelpCircle;
}

export function MissingDetailCard({
  gap,
  attachedAnswer,
  isRecordingThis,
  isTranscribingThis,
  micBusyElsewhere,
  disabled = false,
  onToggleRecord,
  onChangeAnswer,
  onClearAnswer,
}: MissingDetailCardProps) {
  const tooltipId = useId();


  const [whyOpen, setWhyOpen] = useState(false);
  const [editingText, setEditingText] = useState(false);
  const [draftText, setDraftText] = useState(attachedAnswer);

  useEffect(() => {
    setDraftText(attachedAnswer);
  }, [attachedAnswer]);

  const Icon = getFieldIcon(gap.field);
  const hasAnswer = Boolean(attachedAnswer.trim());
  const isCritical = gap.severity === "critical" || gap.severity === "high";

  const commitDraft = () => {
    const cleaned = draftText.trim();
    if (cleaned) {
      onChangeAnswer(cleaned);
    } else {
      onClearAnswer();
    }
    setEditingText(false);
  };

  return (
    <article
      onKeyDown={event => { if (event.key === "Escape") setWhyOpen(false); }}
      className={`panel relative flex flex-col justify-between p-4 transition-colors ${
        hasAnswer
          ? "border-[var(--status-success)] bg-[var(--bg-elevated)]"
          : isRecordingThis
            ? "border-[var(--status-danger)] bg-[var(--bg-elevated)]"
            : "bg-[var(--bg-elevated)]"
      }`}
    >
      <div>
        {/* Question and context */}
        <div className="flex items-start justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]">
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                {gap.field}
              </h3>
              <div className="flex items-center gap-1.5">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    hasAnswer
                      ? "bg-[var(--status-success)]"
                      : isCritical
                        ? "bg-[var(--status-warning)]"
                        : "bg-[var(--text-muted)]"
                  }`}
                  aria-hidden="true"
                />
                <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  {hasAnswer ? "Attached" : isCritical ? "Essential" : "Helpful"}
                </span>
              </div>
            </div>
          </div>

          {gap.why_it_matters && (
              <button
                type="button"
                aria-label={`Why ${gap.field} is needed`}
                aria-expanded={whyOpen}
                aria-controls={tooltipId}
                onClick={() => setWhyOpen((prev) => !prev)}
                className="tactile-press inline-flex min-h-8 shrink-0 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 font-mono text-[11px] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
              >
                Why?
              </button>

          )}
        </div>

        {/* Concise Question */}
        <p className="mt-3 text-sm leading-snug text-[var(--text-primary)]">{gap.question}</p>
        {gap.why_it_matters && (
          <p id={tooltipId} hidden={!whyOpen} className="mt-3 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-xs leading-relaxed text-[var(--text-muted)]">
            {gap.why_it_matters}
          </p>
        )}
      </div>

      {/* Attached Answer Preview OR Inline Typing OR Record/Type Actions */}
      <div className="mt-4">
        {editingText ? (
          <div className="space-y-2 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-surface)] p-2.5 focus-within:border-[var(--brand)]">
            <label htmlFor={`gap-input-${tooltipId}`} className="visually-hidden">
              Answer for {gap.field}
            </label>
            <textarea dir="auto"
              id={`gap-input-${tooltipId}`}
              rows={2}
              value={draftText}
              onChange={(e) => setDraftText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  setDraftText(attachedAnswer);
                  setEditingText(false);
                } else if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault();
                  commitDraft();
                }
              }}
              placeholder={`Add details for ${gap.field.toLowerCase()}...`}
              autoFocus
              className="w-full resize-none rounded-sm bg-transparent px-1 py-0.5 text-xs leading-relaxed text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
            />
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setDraftText(attachedAnswer);
                  setEditingText(false);
                }}
                className="inline-flex min-h-8 items-center rounded-sm px-2.5 py-1 font-mono text-[11px] text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={commitDraft}
                className="tactile-press inline-flex min-h-8 items-center gap-1 rounded-sm bg-[var(--accent)] px-3 py-1 font-mono text-[11px] text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
              >
                <Check className="h-3 w-3" aria-hidden="true" />
                <span>Attach</span>
              </button>
            </div>
          </div>
        ) : hasAnswer ? (
          <div className="rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5">
            <div className="flex items-start justify-between gap-2">
              <p className="text-xs leading-relaxed text-[var(--text-primary)]">
                {attachedAnswer}
              </p>
              <div className="flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  onClick={() => setEditingText(true)}
                  disabled={disabled || isRecordingThis || isTranscribingThis}
                  aria-label={`Edit ${gap.field} answer`}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-sm text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] disabled:opacity-40"
                >
                  <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={onClearAnswer}
                  disabled={disabled || isRecordingThis || isTranscribingThis}
                  aria-label={`Remove ${gap.field} answer`}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-sm text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--status-danger)] disabled:opacity-40"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
            <div className="mt-2 flex items-center justify-between border-t border-[var(--border-subtle)] pt-2">
              <span className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-wider text-[var(--status-success)]">
                <Check className="h-3 w-3" aria-hidden="true" />
                <span>Ready for review</span>
              </span>
              <button
                type="button"
                onClick={onToggleRecord}
                disabled={disabled || micBusyElsewhere || isTranscribingThis}
                className="inline-flex items-center gap-1 font-mono text-[11px] text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                {isRecordingThis ? (
                  <>
                    <Square className="h-3 w-3 fill-current text-[var(--status-danger)]" aria-hidden="true" />
                    <span className="text-[var(--status-danger)]">Stop</span>
                  </>
                ) : (
                  <>
                    <Mic className="h-3 w-3" aria-hidden="true" />
                    <span>Re-record</span>
                  </>
                )}
              </button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onToggleRecord}
              disabled={disabled || micBusyElsewhere || isTranscribingThis}
              className={`tactile-press inline-flex min-h-9 items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-xs ${
                isRecordingThis
                  ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-[var(--status-danger-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-canvas)]"
              } disabled:opacity-40`}
            >
              {isRecordingThis ? (
                <>
                  <span className="flex h-3 items-end gap-0.5" aria-hidden="true">
                    <span className="eq-bar h-2.5 w-0.5 bg-current" />
                    <span className="eq-bar h-3 w-0.5 bg-current" />
                    <span className="eq-bar h-2 w-0.5 bg-current" />
                  </span>
                  <Square className="h-3 w-3 fill-current" aria-hidden="true" />
                  <span>Stop</span>
                </>
              ) : isTranscribingThis ? (
                <span>Adding note...</span>
              ) : (
                <>
                  <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Record</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => setEditingText(true)}
              disabled={disabled || isRecordingThis || isTranscribingThis}
              className="tactile-press inline-flex min-h-9 items-center gap-1.5 rounded-sm border border-[var(--border-subtle)] px-3 py-1.5 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-40"
            >
              <Keyboard className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Type</span>
            </button>
          </div>
        )}
      </div>
    </article>
  );
}
