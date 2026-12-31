-- One login per officer. The role says what the person may do; taluka and department say what they see.
CREATE TABLE IF NOT EXISTS officer_accounts (
    officer_id UUID PRIMARY KEY,
    username TEXT NOT NULL UNIQUE CHECK (username = LOWER(username)),
    full_name TEXT NOT NULL,
    role TEXT NOT NULL
        CHECK (role IN ('district_head', 'grievance_officer', 'tahsildar', 'department_officer', 'field_worker')),
    department_id TEXT REFERENCES departments(department_id),
    taluka TEXT,
    password_hash TEXT NOT NULL,
    -- Only for the first login: the server's own setting that this password came from, hashed as well.
    seed_hash TEXT,
    must_change_password BOOLEAN NOT NULL DEFAULT TRUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ,
    -- A role without its limit would see too much.
    CHECK (role <> 'tahsildar' OR taluka IS NOT NULL),
    CHECK (role NOT IN ('department_officer', 'field_worker') OR department_id IS NOT NULL)
);
ALTER TABLE officer_accounts ENABLE ROW LEVEL SECURITY;

-- Signed-in officers. Only a hash of the token is kept, so a copy of this table opens nothing.
CREATE TABLE IF NOT EXISTS officer_sessions (
    token_hash TEXT PRIMARY KEY,
    officer_id UUID NOT NULL REFERENCES officer_accounts(officer_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);
ALTER TABLE officer_sessions ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS idx_officer_sessions_officer ON officer_sessions(officer_id);
CREATE INDEX IF NOT EXISTS idx_officer_sessions_expires ON officer_sessions(expires_at);

-- The field worker who has the case now, with the order, the note and the times.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS assigned_officer_id UUID REFERENCES officer_accounts(officer_id);
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS field_work JSONB NOT NULL DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_grievances_assigned ON grievances(assigned_officer_id) WHERE assigned_officer_id IS NOT NULL;
