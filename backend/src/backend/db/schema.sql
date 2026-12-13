CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    thread_id TEXT UNIQUE NOT NULL,
    use_case_id TEXT NOT NULL DEFAULT 'generic',
    confidence REAL NOT NULL DEFAULT 0.0,
    transcript TEXT NOT NULL DEFAULT '',
    structured_output JSONB NOT NULL DEFAULT '{}'::jsonb,
    missing_gaps JSONB NOT NULL DEFAULT '[]'::jsonb,
    completeness_score INT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sessions_updated_at
    ON sessions (updated_at DESC);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    use_case_id TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding vector(384),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_use_case
    ON knowledge_chunks (use_case_id);

CREATE INDEX IF NOT EXISTS idx_knowledge_embedding
    ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS response_cache (
    cache_key TEXT PRIMARY KEY,
    use_case_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    model_id TEXT NOT NULL,
    payload JSONB NOT NULL,
    hit_count INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_response_cache_expires_at
    ON response_cache (expires_at);

-- Existing unowned sessions remain intact until explicitly assigned.
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS owner_hash TEXT;
CREATE INDEX IF NOT EXISTS idx_sessions_owner ON sessions(owner_hash, updated_at DESC);

CREATE TABLE IF NOT EXISTS output_reviews (
    session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
    format TEXT NOT NULL,
    version INTEGER NOT NULL,
    body TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN
        ('draft','pending','approved','changes','revoked','finalized')),
    token_hash TEXT UNIQUE,
    expires_at TIMESTAMPTZ,
    decided_at TIMESTAMPTZ,
    feedback TEXT,
    finalized_at TIMESTAMPTZ,
    PRIMARY KEY (session_id, format, version)
);

ALTER TABLE sessions ADD COLUMN IF NOT EXISTS language_context JSONB NOT NULL DEFAULT '{}'::jsonb;
