-- Extension 1: a new category master can leave out a type that old cases still use. It stays, but takes no new complaint.
ALTER TABLE categories ADD COLUMN IF NOT EXISTS withdrawn BOOLEAN NOT NULL DEFAULT FALSE;
