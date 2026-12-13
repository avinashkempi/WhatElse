import { useEffect, useState } from "react";
import { StudioMark } from "../components/StudioMark";
import { formatLabels, guestReview, Revision } from "../api/client";
import { button, content, editor, primary, ReviewReceipt } from "../components/ReviewReceipt";

export function Review({ token }: { token: string }) {
  const [item, setItem] = useState<Revision>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [changing, setChanging] = useState(false);
  const [note, setNote] = useState("");

  async function submit(decision?: "approved" | "changes") {
    setBusy(true);
    setError("");
    try {
      setItem(await guestReview(token, decision, decision === "changes" ? note.trim() : undefined));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review unavailable.");
      if (decision) {
        try { setItem(await guestReview(token)); } catch { setItem(undefined); }
      }
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (/^[a-f0-9]{64}$/.test(token)) void submit();
    else setError("Invalid review link. Ask the owner for a new one.");
  }, [token]);

  return (
    <main className="guest">
      <header><StudioMark /><p className="eyebrow">Client review</p></header>
      {error && <p role="alert">{error}</p>}
      {!item && (busy ? <p>Loading review…</p> :
        <button className={button} onClick={() => void submit()}>Retry</button>)}
      {item && <article className="panel guest-sheet step-enter">
        <h1 className="font-editorial">{formatLabels[item.format]}</h1>
        <ReviewReceipt item={item} />
        <p className={content}>{item.body}</p>
        {item.state === "pending" && <fieldset disabled={busy} className="guest-actions">
          <p className="text-sm">Review the text above carefully. This version accepts one decision.</p>
          {changing ? <>
            <label>What should change?
              <textarea autoFocus className={editor} rows={4} maxLength={3000} value={note}
                onChange={e => setNote(e.target.value)} />
            </label>
            <button className={primary} disabled={!note.trim()} onClick={() => void submit("changes")}>Submit feedback</button>
            <button className={button} onClick={() => setChanging(false)}>Cancel</button>
          </> : <div className="flex flex-wrap justify-end gap-3">
            <button className={button} onClick={() => setChanging(true)}>Request changes</button>
            <button className={primary} onClick={() => void submit("approved")}>Approve v{item.version}</button>
          </div>}
        </fieldset>}
      </article>}
    </main>
  );
}
