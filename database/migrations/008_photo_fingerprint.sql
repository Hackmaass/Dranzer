-- A tiny grey picture of each photo, to see when an old photo is sent as proof of a new repair.
-- The version before this one keeps working: it does not fill the column.
ALTER TABLE media_attachments ADD COLUMN IF NOT EXISTS fingerprint TEXT;
