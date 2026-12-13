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

  const copied = status.startsWith("Copied");
  const failed = status.startsWith("Copy failed");

  return (
    <span className="inline-flex items-center">
      <button
        type="button"
        onClick={handleCopy}
        aria-label={ariaLabel}
        className="review-button compact tactile-press"
      >
        {copied ? (
          <Check className="h-3.5 w-3.5 text-[var(--status-success)]" aria-hidden="true" />
        ) : (
          <Copy className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>{copied ? "Copied" : failed ? "Copy failed" : label}</span>
      </button>
      <span role="status" className="visually-hidden">
        {status}
      </span>
    </span>
  );
}
