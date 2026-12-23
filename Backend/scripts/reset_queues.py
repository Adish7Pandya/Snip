"""Delete the queues whose delays come from env, so they can be redeclared.

RabbitMQ refuses to redeclare a queue with a different x-message-ttl.
Run this after changing EMAIL_RETRY_DELAYS_MS (or TRASH_ERASE_DELAY_SECONDS):

    python -m scripts.reset_queues

Stop the workers first, then start them again afterwards.
"""

from app.core import queue

QUEUES_TO_DELETE = (list(queue.EMAIL_RETRY_QUEUES) + list(queue.REPORT_RETRY_QUEUES)
                    + [queue.TRASH_DELAY_QUEUE])


def main():
    """Delete each queue; messages waiting in them are lost."""
    channel = queue.connect()
    for name in QUEUES_TO_DELETE:
        channel.queue_delete(queue=name)
        print(f"deleted {name}")


if __name__ == "__main__":
    main()
