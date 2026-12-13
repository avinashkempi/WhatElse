import { useCallback, useEffect, useRef, useState } from "react";
import { FileText, Mail, MessageCircle, Volume2, ArrowUpRight, Link2, Download, Pencil } from "lucide-react";
import { formatLabels, ReviewAction, ReviewFormat, reviews, Revision, SessionRecord } from "../api/client";
import { CopyButton } from "./CopyButton";
import { button, content, editor, primary, ReviewBadge, ReviewReceipt } from "./ReviewReceipt";

interface Props {
  session: SessionRecord;
  isSpeakingTTS: boolean;
  onSpeak: (text: string) => void;
}

function generatedDrafts(session: SessionRecord): Partial<Record<ReviewFormat, string>> {
  const get = (key: string) => {
    const value = session.structured_output[key];
    return typeof value === "string" ? value.trim() : "";
  };
  const subject = get("email_subject");
  const email = get("email_follow_up");
  return {
    scope: session.use_case_id === "freelancer" ? get("summary") : "",
    visit: session.use_case_id === "real_estate" ? get("summary") : "",
    whatsapp: get("whatsapp_follow_up"),
    email: email && subject ? `${session.language_context?.output_language === "kn-IN" ? "ವಿಷಯ" : "Subject"}: ${subject}\n\n${email}` : email,
    note: get("draft_action_message"),
  };
}

function ExportFinal({ item }: { item: Revision }) {
  if (item.state !== "finalized") return null;
  return <a className={primary} download={`${item.format}-v${item.version}.txt`}
    href={`data:text/plain;charset=utf-8,${encodeURIComponent(item.body)}`}><Download size={16} />Export final text</a>;
}

function DraftCard({ format, generated, history, busy, update, onSpeak, isSpeakingTTS }: {
  format: ReviewFormat;
  generated: string;
  history: Revision[];
  busy: boolean;
  update: (action: ReviewAction) => Promise<boolean>;
} & Pick<Props, "isSpeakingTTS" | "onSpeak">) {
  const current = history.at(-1);
  const body = current?.body ?? generated;
  const state = current?.state ?? "draft";
  const version = current?.version ?? 0;
  const [edit, setEdit] = useState<{ base: string; text: string }>();
  const base = JSON.stringify([state, version, body]);
  const draft = edit?.text;
  const stale = edit && edit.base !== base;
  const setDraft = (value?: string) => setEdit(value === undefined ? undefined : { base, text: value });
  const [preview, setPreview] = useState(false);

  const label = formatLabels[format];
  const url = current?.token ? location.origin + location.pathname + "#review/" + current.token : "";
  const editing = draft !== undefined;
  const text = (draft ?? body).trim();
  const unlocked = ["draft", "changes", "revoked", "expired"].includes(state);

  async function act(action: ReviewAction["action"]) {
    if (await update({ format, state, version, action,
      body: action === "request" || action === "save" ? text : undefined })) {
      setDraft(undefined);
      setPreview(false);
      if (action === "request") requestAnimationFrame(() => linkInput.current?.focus());
    }
  }

  const previewFromEditor = useRef(false);
  const previewTitle = useRef<HTMLHeadingElement>(null);
  const linkInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (preview) previewTitle.current?.focus();
  }, [preview]);
  const requestButton = useRef<HTMLButtonElement>(null);
  function closePreview() {
    if (!previewFromEditor.current) setDraft();
    setPreview(false);
    requestAnimationFrame(() => requestButton.current?.focus());
  }

  return <article className="draft-sheet step-enter" onKeyDown={event => {
    if (preview && event.key === "Escape") closePreview();
  }}>
    <header className="flex flex-wrap items-center justify-between gap-2">
      <h3 ref={previewTitle} tabIndex={-1} className="font-editorial">{preview ? "Client preview" : label}</h3>
      <div className="flex items-center gap-2">
        <button className={button} disabled={isSpeakingTTS || !text} onClick={() => onSpeak(text)}>
          <Volume2 className="inline" size={14} /> Listen
        </button>
        <CopyButton text={text} label="Copy" ariaLabel={`Copy ${label}`} />
      </div>
    </header>
    {preview ? <p className="eyebrow">{label} · Review before sharing</p> :
      editing || !current ? <ReviewBadge state="draft" /> : <ReviewReceipt item={current} />}
    {editing && !preview && current?.feedback && <blockquote>{current.feedback}</blockquote>}
    {editing && !preview ? <label className="text-sm">Edit {label} · New draft
      <textarea dir="auto" rows={9} className={editor} value={draft} maxLength={30000}
        disabled={busy} onChange={e => setEdit({ base: edit!.base, text: e.target.value })} />
    </label> : <p dir="auto" className={content}>{text}</p>}
    {preview && <p className="sharing-note">Anyone with this link can review the text above for seven days and submit one decision. Your notes and other drafts stay private.</p>}
    {url && <div className="share-box">
      <label>Review link · Expires {new Date(current!.expires_at!).toLocaleString()}
        <input ref={linkInput} readOnly className={editor} value={url} onFocus={e => e.target.select()} />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <CopyButton text={url} label="Copy review link" ariaLabel={`Copy ${label} review link`} />
        <a className={button} href={url} target="_blank" rel="noreferrer">Open client view <ArrowUpRight size={15} /></a>
      </div>
    </div>}
    <fieldset disabled={busy} className="review-actions">
      {stale ? <>
        <p role="alert">This version changed. Copy your edits before returning to the latest version.</p>
        <button className={button} onClick={() => { setDraft(); setPreview(false); }}>Show latest</button>
      </> : preview ? <>
        <button className={primary} onClick={() => void act("request")}><Link2 size={16} />Create review link</button>
        <button className={button} onClick={closePreview}>Back</button>
      </> : state === "pending" ?
        <button className={button} onClick={() => void act("revoke")}>Revoke link</button> :
        <>
          {editing || unlocked ? <button ref={requestButton} className={primary} disabled={!text || text.length > 30000}
            onClick={() => { previewFromEditor.current = editing; if (!editing) setDraft(body); setPreview(true); }}>Request approval <ArrowUpRight size={16} /></button> :
            state === "approved" && <button className={primary} onClick={() => void act("finalize")}>Finalize v{version}</button>}
          {editing ? <>
            <button className={button} disabled={!text} onClick={() => void act("save")}>Save draft</button>
            <button className={button} onClick={() => setDraft(undefined)}>Cancel</button>
          </> : <>
            <button className={button} onClick={() => setDraft(body)}><Pencil size={15} />{version ? "Create revision" : "Edit"}</button>
            {current && <ExportFinal item={current} />}
          </>}
        </>}
    </fieldset>
    {generated && current && generated !== body && !editing && !preview &&
      <details className="text-sm"><summary>Latest generated text differs from this version</summary>
        <p dir="auto" className={content}>{generated}</p>
        {state !== "pending" && <button className={button} onClick={() => setDraft(generated)}>Use for new draft</button>}
      </details>}
    {history.length > 1 && <details className="text-sm">
      <summary>Previous versions ({history.length - 1})</summary>
      {history.slice(0, -1).reverse().map(item => <section key={item.version} className="mt-4 grid gap-2">
        <ReviewReceipt item={item} /><p dir="auto" className={content}>{item.body}</p><ExportFinal item={item} />
      </section>)}
    </details>}
  </article>;
}

export function FollowUpDraftCards({ session, ...speech }: Props) {
  const [selected, setSelected] = useState<ReviewFormat>();
  const [rows, setRows] = useState<Revision[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const sequence = useRef(0);
  const refresh = useCallback(async (action?: ReviewAction) => {
    const id = ++sequence.current;
    if (action) setBusy(true);
    try {
      const data = await reviews(session.id, action);
      if (sequence.current === id) {
        setRows(data);
        setSelected(previous => previous ?? data.at(-1)?.format);
        setError("");
      }
      return true;
    } catch (err) {
      if (sequence.current === id) setError(err instanceof Error ? err.message : "Unable to load reviews.");
      return false;
    } finally {
      if (action) setBusy(false);
    }
  }, [session.id]);
  const pending = rows?.some(r => r.state === "pending");
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    if (busy) return;
    const sync = () => { if (!document.hidden) void refresh(); };
    const timer = pending ? window.setInterval(sync, 5000) : undefined;
    document.addEventListener("visibilitychange", sync);
    window.addEventListener("focus", sync);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", sync);
      window.removeEventListener("focus", sync);
    };
  }, [pending, busy, refresh]);
  const generated = generatedDrafts(session);
  const previousOutput = useRef(generated);
  useEffect(() => {
    const added = (Object.keys(generated) as ReviewFormat[]).find(key => generated[key] && !previousOutput.current[key]);
    if (added) setSelected(added);
    previousOutput.current = generated;
  }, [generated]);
  const formats = (Object.keys(generated) as ReviewFormat[]).filter(f =>
    generated[f] || rows?.some(r => r.format === f));
  const active = selected && formats.includes(selected) ? selected : formats[0];
  return <div className="output-studio">
    {error && <div role="alert">{error} <button className={button} onClick={() => void refresh()}>Refresh</button></div>}
    {!rows && !error && <p>Loading drafts…</p>}
    {rows && !formats.length && <p>{session.structured_output._brief ? "Choose a draft above." : "No drafts yet. Add details to your note to generate a draft."}</p>}
    {rows && formats.length > 1 && <div className="formats" role="group" aria-label="Output format">
      {formats.map(format => {
        const Icon = format === "email" ? Mail : format === "whatsapp" ? MessageCircle : FileText;
        const latest = rows.filter(r => r.format === format).at(-1);
        return <button key={format} aria-pressed={active === format} onClick={() => setSelected(format)}>
          <Icon size={16} />{formatLabels[format]}
          {latest && <span className="decision-dot" data-state={latest.state} aria-label={latest.state} />}
        </button>;
      })}
    </div>}
    {rows && formats.map(format => {
      const history = rows.filter(r => r.format === format);
      return <div key={format} hidden={active !== format}><DraftCard format={format} generated={generated[format] ?? ""}
        history={history} busy={busy} update={refresh} {...speech} /></div>;
    })}
  </div>;
}
