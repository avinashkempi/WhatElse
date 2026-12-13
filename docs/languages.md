# Conversation languages

The homepage lists 22 scheduled Indian languages and English. Select a conversation language for the microphone, uploads, typed notes and follow-up questions. The output selector can request a separate language for summaries and drafts. Changing language from the workspace starts another brief with the original note and preserves the old session.

## Quick brief

For Kannada and English, leave Quick brief enabled for a short conversation. The app keeps the original note, tries an English translation for Kannada, and uses one structured model call per turn in the normal case. If translation is unavailable or changes numbers, the model can work from the original. The English preview can appear before the Kannada summary. Check amounts and deadlines against the original before sharing.

Use Open questions to fill gaps or correct a detail. Switch between Kannada and English on a completed quick brief to reuse the same facts. Generate drafts only when needed. Turn off Quick brief for the detailed workflow with historical memory. API clients opt in with `compact: true`.

For the tested path, configure `SARVAM_API_KEYS` and `GROQ_API_KEYS` on the backend. Translation and fallback attempts can add requests. The translation limits below describe the detailed workflow.

## Providers and costs

- Set `SARVAM_API_KEYS` for Saaras v4, Sarvam-105B, Sarvam Translate and Bulbul v3. One key is sufficient for the Kannada path. Paid usage may apply.
- Set `GEMINI_API_KEYS` or `GROQ_API_KEYS` for the additional beta languages and fallback. Gemini also supplies embeddings. Groq supplies English generation and Whisper. No xAI key is used.
- Kannada, Hindi, Tamil, Telugu, Malayalam, Marathi, Bengali, Gujarati, Punjabi, Odia and English can use Sarvam structured generation and playback. For the other languages the backend tries Gemini then Groq. Browser playback depends on installed voices.
- Saved examples use their original language. Live mode runs the agents again. Response caching separates workspaces, conversation languages and draft languages. Typed detection and Kannada amount normalization run locally. Translation runs on demand or to repair up to four short wrong-script fields per model response. A failed validation can trigger another provider.
- Recorded audio, notes and drafts can reach configured external providers. Disable tracing for sensitive content. Never put provider keys into Vite variables.

## Verification

Run the offline regression suite in `backend` with `LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false uv run pytest -v`. These optional checks make billable requests using synthetic text and the first configured Sarvam key.

```sh
uv run python scripts/check_kannada.py sarvam
uv run python scripts/check_kannada.py sarvam --speech
uv run python scripts/check_kannada.py sarvam --translate
```

The chat check expects the corrected amount of ₹60,000 and a deadline question. The speech check uses synthetic speech. These are smoke checks. Evaluate real speakers, accents, noise, mixed-language corrections, missed information and dates separately before relying on generated drafts.

## Limits

- Text detection uses script ranges and a small Romanized Kannada vocabulary. Shared scripts can be ambiguous. Select the language manually when needed. Script validation cannot prove comprehension or fluency.
- On auto, a speech probability below 0.70 or conflicting chunk languages sends the transcript back for review. The threshold is provisional. Long recordings use sequential WAV segments when the browser can decode them. The upload limit is 25 MB and a brief accepts 20,000 characters. Words may cross segment boundaries. There is no live diarization.
- The application stores the transcript and session language in Postgres and the existing graph checkpoints. Startup adds the JSONB column through the existing schema migration. Old sessions may lack metadata. Follow-up labels are inferred from text. Cross-language retrieval quality has not been benchmarked.
