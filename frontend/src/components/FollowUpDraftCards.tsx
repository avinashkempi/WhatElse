import { FileText, Mail, MessageCircle, Volume2 } from "lucide-react";
import { CopyButton } from "./CopyButton";

interface FollowUpDraftCardsProps {
  output: Record<string, unknown>;
  isSpeakingTTS: boolean;
  onSpeak: (text: string) => void;
}

export function FollowUpDraftCards({
  output,
  isSpeakingTTS,
  onSpeak,
}: FollowUpDraftCardsProps) {
  const whatsapp =
    typeof output.whatsapp_follow_up === "string" ? output.whatsapp_follow_up.trim() : "";
  const emailBody =
    typeof output.email_follow_up === "string" ? output.email_follow_up.trim() : "";
  const emailSubject =
    typeof output.email_subject === "string" ? output.email_subject.trim() : "";
  const actionNote =
    typeof output.draft_action_message === "string" ? output.draft_action_message.trim() : "";

  const hasAny = Boolean(whatsapp || emailBody || actionNote);

  if (!hasAny) {
    return (
      <div className="flex flex-col items-center justify-center rounded-sm border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-10 text-center">
        <svg
          width="48"
          height="48"
          viewBox="0 0 48 48"
          fill="none"
          aria-hidden="true"
          className="text-[var(--text-muted)]"
        >
          <rect
            x="6"
            y="10"
            width="36"
            height="28"
            rx="2"
            stroke="currentColor"
            strokeWidth="1.5"
          />
          <path d="M8 14L24 26L40 14" stroke="currentColor" strokeWidth="1.5" />
        </svg>
        <p className="mt-3 text-sm font-medium text-[var(--text-primary)]">
          No follow-up drafts generated yet
        </p>
        <p className="mt-1 max-w-sm text-xs text-[var(--text-muted)]">
          Add missing details or update your note to generate ready-to-send messages.
        </p>
      </div>
    );
  }

  return (
    <div className="grid gap-4">
      {whatsapp && (
        <article className="panel bg-[var(--bg-elevated)] p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]">
                <MessageCircle className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                  WhatsApp Message
                </h3>
                <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  Quick chat recap
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onSpeak(whatsapp)}
                disabled={isSpeakingTTS}
                className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-2.5 py-1 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Listen</span>
              </button>
              <CopyButton
                text={whatsapp}
                label="Copy"
                ariaLabel="Copy WhatsApp follow-up message"
              />
            </div>
          </div>

          <p className="mt-3.5 whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
            {whatsapp}
          </p>
        </article>
      )}

      {emailBody && (
        <article className="panel bg-[var(--bg-elevated)] p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]">
                <Mail className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                  Email Follow-Up
                </h3>
                <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  Structured written summary
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onSpeak(`${emailSubject ? `${emailSubject}. ` : ""}${emailBody}`)}
                disabled={isSpeakingTTS}
                className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-2.5 py-1 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Listen</span>
              </button>
              <CopyButton
                text={emailSubject ? `Subject: ${emailSubject}\n\n${emailBody}` : emailBody}
                label="Copy"
                ariaLabel="Copy email follow-up message"
              />
            </div>
          </div>

          {emailSubject && (
            <div className="mt-3 inline-flex max-w-full items-center gap-2 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs">
              <span className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                Subject
              </span>
              <span className="truncate font-medium text-[var(--text-primary)]">{emailSubject}</span>
            </div>
          )}

          <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
            {emailBody}
          </p>
        </article>
      )}

      {actionNote && (
        <article className="panel bg-[var(--bg-elevated)] p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]">
                <FileText className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                  Shareable Action Note
                </h3>
                <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  Ready to paste anywhere
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onSpeak(actionNote)}
                disabled={isSpeakingTTS}
                className="tactile-press inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-2.5 py-1 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Listen</span>
              </button>
              <CopyButton
                text={actionNote}
                label="Copy"
                ariaLabel="Copy shareable action summary"
              />
            </div>
          </div>

          <p className="mt-3.5 whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
            {actionNote}
          </p>
        </article>
      )}
    </div>
  );
}
