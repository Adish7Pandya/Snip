"""Put an email job on the email.send queue."""

from app.core import queue
from app.core.queue import EMAIL_QUEUE, safe_publish

# Sign-in and password emails jump the queue; digests and reports wait.
PRIORITY_SECURITY = 9
PRIORITY_BULK = 1

# These emails can never be switched off in notification preferences.
SECURITY_TEMPLATES = {"otp", "magic_link", "password.reset"}

# These emails carry a code or a sign-in token, so their data is never saved.
SECRET_TEMPLATES = SECURITY_TEMPLATES | {"invite"}


def priority_for(template):
    """Security emails jump the queue; everything else waits its turn."""
    return PRIORITY_SECURITY if template in SECURITY_TEMPLATES else PRIORITY_BULK


@safe_publish
def queue_email(template, payload, priority=1):
    """Publish one email job; returns True if queued, False if RabbitMQ is down."""
    # We publish straight to the queue (not snip.events) so secrets such as
    # invite tokens are not copied into the audit log by the audit worker.
    queue.publish("", EMAIL_QUEUE, template, payload, priority=priority)


def queue_or_send(template, payload, fallback, fallback_args):
    """Publish a priority-9 email; if RabbitMQ is down, send it inline instead."""
    # Sign-in must keep working even when the broker is down.
    if not queue_email(template, payload, priority=PRIORITY_SECURITY):
        fallback(*fallback_args)


def queue_security_email(template, payload, tasks, fallback, *fallback_args):
    """Queue a security email after the HTTP reply, so reply timing never leaks."""
    tasks.add_task(queue_or_send, template, payload, fallback, fallback_args)
