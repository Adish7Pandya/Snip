BEGIN;

ALTER TABLE links ADD COLUMN IF NOT EXISTS deleted_at timestamptz;
ALTER TABLE links ADD COLUMN IF NOT EXISTS deleted_by uuid
  REFERENCES users ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS links_deleted_at_idx
  ON links (deleted_at) WHERE deleted_at IS NOT NULL;

CREATE TABLE IF NOT EXISTS clicks (
  id         bigserial PRIMARY KEY,
  link_id    uuid NOT NULL REFERENCES links ON DELETE CASCADE,
  clicked_at timestamptz NOT NULL DEFAULT now(),
  referrer   text,
  device     text NOT NULL DEFAULT 'desktop',
  ip_hash    text NOT NULL,
  is_bot     boolean NOT NULL DEFAULT false
);

CREATE INDEX IF NOT EXISTS clicks_link_clicked_at_idx
  ON clicks (link_id, clicked_at);

COMMIT;
