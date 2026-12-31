-- What the first checks and the officer's brief found out. Shown to officers only.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS case_notes JSONB NOT NULL DEFAULT '{}'::jsonb;

-- A number the citizen typed but nobody checked. Shown to officers, never used for automatic messages.
ALTER TABLE citizen_vault ADD COLUMN IF NOT EXISTS contact_phone TEXT;

-- The open conversation of one citizen, so that a lost connection or a restart does not lose it.
CREATE TABLE IF NOT EXISTS citizen_chats (
    auth_user_id UUID PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    state JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE citizen_chats ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS idx_citizen_chats_updated ON citizen_chats(updated_at);
