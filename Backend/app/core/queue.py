"""Small RabbitMQ helper shared by the API and the Module 4 workers."""

import json
import logging
import secrets
import threading
import time
from datetime import datetime, timezone
from functools import wraps

import pika

from app.core.config import RABBITMQ_URL

CLICKS_EXCHANGE = "snip.clicks"
EVENTS_EXCHANGE = "snip.events"

CLICKS_QUEUE = "clicks.write"
EMAIL_QUEUE = "email.send"

EMAIL_RETRY_10S = "email.retry.10s"
EMAIL_RETRY_1M = "email.retry.1m"
EMAIL_RETRY_10M = "email.retry.10m"
EMAIL_RETRY_QUEUES = (EMAIL_RETRY_10S, EMAIL_RETRY_1M, EMAIL_RETRY_10M)
NOTIFY_QUEUE = "notify.inapp"
AUDIT_QUEUE = "audit.write"
REPORTS_QUEUE = "reports.build"

DELAY_EXCHANGE = "snip.delay"
TRASH_DELAY_QUEUE = "trash.delay"
TRASH_ERASE_QUEUE = "trash.erase"

REPORT_RETRY_30S = "report.retry.30s"
REPORT_RETRY_2M = "report.retry.2m"
REPORT_RETRY_10M = "report.retry.10m"
REPORT_RETRY_QUEUES = (REPORT_RETRY_30S, REPORT_RETRY_2M, REPORT_RETRY_10M)

logger = logging.getLogger(__name__)

ULID_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_thread_local = threading.local()


# ---------- connection helpers ----------
def connect():
    """Return this thread's confirmed channel, opening one if needed."""
    channel = getattr(_thread_local, "channel", None)
    if channel is not None and channel.is_open:
        return channel

    # Short timeouts keep a broker outage from slowing down HTTP requests.
    params = pika.URLParameters(RABBITMQ_URL)
    params.socket_timeout = 1
    params.blocked_connection_timeout = 1
    params.connection_attempts = 1
    params.retry_delay = 0
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    # Ask the broker to confirm every publish, so we know the message was stored.
    channel.confirm_delivery()

    # pika's blocking connection is not thread-safe, so each thread gets its own.
    _thread_local.connection = connection
    _thread_local.channel = channel
    return channel


def new_ulid():
    """Build a sortable 26-character ID from milliseconds and random bits."""
    value = (int(time.time() * 1000) << 80) | secrets.randbits(80)
    return "".join(
        ULID_ALPHABET[(value >> (5 * index)) & 31]
        for index in range(25, -1, -1)
    )


# ---------- topology ----------
def dead_letter_name(queue_name):
    """Give every work queue a simple, predictable dead-letter queue name."""
    return "email.dlq" if queue_name == EMAIL_QUEUE else f"{queue_name}.dlq"


def declare_dead_letter_route(channel, queue_name):
    """Declare the exchange and queue that hold messages which gave up retrying."""
    name = dead_letter_name(queue_name)
    channel.exchange_declare(exchange=name, exchange_type="direct", durable=True)
    channel.queue_declare(queue=name, durable=True)
    channel.queue_bind(queue=name, exchange=name, routing_key=queue_name)
    return name


def declare_work_queue(channel, queue_name, extra_arguments=None):
    """Declare a durable work queue that dead-letters to its own DLQ."""
    # Rejected or expired messages are redirected to this queue's own dead-letter queue.
    arguments = {
        "x-dead-letter-exchange": declare_dead_letter_route(channel, queue_name),
        "x-dead-letter-routing-key": queue_name,
    }
    arguments.update(extra_arguments or {})
    channel.queue_declare(queue=queue_name, durable=True, arguments=arguments)


def declare_retry_queue(channel, queue_name, delay_ms, destination_queue):
    """Declare a delay queue whose expired messages return to a work queue."""
    channel.queue_declare(
        queue=queue_name,
        durable=True,
        arguments={
            "x-message-ttl": delay_ms,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": destination_queue,
        },
    )


def declare_topology():
    """Declare all exchanges, queues, bindings and dead letters in code."""
    channel = connect()
    channel.exchange_declare(
        exchange=CLICKS_EXCHANGE, exchange_type="direct", durable=True
    )
    channel.exchange_declare(
        exchange=EVENTS_EXCHANGE, exchange_type="topic", durable=True
    )

    # Work queues: each one gets its own dead-letter queue for messages that give up.
    declare_work_queue(channel, CLICKS_QUEUE)
    declare_work_queue(channel, EMAIL_QUEUE, {"x-max-priority": 10})
    declare_work_queue(channel, NOTIFY_QUEUE)
    declare_work_queue(channel, AUDIT_QUEUE)
    declare_work_queue(channel, REPORTS_QUEUE)
    declare_work_queue(channel, TRASH_ERASE_QUEUE)

    # Nobody consumes trash.delay: messages just wait for the TTL, then
    # RabbitMQ dead-letters them into trash.erase.
    from app.core.config import TRASH_ERASE_DELAY_SECONDS

    channel.exchange_declare(
        exchange=DELAY_EXCHANGE, exchange_type="direct", durable=True
    )
    declare_retry_queue(
        channel, TRASH_DELAY_QUEUE, TRASH_ERASE_DELAY_SECONDS * 1000, TRASH_ERASE_QUEUE
    )
    channel.queue_bind(
        queue=TRASH_DELAY_QUEUE, exchange=DELAY_EXCHANGE, routing_key=TRASH_DELAY_QUEUE
    )

    # Email retry delays come from env so the same code works fast in tests.
    from app.core.config import EMAIL_RETRY_DELAYS_MS

    # Fill any missing delay with the default, so a short env value still works.
    email_delays = list(EMAIL_RETRY_DELAYS_MS) + [10_000, 60_000, 600_000]
    for queue_name, delay_ms in zip(
        ("email.retry.10s", "email.retry.1m", "email.retry.10m"), email_delays[:3]
    ):
        declare_retry_queue(channel, queue_name, delay_ms, EMAIL_QUEUE)

    # Report retry delays come from env so the same code works fast in tests.
    from app.core.config import REPORT_RETRY_DELAYS_MS

    delays = list(REPORT_RETRY_DELAYS_MS) + [30_000, 120_000, 600_000]
    for queue_name, delay_ms in zip(REPORT_RETRY_QUEUES, delays[:3]):
        declare_retry_queue(channel, queue_name, delay_ms, REPORTS_QUEUE)

    channel.queue_bind(
        queue=CLICKS_QUEUE,
        exchange=CLICKS_EXCHANGE,
        routing_key="click.recorded",
    )
    # Events published to snip.events are routed to queues by their key.
    for routing_key in ("user.*", "password.*", "report.ready", "link.shared"):
        channel.queue_bind(
            queue=EMAIL_QUEUE, exchange=EVENTS_EXCHANGE, routing_key=routing_key
        )
    for routing_key in ("#.shared", "report.ready", "link.spike"):
        channel.queue_bind(
            queue=NOTIFY_QUEUE, exchange=EVENTS_EXCHANGE, routing_key=routing_key
        )
    channel.queue_bind(
        queue=AUDIT_QUEUE, exchange=EVENTS_EXCHANGE, routing_key="#"
    )
    

# ---------- publishing ----------
def publish(exchange, routing_key, event_type, payload, priority=None, event_id=None, headers=None):
    """Publish one persistent JSON envelope and return it with its ULID."""
    # Every message uses the same envelope, so consumers can rely on event_id.
    envelope = {
        "event_id": event_id or new_ulid(),
        "type": event_type,
        "company_id": payload.get("company_id"),
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }
    # Persistent (delivery_mode 2) so messages survive a broker restart.
    properties = pika.BasicProperties(
        content_type="application/json",
        delivery_mode=2,
        priority=priority,
        headers=headers,
    )

    channel = connect()
    # mandatory=True makes the broker complain if no queue would receive it.
    channel.basic_publish(
        exchange=exchange,
        routing_key=routing_key,
        body=json.dumps(envelope).encode("utf-8"),
        properties=properties,
        mandatory=True,
    )
    return envelope


# ---------- decorators: shared error handling for RabbitMQ code ----------
def rabbit_consumer(handler):
    """Decorator for a worker callback: decide what happens when it fails.

    - A broken message (missing field, bad JSON/date) goes to the dead-letter queue,
      because trying it again can never work.
    - Any other error (database down, bug) puts the message back to try again.
    The handler itself is only responsible for the happy path and for acking.
    """

    @wraps(handler)
    def wrapper(channel, method, *rest):
        try:
            handler(channel, method, *rest)
        except (KeyError, ValueError):
            logger.exception("Bad message in %s; sending to the dead-letter queue", handler.__module__)
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        except Exception:
            logger.exception("%s failed; putting the message back", handler.__module__)
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

    return wrapper


def safe_publish(function):
    """Decorator for a publishing helper: a broker problem must not break the request.

    Returns True when the message was published, False when RabbitMQ failed
    (the error is logged so we can fix it or backfill later).
    """

    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            function(*args, **kwargs)
            return True
        except Exception:
            logger.exception("Could not publish in %s", function.__name__)
            return False

    return wrapper
