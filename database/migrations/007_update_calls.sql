-- Outgoing update calls have their own channel. The version before this one keeps working with the new rule.
ALTER TABLE notifications_outbox DROP CONSTRAINT IF EXISTS notifications_outbox_channel_check;
ALTER TABLE notifications_outbox ADD CONSTRAINT notifications_outbox_channel_check
    CHECK (channel IN ('EMAIL_DEMO', 'WHATSAPP_DEMO', 'PUSH', 'CALL'));
