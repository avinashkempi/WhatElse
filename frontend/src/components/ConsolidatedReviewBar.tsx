import { fieldName, wording } from "../workspaceLanguage";
import { CheckCircle2, Mic, Send, Sparkles, Square, X } from "lucide-react";
import { GapAnswerItem } from "../api/client";

interface ConsolidatedReviewBarProps {
  language?: string;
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
}

export function ConsolidatedReviewBar({
  language,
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
}: ConsolidatedReviewBarProps) {
  const t = wording(language);
  const hasAnything = stagedAnswers.length > 0 || Boolean(extraNote.trim());

  return (
    <section
      lang={language}
      aria-label={t("Review and consolidate answers", "ಉತ್ತರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ", "उत्तर की समीक्षा करें")}
      className="panel border-[var(--border-strong)] bg-[var(--bg-surface)] p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[var(--text-primary)]" aria-hidden="true" />
          <h3 className="font-editorial text-xl tracking-tight text-[var(--text-primary)]">
            {stagedAnswers.length > 0 ? t("Summary of Your Answers", "ನಿಮ್ಮ ಉತ್ತರಗಳು", "आपके उत्तर") : t("Add Extra Details", "ಹೆಚ್ಚುವರಿ ವಿವರಗಳನ್ನು ಸೇರಿಸಿ", "अतिरिक्त जानकारी जोड़ें")}
          </h3>
        </div>
        {stagedAnswers.length > 0 && (
          <span className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-widest text-[var(--status-success)]">
            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            <span>{t("Ready to consolidate", "ಪರಿಶೀಲನೆಗೆ ಸಿದ್ಧ", "समीक्षा के लिए तैयार")}</span>
          </span>
        )}
      </div>

      {stagedAnswers.length > 0 && (
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {stagedAnswers.map((item) => (
            <li
              key={fieldName(item.field, language)}
              className="flex items-start justify-between gap-2 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2"
            >
              <div className="min-w-0">
                <div className="font-mono text-[10px] uppercase tracking-widest text-[var(--text-muted)]">
                  {fieldName(item.field, language)}
                </div>
                <p className="mt-0.5 text-xs leading-relaxed text-[var(--text-primary)]">
                  {item.answer}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onRemoveStagedAnswer(item.field)}
                disabled={isStreaming}
                aria-label={`Remove staged answer for ${fieldName(item.field, language)}`}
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
          {t("Optional extra note or voice update", "ಹೆಚ್ಚುವರಿ ವಿವರ ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ", "अतिरिक्त जानकारी या आवाज़ रिकॉर्ड करें")}
        </label>
        <input
          id="consolidated-extra-note"
          type="text"
          value={extraNote}
          onChange={(e) => onChangeExtraNote(e.target.value)}
          onKeyDown={(e) => {
            if (
              !e.nativeEvent.isComposing && e.key === "Enter" &&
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
              ? t("Add any other context before updating (optional)...", "ಇತರ ಮಾಹಿತಿ ಸೇರಿಸಿ…", "अन्य जानकारी जोड़ें…")
              : t("Record individual cards above, or add a quick overall update here...", "ಹೆಚ್ಚುವರಿ ವಿವರಗಳನ್ನು ಇಲ್ಲಿ ಬರೆಯಿರಿ ಅಥವಾ ದಾಖಲಿಸಿ…", "यहाँ अतिरिक्त जानकारी लिखें या रिकॉर्ड करें…")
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
                  <span>{t("Stop", "ನಿಲ್ಲಿಸಿ", "रोकें")}</span>
                </>
              ) : isTranscribingExtra ? (
                <span>{t("Transcribing...", "ಬರಹಕ್ಕೆ ಪರಿವರ್ತಿಸಲಾಗುತ್ತಿದೆ…", "आवाज़ को लिख रहे हैं…")}</span>
              ) : (
                <>
                  <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t("Record Note", "ಧ್ವನಿ ದಾಖಲಿಸಿ", "नोट रिकॉर्ड करें")}</span>
                </>
              )}
            </button>

            {onSkip && !hasAnything && (
              <button
                type="button"
                disabled={isStreaming || micBusyElsewhere || isRecordingExtra || isTranscribingExtra}
                onClick={onSkip}
                className="inline-flex min-h-9 items-center rounded-sm border border-[var(--border-subtle)] px-3 py-1.5 font-mono text-xs text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                {t("Finish without answers", "ಉತ್ತರಗಳಿಲ್ಲದೆ ಮುಗಿಸಿ", "बिना जवाब के पूरा करें")}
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
            <span>{t("Review & Update", "ಪರಿಶೀಲಿಸಿ ಮತ್ತು ನವೀಕರಿಸಿ", "समीक्षा करें और अपडेट करें")}</span>
          </button>
        </div>
      </div>
    </section>
  );
}
