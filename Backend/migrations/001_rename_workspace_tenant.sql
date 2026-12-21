-- Preserve company rows while separating projects into real workspaces.
-- Run this once against databases created from the old workspace schema.

BEGIN;

ALTER TABLE workspaces RENAME TO companies;
ALTER TABLE companies RENAME CONSTRAINT workspaces_pkey TO companies_pkey;
ALTER TABLE companies RENAME CONSTRAINT workspaces_domain_key TO companies_domain_key;
ALTER TABLE users RENAME COLUMN workspace_id TO company_id;

CREATE TABLE workspaces (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id uuid NOT NULL REFERENCES companies ON DELETE CASCADE,
  name       text NOT NULL,
  description text NOT NULL DEFAULT '',
  archived_at timestamptz,
  created_by uuid REFERENCES users,
  created_at timestamptz NOT NULL DEFAULT now()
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
  company_id   uuid NOT NULL REFERENCES companies ON DELETE CASCADE,
  workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
  owner_id     uuid NOT NULL REFERENCES users,
  code         text NOT NULL UNIQUE,
  destination  text NOT NULL,
  title        text NOT NULL DEFAULT '',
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
CREATE INDEX ON link_shares (user_id);
CREATE INDEX ON workspace_members (user_id);

COMMIT;
