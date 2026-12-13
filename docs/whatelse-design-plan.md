# WhatElse · From spoken note to approved scope

**Demo promise** — Speak a messy brief, catch a missing commitment, and show the client exactly what they’re agreeing to.

Open [the interactive walkthrough](whatelse-review.html) locally. It simulates both roles in one tab. Try requesting three rounds, editing the number, then approving v2. Reload resets it. The downloadable text is real. Recording, generation, remote sharing and durable decisions are simulated.

**Build order** — P0 completes one demonstrable path. P1 extends it across the studio. P2 adds convenience once the loop works.

## 1. User flow

### What the code reveals

| Current behavior | Demo risk | Intervention |
|---|---|---|
| [Workspace](../frontend/src/pages/Workspace.tsx) starts analysis when recording stops, and clears typed input before the pipeline succeeds. | A transcription mistake in ₹90,000 or a failed request can derail the opening. | Keep fast analysis. Retain input until success, show the captured amount and deadline with a visible Correct action and offer Retry. |
| Overview is the default. Follow-Up Drafts is third, after Missing Details. The readiness ring, larger readiness visual and trace compete with the result. | The audience sees analysis before the deliverable. | Lead with a short summary, the highest-impact unanswered question and a preview of the selected output. Collapse completed steps. |
| Editing Your Note patches the transcript alone. [Session PATCH](../backend/src/backend/api/sessions.py) accepts structured output too. | A corrected note can sit beside obsolete drafts. | Mark affected drafts “Source changed” and offer Review changes. Keep prior approved versions intact. |
| [FollowUpDraftCards](../frontend/src/components/FollowUpDraftCards.tsx) repeats Listen and Copy per format. The email subject truncates. Generic already supplies an Action Note. | A useful third format is easy to overlook. No direct path to edit or decide. | Use one editor with format selection, wrapping subject and a single action row. |
| History uses a green dot at 70% completeness. Generation ends at completed. | Neither signal records client consent. | Label completeness as “Brief coverage”. Show the actual output, version and decision in History. |

### P0 · Rehearse this 90-second path

1. **0–15 s · Capture.** Start with “Tell me about the project.” Keep the mic central, with paste, upload and Try an example beneath it. Use the existing Shopify freelancer sample as fallback. Show “Recorded example” for cached input and “Live” for live processing. Move the token counter into demo settings.
2. **15–30 s · Find the gap.** Show “Shopify redesign · ~₹90,000 · Before Diwali.” Ask “How many revision rounds should we propose?” Offer 1, 2, Other, and Leave open alongside voice. A choice is a proposal until reviewed. If the graph pauses, resume with the staged answer. If analysis has finished, use refine. Never invent a default answer.
3. **30–45 s · Prepare.** Open Scope summary v1 with deliverables, target, estimated budget and proposed revisions. Explicitly list exclusions or unresolved items if relevant. Allow inline editing. If revisions remain open, suggest “Ask client” with the generated WhatsApp question. Keep scope approval limited to displayed terms.
4. **45–60 s · Share.** Request approval opens an exact client preview. Show title, version, included content, permission and expiry. Create review link → Copy link → In review. Copying a link does not confirm delivery. Open it in a second browser for a live build. Use the labeled role switch in the prototype.
5. **60–75 s · Client decision.** Guest sees only that snapshot and “Approve scope” or “Request changes”. Require a note for changes. Show a receipt only after the decision saves. Example receipt — **✓ Approved · Scope v1 · 2:14 PM IST · via review link**. Show a reviewer name only with an appropriate identity label.
6. **75–90 s · Close.** Refresh the owner view on focus and poll while pending. Replace Request approval with **Finalize v1**. Lock and export the exact approved content. Keep “Approved” with timestamp in the final receipt. Reopen from History to prove persistence in the live build.

### Decisions and exceptions

| State | Primary owner action | Effect |
|---|---|---|
| Draft | Request approval | Freeze selected revision, issue a review link and mark In review. |
| In review | Copy review link | Permit revoke. Before replacing the revision, warn that the pending link will close. |
| Changes requested | Revise | Pin feedback above editor. Save v2 and request review again. Keep v1 and its decision in history. |
| Approved | Finalize v1 | Lock that revision for handoff. Another format stays independent. |
| Finalized | Export | Preserve receipt. “Create revision” starts a fresh Draft without approval. |

A view link never changes state. An expired or revoked request returns the owner to Draft with “Create new link”. The old guest view explains how to request a fresh link. Reject stale or conflicting decisions and show the latest result. Preserve unsaved edits on failure. Keep retry available without generating duplicate approvals. If the owner needs a private final copy, P1 can offer “Finalize privately” labeled “No client review”.

### P1 · Share at the right scope

- **Output** — default to the active revision. Choose View or Request approval. Email approval covers the wording only. A broker confirming a message does not verify a property.
- **Idea** — share an editable-by-owner summary of intent, confirmed facts and next step. Invite a comment or request approval of the proposed plan. Keep assumptions private unless explicitly included.
- **Session** — choose a summary and specific outputs, preview the combined snapshot, then issue a view or comment link. Exclude recording, transcript, agent trace, private risk notes and history by default. Anchor comments to the selected version. To finalize a bundle, select approved versions, show anything pending, then freeze a manifest. Never infer approval for all outputs from one decision.

### Action matrix

All output rows support **edit, copy, preview, share and version history** in the target design. Deliver only Scope in P0. P1 applies the same controls to existing formats. Regeneration previews a replacement before saving. Preserve manual edits and the previous version.

| Format and source | Format-specific controls | Decision and handoff |
|---|---|---|
| Email · freelancer and real estate, existing | Edit subject/body, listen, regenerate tone, copy subject or entire email | Approve wording → finalize → open mail composer or export TXT |
| WhatsApp · freelancer and real estate, existing | Shorten, regenerate, listen, copy plain text, preview line breaks | Approve wording if needed → finalize → open chat with draft or copy |
| Action Note · generic, existing | Edit intent and next step, regenerate, listen, copy Markdown | Comment or approve plan → finalize → Markdown |
| Scope summary · freelancer, new presentation | Build from scope summary and confirmed answers, compare revisions, regenerate from brief | Client approves scope → finalize → TXT first, print/PDF later |
| Visit recap · real estate, new presentation | Select property facts, mark unknown costs, rebuild from updated facts, generate broker questions | Request corrections or approve recap → finalize → print/PDF |
| Idea brief · generic, new presentation | Select facts and next steps, separate assumptions, regenerate summary | Comment or approve direction → finalize → Markdown or print/PDF |

Opening a composer leaves sending to the user. Never mark a message sent based on a handoff.

## 2. UI/Styling changes

### P0 · Put the decision in view

Desktop target at 1280 px, centered 1120 px container, 24 px gutters. Use an 8/4 split. The right rail changes from progress to review context when generation ends.

```text
WhatElse                                  New brief     History     Theme

Shopify redesign                              Scope v1   ✓ Approved
──────────────────────────────────────────────────────────────────────
Scope summary ▾           Edit as new        │ Review history
                                            │ ✓ Approved via link
Shopify storefront                          │ Today, 2:14 PM IST
Redesign the store, add a skincare quiz     │
and integrate Razorpay checkout.             │ Brief coverage
                                            │ 2 open questions    ›
Target              Before Diwali           │ Your note           ›
Estimated budget    ₹90,000                 │ Analysis steps      ›
Revision rounds     2                       │
──────────────────────────────────────────────────────────────────────
Copy     More ▾                                         [Finalize v1]
```

Below 960 px, stack review status above the document and fold context below it. Keep one sticky bottom action row with safe-area padding and matching content clearance. At 375 px keep Copy, More and the main action visible. Use a full-height client preview sheet. Remove studio navigation entirely from the guest page.

| Element | Specification |
|---|---|
| Type | Instrument Serif 44/48 desktop and 32/38 mobile for titles, 26/32 for document heading. Plus Jakarta Sans 16/26 for copy, 14/20 semibold for actions. JetBrains Mono 12/18 for version and timestamps. Keep body width under 66ch. |
| Structure | 4 px spacing unit. 8 px between controls, 16 px within groups, 24 px between sections, 32 px document padding or 16 px mobile. Keep 2 px panel corners and hairlines. Reserve the 24 px grid for capture. |
| Palette | Reuse canvas #FAF9F6 / #111110, elevated #FFFFFF / #222220 and ink #1A1A19 / #EDEDEC. Use existing info for review, warning for changes, success #15803D / #4ADE80 for Approved. Pair every status with text and an icon. Finalized gets a lock and visible approval receipt. |
| Motion | Keep the mic pulse while recording. On confirmed approval draw one check over 220 ms, then leave it still. Retain 150 ms tactile presses. Disable decorative movement under reduced motion. |
| Interaction | 44 px targets, visible focus, Escape closes preview and restores focus. Replace hover-only explanations with a labeled Why button. Announce saves and decisions in a polite live region. Show Copy feedback inline for two seconds. |

### Engineering sequence

1. **P0 · Workspace.tsx** — extract a StudioHeader and ReviewPanel. Keep the existing intake, clarification cards and ConsolidatedReviewBar. Promote the selected document after completion. Keep one ReadinessRing with a coverage label. Collapse AgentTracePanel to “How we got here” after the stream.
2. **P0 · FollowUpDraftCards.tsx** — normalize available fields into a typed list of formats. Use the existing mapped whatsapp_follow_up, email_subject plus email_follow_up, and draft_action_message. Render one OutputEditor with a format selector. Reuse CopyButton and speech handlers. Keep labels specific, e.g. “Copy full email”. Hide absent formats.
3. **P0 · index.css** — use semantic tokens for a quiet approval badge. Keep buttons in the ink palette. Example rules for the existing stylesheet follow.

```css
.review-status[data-state="approved"] {
  color: var(--status-success);
  background: color-mix(in srgb, var(--status-success) 8%, var(--bg-elevated));
  display: inline-flex;
  align-items: center;
  gap: .5rem;
  padding: .375rem .625rem;
  border-radius: 2px;
}
.review-actions {
  position: sticky;
  bottom: 0;
  background: var(--bg-elevated);
  border-top: 1px solid var(--border-subtle);
  padding: 1rem 1rem calc(1rem + env(safe-area-inset-bottom));
}
```

4. **P0 for real sharing · App.tsx, api/client.ts and backend** — mount a dedicated guest view without initializing Workspace or loading session history. PATCH can save draft content. Keep review state separate from mutable structured output and generation status. Persist version ID, session ID, format, frozen content, decision, reviewer attribution, feedback and timestamps. Add owner-authorized create/revoke/finalize operations and narrow guest read/decide operations. Use expiring opaque links, store token hashes, check role and current version on the server, and record decisions atomically. A link holder is not a verified identity. Until owner access and guest isolation are enforced, use sample data and the local simulation only.
5. **P1 · History and recovery** — show title, format, revision, state and last activity. Open the exact revision. Confirm deletion of shared work and revoke outstanding links. Keep a visible retry if approval refresh fails.
6. **P2 · Polish** — compare versions, offer tone presets through the backend, add printable templates and channel handoffs.

**Demo acceptance checks** — Run the happy path and a change request in separate windows. Confirm old links cannot approve v2, duplicated clicks record one decision, and approving scope leaves email in Draft. Test a long subject, mic denial, slow API, narrow screen, keyboard-only review, both themes and reduced motion. Rehearse the cached sample before presenting.

## 3. Asset checklist

No supplied artwork is required for P0. Use the existing Lucide dependency and CSS.

| Priority | Asset | Style and dimensions | Placement |
|---|---|---|---|
| P0 | Mic, AudioLines, Mail, MessageCircle, FileText, Link2, MessageSquare, CircleCheck, LockKeyhole, Download | Lucide SVG, 1:1, 24 × 24 viewBox, 18–20 px display, consistent stroke and currentColor | Capture, format menu, review receipt and export |
| P0 | Demo content | Existing Shopify sample plus one optional 10–15 second recording of the same fictional brief | Live opening and upload fallback |
| P1 optional | Waveform resolving into a check | Transparent monochrome SVG, 3:1, 144 × 48 viewBox, five rounded strokes, no embedded type | Guest success screen only, 96 × 32 px |
| P2 optional | Folded paper with a small speech mark | Transparent SVG, 4:3, 320 × 240 viewBox, ink outline with one muted wash | Empty History only, 160 × 120 px |
| P2 optional | Project or studio wordmark | Transparent SVG, 4:1, 480 × 120 viewBox, light and dark variants | Printable final brief header, 120 × 30 px |

Skip stock photography and large hero illustrations. The spoken sample and the visible decision are the demo’s focal points.
