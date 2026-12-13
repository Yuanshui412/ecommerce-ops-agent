-- Section 8: ticket expiry for approval gate
-- Non-P0 rule: expires_at = created_at + 7 days (see design.md §51)

ALTER TABLE merchant.execution_tickets
  ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ;

UPDATE merchant.execution_tickets
SET expires_at = created_at + INTERVAL '7 days'
WHERE expires_at IS NULL;

ALTER TABLE merchant.execution_tickets
  ALTER COLUMN expires_at SET DEFAULT (NOW() + INTERVAL '7 days');
