"""Turn an email job from the queue into a recipient, subject and body."""

from app.core.config import FRONTEND_URL
from app.services.codes import MINUTES


def render_invite(payload):
    """Build the invite email from the invite token."""
    link = f"{FRONTEND_URL}/invite/accept?token={payload.get('token')}"
    return (
        payload.get("email"),
        "Your Snip invite",
        f"Accept your invitation:\n{link}\n\n"
        "This invite works once and expires in 24 hours.",
    )


def render_link_shared(payload):
    """Build the email that tells someone a link was shared with them."""
    return (
        payload.get("shared_with_email"),
        "A Snip link was shared with you",
        f"Hi {payload.get('shared_with_name', 'there')},\n\n"
        f"{payload.get('shared_by_name', 'Someone')} shared "
        f"\"{payload.get('link_title', 'a link')}\" with you.\n\n"
        f"Open Snip: {FRONTEND_URL}/home\n",
    )


def render_report_ready(payload):
    """Build the email that says a report can be downloaded."""
    return (
        payload.get("requested_by_email"),
        "Your Snip report is ready",
        "Your report is ready to download.\n\n"
        f"Download: {FRONTEND_URL}/home\n",
    )


def render_otp(payload):
    """Build the sign-in code email."""
    return (
        payload.get("email"),
        f"{payload.get('code')} is your Snip verification code",
        f"Your code: {payload.get('code')}\n\n"
        f"It works once and expires in {MINUTES['otp']} minutes.\n"
        "Didn't ask for it? Ignore this email.",
    )


def render_magic_link(payload):
    """Build the one-time sign-in link email."""
    link = f"{FRONTEND_URL}/magic?token={payload.get('token')}"
    return (
        payload.get("email"),
        "Your Snip sign-in link",
        f"Click to sign in:\n{link}\n\n"
        f"It works once and expires in {MINUTES['magic']} minutes.\n"
        "Didn't ask for it? Ignore this email.",
    )


def render_password_reset(payload):
    """Build the password reset link email."""
    link = f"{FRONTEND_URL}/reset?token={payload.get('token')}"
    return (
        payload.get("email"),
        "Reset your Snip password",
        f"Choose a new password here:\n{link}\n\n"
        f"It works once and expires in {MINUTES['reset']} minutes.\n"
        "Didn't ask for it? Ignore this email, your password stays the same.",
    )


def render_digest(payload):
    """Build a low-priority digest email."""
    return (
        payload.get("email"),
        "Your Snip digest",
        "Here is your Snip activity digest.\n\n"
        f"Open Snip: {FRONTEND_URL}/home\n",
    )


# Each template name maps to the function that renders it.
RENDERERS = {
    "invite": render_invite,
    "link.shared": render_link_shared,
    "report.ready": render_report_ready,
    "otp": render_otp,
    "magic_link": render_magic_link,
    "password.reset": render_password_reset,
    "digest": render_digest,
}


def render_email(template, payload):
    """Return (to, subject, body) for a template, or None if we don't know it."""
    render = RENDERERS.get(template)
    if render is None:
        return None
    return render(payload)
