-- The complete Snip schema. Run it once on an empty database.
-- Companies own users; workspaces are separate groups within a company.

CREATE TABLE companies (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name       text NOT NULL,
  domain     text NOT NULL UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id            uuid NOT NULL REFERENCES companies ON DELETE CASCADE,
  full_name            text NOT NULL,
  email                text NOT NULL UNIQUE,
  password_hash        text NOT NULL,
  role                 text NOT NULL
    CHECK (role IN ('admin','coordinator','member','viewer')),
  email_verified_at    timestamptz,
  disabled_at          timestamptz,
  google_sub           text UNIQUE,   -- Google's id for this person
  created_at           timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE workspaces (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id  uuid NOT NULL REFERENCES companies ON DELETE CASCADE,
  name        text NOT NULL,
  description text NOT NULL DEFAULT '',
  archived_at timestamptz,
  created_by  uuid REFERENCES users,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE workspace_members (
  workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
  user_id      uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  role         text NOT NULL CHECK (role IN ('coordinator','member','viewer')),
  added_by     uuid REFERENCES users,
  added_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE links (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
  owner_id     uuid NOT NULL REFERENCES users,
  code         text NOT NULL UNIQUE,
  destination  text NOT NULL,
  title        text NOT NULL DEFAULT '',
  deleted_at   timestamptz,
  deleted_by   uuid REFERENCES users ON DELETE SET NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE link_shares (
  link_id    uuid NOT NULL REFERENCES links ON DELETE CASCADE,
  user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  shared_by  uuid NOT NULL REFERENCES users,
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (link_id, user_id)
);

CREATE INDEX ON links (workspace_id);
CREATE INDEX ON links (owner_id);
CREATE INDEX ON links (deleted_at) WHERE deleted_at IS NOT NULL;
CREATE INDEX ON link_shares (user_id);
CREATE INDEX ON workspace_members (user_id);

CREATE TABLE clicks (
  id         bigserial PRIMARY KEY,
  link_id    uuid NOT NULL REFERENCES links ON DELETE CASCADE,
  clicked_at timestamptz NOT NULL DEFAULT now(),
  referrer   text,
  device     text NOT NULL DEFAULT 'desktop',
  ip_hash    text NOT NULL,
  is_bot     boolean NOT NULL DEFAULT false,
  event_id   text  -- id of the RabbitMQ message that carried this click
);

CREATE INDEX ON clicks (link_id, clicked_at);
CREATE UNIQUE INDEX clicks_event_id_key ON clicks (event_id);

CREATE TABLE email_codes (
  user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  purpose    text NOT NULL CHECK (purpose IN ('otp','magic','reset')),
  code_hash  text NOT NULL,
  attempts   int  NOT NULL DEFAULT 0,
  sent_at    timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  PRIMARY KEY (user_id, purpose)
);

CREATE INDEX ON email_codes (code_hash);

CREATE TABLE sessions (
  token_hash text PRIMARY KEY,
  user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);

CREATE INDEX ON sessions (user_id);

CREATE TABLE rate_limits (
  key          text NOT NULL,
  window_start timestamptz NOT NULL,
  hits         integer NOT NULL DEFAULT 0,
  PRIMARY KEY (key, window_start)
);

CREATE INDEX ON rate_limits (window_start);

CREATE TABLE invites (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  token_hash  text NOT NULL UNIQUE,
  expires_at  timestamptz NOT NULL,
  used_at     timestamptz,
  revoked_at  timestamptz
);

CREATE INDEX ON invites (user_id);

-- Every consumer claims an event here before doing its work.
CREATE TABLE processed_events (
  consumer     text NOT NULL,
  event_id     text NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer, event_id)
);

-- Report requests are created fast and built later by the report worker.
CREATE TABLE reports (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id   uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
  requested_by   uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  file_format    text NOT NULL CHECK (file_format IN ('pdf', 'csv')),
  date_from      date NOT NULL,
  date_to        date NOT NULL,
  status         text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'running', 'ready', 'failed')),
  progress       integer NOT NULL DEFAULT 0,
  file_key       text,
  error          text,
  idempotency_key text,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  expires_at     timestamptz NOT NULL DEFAULT now() + interval '7 days'
);

CREATE INDEX reports_requested_by_created_idx
  ON reports (requested_by, created_at DESC);
CREATE INDEX reports_idempotency_key_idx
  ON reports (requested_by, idempotency_key, created_at DESC);

-- Notifications are read on the Notifications page; there is no live push.
CREATE TABLE notifications (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  event_id   text NOT NULL UNIQUE,  -- one event makes one notification
  type       text NOT NULL,
  body       text NOT NULL,
  link       text,
  read_at    timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX notifications_user_read_idx
  ON notifications (user_id, read_at, created_at DESC);

CREATE TABLE notification_prefs (
  user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  event_type text NOT NULL,
  in_app     boolean NOT NULL DEFAULT true,
  email      boolean NOT NULL DEFAULT true,
  PRIMARY KEY (user_id, event_type)
);

-- What each email is. Priority is not stored: the template decides it.
CREATE TABLE emails (
  event_id   text PRIMARY KEY,
  company_id uuid REFERENCES companies ON DELETE CASCADE,
  template   text NOT NULL,
  recipient  text NOT NULL,
  payload    jsonb  -- saved email data for Retry; empty for codes and tokens
);

CREATE INDEX emails_company_idx ON emails (company_id);

-- One row per SMTP attempt so the admin can see retries and failures.
CREATE TABLE email_attempts (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id        text NOT NULL REFERENCES emails ON DELETE CASCADE,
  attempt         integer NOT NULL,
  status          text NOT NULL
    CHECK (status IN ('sent', 'retrying', 'failed')),
  last_response   text,
  next_attempt_at timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (event_id, attempt)
);

CREATE TABLE audit_log (
  id         bigserial PRIMARY KEY,
  company_id uuid NOT NULL REFERENCES companies ON DELETE CASCADE,
  event_id   text NOT NULL,
  actor_id   uuid REFERENCES users ON DELETE SET NULL,
  action     text NOT NULL,
  details    jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX audit_log_event_idx ON audit_log (event_id);
CREATE INDEX audit_log_company_created_idx
  ON audit_log (company_id, created_at DESC);
