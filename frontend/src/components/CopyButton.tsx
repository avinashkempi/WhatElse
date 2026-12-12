import { useRef, useState } from "react";
import { Check, Copy } from "lucide-react";

interface CopyButtonProps {
  text: string;
  label: string;
  ariaLabel: string;
}

let lastAnnouncement = "";

export function CopyButton({ text, label, ariaLabel }: CopyButtonProps) {
  const [status, setStatus] = useState<"" | "Copied" | "Copy failed">("");
  const timerRef = useRef<number | null>(null);

  const handleCopy = async () => {
    if (!text.trim()) return;
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);

    let msg: "Copied" | "Copy failed" = "Copied";
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      msg = "Copy failed";
    }

    // Ensure repeated copy announcements stay distinct for screen readers.
    const announced = msg === lastAnnouncement ? `${msg}\u00A0` : msg;
    lastAnnouncement = msg;
    setStatus(announced as "Copied" | "Copy failed");

    timerRef.current = window.setTimeout(() => {
      setStatus("");
    }, 2000);
  };

  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        onClick={handleCopy}
        aria-label={ariaLabel}
        className="tactile-press inline-flex min-h-7 items-center gap-1.5 rounded-sm border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface)]"
      >
        {status.startsWith("Copied") ? (
          <Check className="h-3.5 w-3.5 text-[var(--status-success)]" aria-hidden="true" />
        ) : (
          <Copy className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>{label}</span>
      </button>
      <span
        role="status"
        className="font-mono text-[11px] text-[var(--text-muted)]"
      >
        {status}
      </span>
    </span>
  );
}
