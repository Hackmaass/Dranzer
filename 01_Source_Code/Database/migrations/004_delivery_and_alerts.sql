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
