BEGIN;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM links l
    JOIN workspaces w ON w.id = l.workspace_id
    WHERE l.company_id <> w.company_id
  ) THEN
    RAISE EXCEPTION
      'Cannot drop links.company_id: some links have a company different from their workspace';
  END IF;
END
$$;

ALTER TABLE links DROP COLUMN company_id;

COMMIT;
