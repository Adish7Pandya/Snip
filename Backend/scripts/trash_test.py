"""AC22 demo: links in Trash are erased by a delayed message.

Start the erase worker first, with a short delay:
    TRASH_ERASE_DELAY_SECONDS=5   (in .env; run scripts.reset_queues if it changed)
    python -m app.workers.erase_worker
Then run:
    python -m scripts.trash_test
"""

import secrets
import time

from app.core import queue
from app.core.database import pool
from app.services.trash import publish_trash_message

DELAY = 5  # must match TRASH_ERASE_DELAY_SECONDS in .env


def find_owner():
    """Pick any existing workspace and one user from its company."""
    with pool.connection() as db:
        return db.execute(
            "SELECT w.id AS workspace_id, w.company_id, u.id AS owner_id "
            "FROM workspaces w JOIN users u ON u.company_id = w.company_id LIMIT 1"
        ).fetchone()


def make_link(owner, name):
    """Insert a throwaway link and return its id."""
    with pool.connection() as db:
        row = db.execute(
            "INSERT INTO links (workspace_id, owner_id, code, destination, title) "
            "VALUES (%s, %s, %s, 'https://example.com', %s) RETURNING id",
            (owner["workspace_id"], owner["owner_id"], "t" + secrets.token_hex(4), name),
        ).fetchone()
    return row["id"]


def move_to_trash(owner, link_id):
    """Do what DELETE /links/{id} does: set deleted_at, then publish."""
    with pool.connection() as db:
        row = db.execute(
            "UPDATE links SET deleted_at = now() WHERE id = %s RETURNING deleted_at",
            (link_id,),
        ).fetchone()
    publish_trash_message(owner["company_id"], link_id, row["deleted_at"])


def restore(link_id):
    """Do what POST /links/{id}/restore does: clear deleted_at."""
    with pool.connection() as db:
        db.execute("UPDATE links SET deleted_at = NULL WHERE id = %s", (link_id,))


def exists(link_id):
    """Return True if the link row is still in the database."""
    with pool.connection() as db:
        row = db.execute("SELECT 1 FROM links WHERE id = %s", (link_id,)).fetchone()
    return row is not None


def check(label, actual, expected):
    """Print PASS or FAIL for one expectation."""
    print(f"{'PASS' if actual == expected else 'FAIL'}: {label} (exists={actual})")


def main():
    """Run the A, B and C scenarios on one timeline (about 12 seconds)."""
    queue.connect()
    queue.declare_topology()
    owner = find_owner()
    link_a, link_b, link_c = (make_link(owner, n) for n in ("A", "B", "C"))

    move_to_trash(owner, link_a)  # t=0
    move_to_trash(owner, link_b)
    move_to_trash(owner, link_c)  # first delete of C, message 1 fires at t=5
    time.sleep(1)
    restore(link_b)  # B comes back within the delay
    restore(link_c)
    time.sleep(1)
    move_to_trash(owner, link_c)  # t=2: second delete of C, message 2 fires at t=7

    time.sleep(DELAY - 2 + 1.5)  # t=5.5: after message 1 for A, B and C
    check("A erased after its delay", exists(link_a), False)
    check("B restored in time, still there", exists(link_b), True)
    check("C survives the FIRST message", exists(link_c), True)

    time.sleep(3)  # t=8.5: after message 2
    check("C erased after its SECOND delay", exists(link_c), False)

    with pool.connection() as db:  # tidy up the test link that should remain
        db.execute("DELETE FROM links WHERE id = %s", (link_b,))


if __name__ == "__main__":
    main()
