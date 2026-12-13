import { CircleCheck, Clock3, FilePenLine, LockKeyhole, MessageSquareText, Unlink } from "lucide-react";
import { Revision, ReviewState, stateLabels } from "../api/client";

export const button = "review-button tactile-press";
export const primary = button + " primary";
export const editor = "review-editor";
export const content = "review-text";

export function ReviewBadge({ state, version }: { state: ReviewState; version?: number }) {
  const Icon = { draft: FilePenLine, pending: Clock3, changes: MessageSquareText,
    approved: CircleCheck, finalized: LockKeyhole, expired: Clock3, revoked: Unlink }[state];
  return <strong className="review-badge" data-state={state}>
    <Icon size={15} aria-hidden="true" /> {stateLabels[state]}{version ? ` · v${version}` : ""}
  </strong>;
}

export function ReviewReceipt({ item }: { item: Revision }) {
  const accepted = item.state === "approved" || item.state === "finalized";
  return (
    <div role="status" className="receipt">
      <ReviewBadge state={item.state} version={item.version} />
      {item.decided_at && <span>{accepted ? "Approved" : "Changes requested"} via review link · {new Date(item.decided_at).toLocaleString()}</span>}
      {item.feedback && <blockquote className={content}>{item.feedback}</blockquote>}
      {item.finalized_at && <span>Finalized · {new Date(item.finalized_at).toLocaleString()}</span>}
    </div>
  );
}
