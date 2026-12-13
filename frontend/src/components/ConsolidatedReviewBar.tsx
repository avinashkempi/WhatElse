import { CheckCircle2, Mic, Send, Sparkles, Square, X } from "lucide-react";
import { GapAnswerItem } from "../api/client";

interface ConsolidatedReviewBarProps {
  stagedAnswers: GapAnswerItem[];
  extraNote: string;
  onChangeExtraNote: (val: string) => void;
  onRemoveStagedAnswer: (field: string) => void;
  onSubmitConsolidated: () => void;
  onSkip?: () => void;
  onToggleExtraRecord: () => void;
  isRecordingExtra: boolean;
  isTranscribingExtra: boolean;
  micBusyElsewhere: boolean;
  isStreaming: boolean;
  isInterruptMode?: boolean;
}

export function ConsolidatedReviewBar({
  stagedAnswers,
  extraNote,
  onChangeExtraNote,
  onRemoveStagedAnswer,
  onSubmitConsolidated,
  onSkip,
  onToggleExtraRecord,
  isRecordingExtra,
  isTranscribingExtra,
  micBusyElsewhere,
  isStreaming,
  isInterruptMode = false,
}: ConsolidatedReviewBarProps) {
  const hasAnything = stagedAnswers.length > 0 || Boolean(extraNote.trim());

  return (
    <section
      aria-label="Review and consolidate answers"
      className="panel border-[var(--border-strong)] bg-[var(--bg-surface)] p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[var(--text-primary)]" aria-hidden="true" />
          <h3 className="font-editorial text-xl tracking-tight text-[var(--text-primary)]">
            {stagedAnswers.length > 0 ? "Summary of Your Answers" : "Add Extra Details"}
          </h3>
        </div>
        {stagedAnswers.length > 0 && (
          <span className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-widest text-[var(--status-success)]">
            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            <span>Ready to consolidate</span>
          </span>
        )}
      </div>

      {stagedAnswers.length > 0 && (
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {stagedAnswers.map((item) => (
            <li
              key={item.field}
              className="flex items-start justify-between gap-2 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2"
            >
              <div className="min-w-0">
                <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  {item.field}
                </div>
                <p className="mt-0.5 text-xs leading-relaxed text-[var(--text-primary)]">
                  {item.answer}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onRemoveStagedAnswer(item.field)}
                disabled={isStreaming}
                aria-label={`Remove staged answer for ${item.field}`}
                className="shrink-0 rounded-sm p-1 text-[var(--text-muted)] hover:text-[var(--status-danger)] disabled:opacity-40"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-3 flex flex-col gap-2.5">
        <label htmlFor="consolidated-extra-note" className="visually-hidden">
          Optional extra note or voice update
        </label>
        <input
          id="consolidated-extra-note"
          type="text"
          value={extraNote}
          onChange={(e) => onChangeExtraNote(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              hasAnything &&
              !isStreaming &&
              !isRecordingExtra &&
              !isTranscribingExtra
            ) {
              e.preventDefault();
              onSubmitConsolidated();
            }
          }}
          disabled={isStreaming || isRecordingExtra || isTranscribingExtra}
          placeholder={
            stagedAnswers.length > 0
              ? "Add any other context before updating (optional)..."
              : "Record individual cards above, or add a quick overall update here..."
          }
          className="min-h-10 w-full min-w-0 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
        />

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onToggleExtraRecord}
              disabled={isStreaming || micBusyElsewhere || isTranscribingExtra}
              className={`tactile-press inline-flex min-h-9 items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-xs ${
                isRecordingExtra
                  ? "border-[var(--status-danger)] bg-[var(--status-danger)] text-[var(--status-danger-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:bg-[var(--bg-canvas)]"
              } disabled:opacity-40`}
            >
              {isRecordingExtra ? (
                <>
                  <Square className="h-3 w-3 fill-current" aria-hidden="true" />
                  <span>Stop</span>
                </>
              ) : isTranscribingExtra ? (
                <span>Transcribing...</span>
              ) : (
                <>
                  <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Record Note</span>
                </>
              )}
            </button>

            {isInterruptMode && onSkip && (
              <button
                type="button"
                disabled={isStreaming}
                onClick={onSkip}
                className="inline-flex min-h-9 items-center rounded-sm border border-[var(--border-subtle)] px-3 py-1.5 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                Skip for now
              </button>
            )}
          </div>

          <button
            type="button"
            disabled={!hasAnything || isStreaming || isRecordingExtra || isTranscribingExtra}
            onClick={onSubmitConsolidated}
            className="tactile-press inline-flex min-h-9 items-center gap-1.5 rounded-sm bg-[var(--accent)] px-4 py-1.5 text-xs font-semibold text-[var(--accent-fg)] hover:bg-[var(--accent-hover)] disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Review &amp; Update</span>
          </button>
        </div>
      </div>
    </section>
  );
}
