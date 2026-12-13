import { Revision, stateLabels } from "../api/client";

export const button = "tactile-press rounded-sm border border-[var(--border-strong)] px-3 py-2 text-sm disabled:opacity-50";
export const primary = button + " bg-[var(--accent)] text-[var(--accent-fg)]";
export const editor = "w-full rounded-sm border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-3 text-sm";
export const content = "whitespace-pre-wrap [overflow-wrap:anywhere] text-sm leading-relaxed";

export function ReviewReceipt({ item }: { item: Revision }) {
  const accepted = item.state === "approved" || item.state === "finalized";
  return (
    <div role="status" className="grid gap-1 text-sm">
      <strong className={accepted ? "text-[var(--status-success)]" : ""}>
        {accepted && "✓ "}{stateLabels[item.state]} · v{item.version}
      </strong>
      {item.decided_at && <span>{accepted ? "Approved" : "Changes requested"} via review link · {new Date(item.decided_at).toLocaleString()}</span>}
      {item.feedback && <p className={content}>{item.feedback}</p>}
      {item.finalized_at && <span>Finalized · {new Date(item.finalized_at).toLocaleString()}</span>}
    </div>
  );
}
