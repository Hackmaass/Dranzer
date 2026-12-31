-- Matches _QUEUE_ORDER_SQL's deadline tiebreak and the "my tickets" lookup.
CREATE INDEX IF NOT EXISTS idx_grievances_due_at ON grievances(due_at);
CREATE INDEX IF NOT EXISTS idx_grievances_created_at ON grievances(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_grievances_vault ON grievances(vault_id);
