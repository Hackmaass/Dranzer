-- ==============================================================================
-- HackFusion 4.0 — Agentic AI for Intelligent Grievance Redressal
-- Supabase PostgreSQL + pgvector Schema
-- Run this in Supabase SQL Editor (Project -> SQL Editor -> New Query)
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ------------------------------------------------------------------------------
-- 1. Department Directory (seeded from data/department_directory.csv)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS departments (
    department_id TEXT PRIMARY KEY,
    department_name TEXT NOT NULL,
    service_scope TEXT NOT NULL,
    jurisdiction_type TEXT NOT NULL,
    jurisdiction_mapping TEXT NOT NULL,
    contact_email_demo TEXT NOT NULL,
    contact_channel TEXT NOT NULL,
    mock_webhook_id TEXT NOT NULL,
    is_real_contact BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT
);

-- ------------------------------------------------------------------------------
-- 2. Grievance Category Master — Policy Source of Truth
--    (seeded from data/grievance_category_master.csv)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    category_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    responsible_department_id TEXT NOT NULL REFERENCES departments(department_id),
    responsible_department TEXT NOT NULL,
    default_assignee TEXT NOT NULL,
    sla_days INTEGER NOT NULL CHECK (sla_days > 0),
    sensitive BOOLEAN NOT NULL,
    identity_hiding BOOLEAN NOT NULL,
    default_priority TEXT NOT NULL CHECK (default_priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    auto_resolution_allowed BOOLEAN NOT NULL,
    policy_note TEXT NOT NULL
);

-- ------------------------------------------------------------------------------
-- 3. Historical Grievances — RAG Case Memory & SLA Baseline
--    (seeded from data/mock_grievance_history.csv — 800 rows)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS historical_grievances (
    grievance_id TEXT PRIMARY KEY,
    complaint_text TEXT NOT NULL,
    category_id TEXT NOT NULL REFERENCES categories(category_id),
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    department_id TEXT NOT NULL REFERENCES departments(department_id),
    broad_location_taluka TEXT NOT NULL,
    broad_location_locality TEXT NOT NULL,
    submission_date DATE NOT NULL,
    resolution_date DATE,
    status TEXT NOT NULL,
    resolution_text TEXT,
    citizen_feedback TEXT,
    priority TEXT NOT NULL,
    sla_days INTEGER NOT NULL,
    sensitive BOOLEAN NOT NULL,
    identity_hiding BOOLEAN NOT NULL,
    resolution_actor TEXT NOT NULL,
    ai_auto_closed BOOLEAN NOT NULL DEFAULT FALSE,
    data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    embedding VECTOR(768)
);

CREATE INDEX IF NOT EXISTS idx_hist_category ON historical_grievances(category_id);
CREATE INDEX IF NOT EXISTS idx_hist_taluka ON historical_grievances(broad_location_taluka);
CREATE INDEX IF NOT EXISTS idx_hist_embedding_hnsw
    ON historical_grievances USING hnsw (embedding vector_cosine_ops);

-- ------------------------------------------------------------------------------
-- 4. Isolated Citizen PII Vault (Never exposed to RAG, Langfuse, or Public UI)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS citizen_vault (
    vault_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id UUID,
    anonymized_alias TEXT NOT NULL UNIQUE,
    full_name TEXT,
    phone TEXT,
    email TEXT,
    precise_address TEXT,
    precise_lat DOUBLE PRECISION,
    precise_lng DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Lock down direct client access via Supabase PostgREST; backend uses service role
ALTER TABLE citizen_vault ENABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------------------------
-- 4b. Verified Citizen Accounts (Keyed HMAC Identity Mapping; No Raw Phone/PII)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS citizen_accounts (
    auth_user_id UUID PRIMARY KEY,
    phone_lookup_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE citizen_accounts ENABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------------------------
-- 5. Duplicate Incident Groups (Preserves every individual grievance ID)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS duplicate_groups (
    group_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    category_id TEXT NOT NULL REFERENCES categories(category_id),
    broad_location_taluka TEXT NOT NULL,
    broad_location_locality TEXT,
    status TEXT NOT NULL DEFAULT 'SUGGESTED'
        CHECK (status IN ('SUGGESTED', 'CONFIRMED', 'DISMISSED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------------------------
-- 6. Live Grievances (Submitted via Citizen App after Confirmation Gate)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS grievances (
    grievance_id TEXT PRIMARY KEY,
    vault_id UUID REFERENCES citizen_vault(vault_id),
    duplicate_group_id UUID REFERENCES duplicate_groups(group_id),

    -- Intake & Content (PII-scrubbed before AI/RAG/Observability)
    original_language TEXT NOT NULL DEFAULT 'en',
    raw_complaint_text TEXT NOT NULL,
    english_complaint_text TEXT NOT NULL,
    image_url TEXT,
    ai_image_assessment TEXT, -- Strictly marked as AI recommendation, not verified fact
    after_image_url TEXT,
    ai_verification_assessment TEXT, -- Before/after repair check (recommendation only)

    -- Classification & Routing (Joined from categories & departments)
    category_id TEXT NOT NULL REFERENCES categories(category_id),
    department_id TEXT NOT NULL REFERENCES departments(department_id),
    assigned_officer TEXT NOT NULL,
    broad_location_taluka TEXT NOT NULL,
    broad_location_locality TEXT NOT NULL,
    geo_lat DOUBLE PRECISION,
    geo_lng DOUBLE PRECISION,
    location_precision TEXT NOT NULL DEFAULT 'TALUKA_CENTROID'
        CHECK (location_precision IN ('EXACT_CIVIC', 'TALUKA_CENTROID')),

    -- Policy & Status Flags (Enforced deterministically from Category Master)
    priority TEXT NOT NULL CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    status TEXT NOT NULL DEFAULT 'Submitted'
        CHECK (status IN ('Submitted', 'In Review', 'In Progress', 'Auto-Resolved', 'Resolved', 'Closed', 'Disputed', 'Escalated')),
    sensitive BOOLEAN NOT NULL,
    identity_hiding BOOLEAN NOT NULL,
    auto_resolution_allowed BOOLEAN NOT NULL,

    -- AI Analysis & Admin Explanation
    ai_summary TEXT NOT NULL,
    ai_explanation TEXT NOT NULL,
    sentiment TEXT,
    confidence_score DOUBLE PRECISION NOT NULL CHECK (confidence_score >= 0.0 AND confidence_score <= 1.0),
    policy_gate_reason TEXT NOT NULL,
    retrieved_case_ids JSONB NOT NULL DEFAULT '[]'::jsonb,

    -- SLA & Proactive Watchdog
    sla_days INTEGER NOT NULL,
    due_at TIMESTAMPTZ NOT NULL,
    sla_risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    sla_alert_status TEXT NOT NULL DEFAULT 'NONE'
        CHECK (sla_alert_status IN ('NONE', 'AT_RISK', 'BREACHED', 'ESCALATED')),

    -- Observability (Mandatory Langfuse Public Trace Link)
    langfuse_trace_id TEXT,
    langfuse_trace_url TEXT,

    -- Resolution & Citizen Dispute Loop
    resolution_actor TEXT NOT NULL DEFAULT 'NOT_RESOLVED'
        CHECK (resolution_actor IN ('NOT_RESOLVED', 'AI_SYSTEM', 'HUMAN_OFFICER')),
    resolution_text TEXT,
    ai_auto_closed BOOLEAN NOT NULL DEFAULT FALSE,
    dispute_reason TEXT,
    dispute_count INTEGER NOT NULL DEFAULT 0,

    -- Embedding for live duplicate clustering
    embedding VECTOR(768),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_grievances_status ON grievances(status);
CREATE INDEX IF NOT EXISTS idx_grievances_dept ON grievances(department_id);
CREATE INDEX IF NOT EXISTS idx_grievances_taluka ON grievances(broad_location_taluka);
CREATE INDEX IF NOT EXISTS idx_grievances_embedding_hnsw
    ON grievances USING hnsw (embedding vector_cosine_ops);

-- ------------------------------------------------------------------------------
-- 6b. Server-Controlled Evidence Media Attachments (Ownership Bound; No Public URLs)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS media_attachments (
    attachment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    uploader_auth_user_id UUID,
    uploader_role TEXT NOT NULL CHECK (uploader_role IN ('citizen', 'officer', 'legacy_unknown')),
    provenance_source TEXT NOT NULL DEFAULT 'authenticated_upload'
        CHECK (provenance_source IN ('authenticated_upload', 'legacy_migration')),
    storage_backend TEXT NOT NULL CHECK (storage_backend IN ('local', 'supabase')),
    object_key TEXT NOT NULL,
    content_type TEXT NOT NULL,
    byte_size INTEGER NOT NULL CHECK (byte_size > 0),
    fingerprint TEXT,
    grievance_id TEXT REFERENCES grievances(grievance_id),
    media_kind TEXT CHECK (media_kind IN ('before', 'after')),
    status TEXT NOT NULL DEFAULT 'UPLOADED'
        CHECK (status IN ('UPLOADED', 'CLAIMING', 'ATTACHED', 'REPLACED', 'PURGING')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    attached_at TIMESTAMPTZ,
    CONSTRAINT chk_media_provenance CHECK (
        (
            provenance_source = 'authenticated_upload'
            AND uploader_auth_user_id IS NOT NULL
            AND uploader_role IN ('citizen', 'officer')
        )
        OR (
            provenance_source = 'legacy_migration'
            AND uploader_auth_user_id IS NULL
            AND uploader_role = 'legacy_unknown'
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_media_grievance_kind ON media_attachments(grievance_id, media_kind);
CREATE UNIQUE INDEX IF NOT EXISTS idx_media_attached_unique
    ON media_attachments(grievance_id, media_kind)
    WHERE status = 'ATTACHED';
CREATE INDEX IF NOT EXISTS idx_media_uploader_active
    ON media_attachments(uploader_auth_user_id, status)
    WHERE status IN ('UPLOADED', 'CLAIMING');
CREATE INDEX IF NOT EXISTS idx_media_cleanup_status
    ON media_attachments(status, updated_at, created_at);
ALTER TABLE media_attachments ENABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------------------------
-- 7. Mock Department Work-Orders & Webhook Dispatches
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS work_orders (
    work_order_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grievance_id TEXT NOT NULL REFERENCES grievances(grievance_id),
    department_id TEXT NOT NULL REFERENCES departments(department_id),
    mock_webhook_id TEXT NOT NULL,
    webhook_payload JSONB NOT NULL,
    dispatch_status TEXT NOT NULL DEFAULT 'SIMULATED_SENT',
    created_by TEXT NOT NULL CHECK (created_by IN ('AI_SYSTEM', 'HUMAN_OFFICER')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------------------------
-- 8. Tamper-Evident Audit Logs (Hash-Chained AI_SYSTEM + Human + Citizen Actions)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    grievance_id TEXT NOT NULL REFERENCES grievances(grievance_id),
    actor TEXT NOT NULL CHECK (actor IN ('AI_SYSTEM', 'HUMAN_OFFICER', 'CITIZEN')),
    agent_or_user_name TEXT NOT NULL,
    model_name TEXT,
    confidence_score DOUBLE PRECISION,
    action TEXT NOT NULL,
    policy_rule_applied TEXT NOT NULL,
    decision_summary TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_grievance ON audit_logs(grievance_id);

-- ------------------------------------------------------------------------------
-- 9. What was told to citizens, or only simulated (app, calls, SMS)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications_outbox (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grievance_id TEXT NOT NULL REFERENCES grievances(grievance_id),
    channel TEXT NOT NULL CHECK (channel IN ('EMAIL_DEMO', 'WHATSAPP_DEMO', 'PUSH', 'CALL')),
    recipient_masked TEXT NOT NULL,
    message_body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'SIMULATED_SENT',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------------------------
-- 9b. Retry Safety and Supervisor Alerts (migration 004)
-- ------------------------------------------------------------------------------
-- A resubmitted complaint returns the first case, even after the server restarts.
CREATE TABLE IF NOT EXISTS submission_keys (
    owner TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    grievance_id TEXT NOT NULL REFERENCES grievances(grievance_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (owner, idempotency_key)
);
ALTER TABLE submission_keys ENABLE ROW LEVEL SECURITY;

-- One update about one case is one message. Old rows keep a NULL key.
ALTER TABLE notifications_outbox ADD COLUMN IF NOT EXISTS dedupe_key TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe ON notifications_outbox(dedupe_key);

-- Deadline alerts wait here until the district supervisor marks them as seen.
CREATE TABLE IF NOT EXISTS supervisor_alerts (
    alert_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grievance_id TEXT NOT NULL REFERENCES grievances(grievance_id),
    level TEXT NOT NULL CHECK (level IN ('ESCALATED', 'BREACHED')),
    reopened_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by TEXT,
    UNIQUE (grievance_id, level, reopened_count)
);
ALTER TABLE supervisor_alerts ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS idx_supervisor_alerts_open ON supervisor_alerts(created_at) WHERE acknowledged_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_work_orders_status ON work_orders(dispatch_status);

-- ------------------------------------------------------------------------------
-- 9b2. Records of the extensions (migration 020)
-- ------------------------------------------------------------------------------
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

-- Extension 1: a new category master can leave out a type that old cases still use. It stays, but takes no new complaint.
ALTER TABLE categories ADD COLUMN IF NOT EXISTS withdrawn BOOLEAN NOT NULL DEFAULT FALSE;

-- ------------------------------------------------------------------------------
-- 9c. The Chat and the Officer's Notes (migration 005)
-- ------------------------------------------------------------------------------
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

-- ------------------------------------------------------------------------------
-- 9d. Officer Logins and Field Work (migration 006)
-- ------------------------------------------------------------------------------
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

-- ------------------------------------------------------------------------------
-- 10. Vector Similarity Search RPC Functions (pgvector)
-- ------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION match_historical_grievances(
    query_embedding VECTOR(768),
    match_count INT DEFAULT 5
)
RETURNS TABLE (
    grievance_id TEXT,
    complaint_text TEXT,
    category_id TEXT,
    category TEXT,
    subcategory TEXT,
    department_id TEXT,
    broad_location_taluka TEXT,
    broad_location_locality TEXT,
    status TEXT,
    resolution_text TEXT,
    citizen_feedback TEXT,
    resolution_actor TEXT,
    similarity DOUBLE PRECISION
)
LANGUAGE sql STABLE
AS $$
    SELECT
        h.grievance_id,
        h.complaint_text,
        h.category_id,
        h.category,
        h.subcategory,
        h.department_id,
        h.broad_location_taluka,
        h.broad_location_locality,
        h.status,
        h.resolution_text,
        h.citizen_feedback,
        h.resolution_actor,
        1 - (h.embedding <=> query_embedding) AS similarity
    FROM historical_grievances h
    WHERE h.embedding IS NOT NULL
    ORDER BY h.embedding <=> query_embedding
    LIMIT match_count;
$$;

CREATE OR REPLACE FUNCTION match_live_grievances(
    query_embedding VECTOR(768),
    taluka_filter TEXT DEFAULT NULL,
    window_days INT DEFAULT 14,
    match_count INT DEFAULT 5
)
RETURNS TABLE (
    grievance_id TEXT,
    english_complaint_text TEXT,
    category_id TEXT,
    broad_location_taluka TEXT,
    broad_location_locality TEXT,
    duplicate_group_id UUID,
    status TEXT,
    created_at TIMESTAMPTZ,
    similarity DOUBLE PRECISION
)
LANGUAGE sql STABLE
AS $$
    SELECT
        g.grievance_id,
        g.english_complaint_text,
        g.category_id,
        g.broad_location_taluka,
        g.broad_location_locality,
        g.duplicate_group_id,
        g.status,
        g.created_at,
        1 - (g.embedding <=> query_embedding) AS similarity
    FROM grievances g
    WHERE g.embedding IS NOT NULL
      AND g.created_at >= NOW() - (window_days || ' days')::INTERVAL
      AND (taluka_filter IS NULL OR LOWER(g.broad_location_taluka) = LOWER(taluka_filter))
    ORDER BY g.embedding <=> query_embedding
    LIMIT match_count;
$$;

-- Matches _QUEUE_ORDER_SQL's deadline tiebreak and the "my tickets" lookup.
CREATE INDEX IF NOT EXISTS idx_grievances_due_at ON grievances(due_at);
CREATE INDEX IF NOT EXISTS idx_grievances_created_at ON grievances(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_grievances_vault ON grievances(vault_id);
