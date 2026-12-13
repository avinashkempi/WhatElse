# Output approvals

## Try the sequence

1. Choose Freelancer Brief, then open **Drafts & approvals**. Scope and visit summaries, email, WhatsApp and action notes appear when available.
2. Review the exact text. Edit and save a draft or select **Request approval → Create review link**. Email subject and body form one snapshot. Publishing creates a link without sending a message.
3. Copy the link to a reviewer or use **Open client view** for a demonstration. Anyone holding the link can submit one decision for seven days. The decision is attributed to the link holder. There is no identity verification or electronic signature. For remote review, use a reachable HTTPS frontend and API. A localhost link only works on the same machine.
4. **Request changes** requires feedback. The owner can create a revision and request another review. Revoke a pending request before replacing it. Expired and revoked requests require fresh links.
5. **Approve** records a receipt against the frozen version. Owner views check for decisions on focus and every five seconds while visible and pending. Select **Finalize** and **Export final text**. Editing later creates a separate version. The approved text remains available under Previous versions.
6. **History** shows each output’s latest state. Deleting the session removes its decisions and links. Export any final copies you want to retain first.

## Storage and ownership

The frontend keeps a random workspace key in local storage for its origin. Clearing site data, switching browsers or changing origin creates a different workspace. Treat this key as private. Direct API clients can use a persistent cookie jar or a random 32-byte key encoded as 64 lowercase hexadecimal characters in X-Workspace-Key.

The backend applies the additive schema on startup through the configured direct database connection. PostgreSQL stores an owner hash, versioned snapshots, decision times, feedback and hashed link tokens. The in-memory fallback is for single-process demos and resets on restart. Use PostgreSQL for persistent approvals.

### Recovering pre-upgrade sessions

Older sessions have no owner. They remain in PostgreSQL and are excluded from workspace history and similarity searches. Only a trusted database administrator who has verified the owner can reassign them. Have that owner create a new brief in the intended browser and identify the new session ID. Use the direct database connection and inspect the selected IDs before committing. This example is for psql with the variables old_id and new_id set to those specific IDs.

```sql
BEGIN;
UPDATE sessions AS old
SET owner_hash = owned.owner_hash
FROM sessions AS owned
WHERE old.id = :'old_id'
  AND old.owner_hash IS NULL
  AND owned.id = :'new_id'
  AND owned.owner_hash IS NOT NULL
RETURNING old.id;
-- Commit only after confirming the intended single row. Otherwise roll back.
```

No old data is assigned automatically. A lost key for an already-owned workspace requires a separate administrative recovery process. Keep the original browser data to retain access to existing review links.
