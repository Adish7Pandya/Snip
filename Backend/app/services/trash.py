"""Start the delayed-erase countdown for a link moved to Trash."""

from app.core import queue
from app.core.queue import safe_publish


@safe_publish
def publish_trash_message(company_id, link_id, deleted_at):
    """Publish a message that comes back to trash.erase after the TTL."""
    # The message carries deleted_at so the worker can tell this Trash visit
    # from an earlier one. A broker problem must not stop the delete itself,
    # which is why safe_publish returns False instead of raising.
    payload = {
        "company_id": str(company_id),
        "link_id": str(link_id),
        "deleted_at": deleted_at.isoformat(),
    }
    queue.publish(queue.DELAY_EXCHANGE, queue.TRASH_DELAY_QUEUE, "link.trashed", payload)
