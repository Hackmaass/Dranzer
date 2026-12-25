-- Verified citizen accounts, private evidence media, and queue indexes.

CREATE TABLE IF NOT EXISTS citizen_accounts (
    auth_user_id UUID PRIMARY KEY,
    phone_lookup_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE citizen_accounts ENABLE ROW LEVEL SECURITY;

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
