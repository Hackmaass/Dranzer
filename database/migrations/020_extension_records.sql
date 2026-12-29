-- One table for all extensions. A key exists once per kind, so every trigger works once, also after a restart.
CREATE TABLE IF NOT EXISTS extension_records (
    record_id BIGSERIAL PRIMARY KEY,
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    grievance_id TEXT,
    data JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (kind, key)
);
ALTER TABLE extension_records ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS idx_extension_records_case ON extension_records(grievance_id, kind);
