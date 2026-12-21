-- This file creates Snip's company, workspace, link and authentication tables.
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
  must_change_password boolean NOT NULL DEFAULT false,  -- for later
  temp_expires_at      timestamptz,                     -- for later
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
  is_bot     boolean NOT NULL DEFAULT false
);

CREATE INDEX ON clicks (link_id, clicked_at);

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
