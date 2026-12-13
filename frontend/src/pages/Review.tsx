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

  const kn = /[\u0c80-\u0cff]/.test(item?.body ?? "");
  const validToken = /^[a-f0-9]{64}$/.test(token);
  return (
    <main className="guest">
      <header><StudioMark /><p className="eyebrow">{kn ? "ಗ್ರಾಹಕರ ಪರಿಶೀಲನೆ" : "Client review"}</p></header>
      {error && (
        <div role="alert" className="mb-4 rounded-sm border border-[var(--status-danger)] bg-[var(--bg-elevated)] px-4 py-3 text-sm text-[var(--status-danger)]">
          {error}
        </div>
      )}
      {!item && (busy ? <p className="text-sm text-[var(--text-muted)]">Loading review…</p> : validToken && (
        <button type="button" className={button} onClick={() => void submit()}>Retry</button>
      ))}
      {item && <article className="panel guest-sheet step-enter">
        <h1 className="font-editorial">{formatLabels[item.format] ?? item.format}</h1>
        <ReviewReceipt item={item} />
        <p dir="auto" className={content}>{item.body}</p>
        {item.state === "pending" && <fieldset disabled={busy} className="guest-actions">
          <p className="text-sm">{kn ? "ಮೇಲಿನ ಪಠ್ಯವನ್ನು ಗಮನವಿಟ್ಟು ಓದಿ. ಈ ಆವೃತ್ತಿಗೆ ಒಮ್ಮೆ ಮಾತ್ರ ನಿರ್ಧಾರ ಸಲ್ಲಿಸಬಹುದು." : "Review the text above carefully. This version accepts one decision."}</p>
          {changing ? <>
            <label>{kn ? "ಏನು ಬದಲಾಯಿಸಬೇಕು?" : "What should change?"}
              <textarea dir="auto" autoFocus className={editor} rows={4} maxLength={3000} value={note}
                onChange={e => setNote(e.target.value)} />
            </label>
            <div className="flex flex-wrap justify-end gap-3">
              <button type="button" className={button} onClick={() => setChanging(false)}>{kn ? "ರದ್ದುಮಾಡಿ" : "Cancel"}</button>
              <button type="button" className={primary} disabled={!note.trim()} onClick={() => void submit("changes")}>{kn ? "ಅಭಿಪ್ರಾಯ ಸಲ್ಲಿಸಿ" : "Submit feedback"}</button>
            </div>
          </> : <div className="flex flex-wrap justify-end gap-3">
            <button type="button" className={button} onClick={() => setChanging(true)}>{kn ? "ಬದಲಾವಣೆಗಳನ್ನು ಕೇಳಿ" : "Request changes"}</button>
            <button type="button" className={primary} onClick={() => void submit("approved")}>{kn ? "ಅನುಮೋದಿಸಿ v" : "Approve v"}{item.version}</button>
          </div>}
        </fieldset>}
      </article>}
    </main>
  );
}
