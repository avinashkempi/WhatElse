import { useState } from "react";
import { Language, translateText } from "../api/client";

export function LanguageControls({ languages, input, output, onInput, onOutput, disabled }: {
  languages: Language[];
  input: string;
  output: string;
  onInput: (value: string) => void;
  onOutput: (value: string) => void;
  disabled: boolean;
}) {
  const options = languages.map(({ code, name, native, direct }) => (
    <option key={code} value={code}>
      {native === name ? name : native + " · " + name}{direct ? "" : " (beta)"}
    </option>
  ));
  const kn = input === "kn-IN";
  return <div className="language-controls">
    <label>{kn ? "ಸಂಭಾಷಣೆ" : "Conversation"}
      <select className="studio-select" disabled={disabled} value={input} onChange={e => onInput(e.target.value)}>
        <option value="auto">{kn ? "ಸ್ವಯಂ ಪತ್ತೆ · Auto" : "Auto-detect"}</option>{options}
      </select>
    </label>
    <label>{kn ? "ಸಾರಾಂಶ ಮತ್ತು ಕರಡುಗಳು" : "Summary & drafts"}
      <select className="studio-select" disabled={disabled} value={output} onChange={e => onOutput(e.target.value)}>
        <option value="auto">{kn ? "ಅದೇ ಭಾಷೆ" : "Same language"}</option>{options}
      </select>
    </label>
  </div>;
}

export function Translation({ text, source }: { text: string; source: string }) {
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [visible, setVisible] = useState(false);
  const target = source === "en-IN" ? "kn-IN" : "en-IN";
  async function toggle() {
    if (result) {
      setVisible(!visible);
      return;
    }
    setBusy(true);
    setError("");
    try {
      setResult((await translateText(text, source, target)).text);
      setVisible(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Translation unavailable");
    } finally {
      setBusy(false);
    }
  }
  return <div className="mt-2.5 text-sm">
    <button type="button" className="font-mono text-xs text-[var(--brand)] underline hover:text-[var(--text-primary)]" aria-expanded={visible} disabled={busy} onClick={toggle}>
      {busy ? "Translating…" : visible ? "Hide translation" : target === "kn-IN" ? "View in ಕನ್ನಡ" : "View in English"}
    </button>
    {error && <p role="alert" className="mt-1.5 text-xs text-[var(--status-danger)]">{error}</p>}
    {visible && <p lang={target} dir="auto" className="mt-2 whitespace-pre-wrap rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-sm leading-relaxed text-[var(--text-primary)]">{result}</p>}
  </div>;
}
