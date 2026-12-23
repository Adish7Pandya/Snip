import smtplib
from email.message import EmailMessage

from app.core import config
from app.services.codes import MINUTES


def send_mail(to, subject, body):
    # Best-effort send used by FastAPI background tasks.
    try:
        send_mail_strict(to, subject, body)
    except Exception as error:  # includes every smtplib/network error
        print(f"could not send mail to {to}: {error}", flush=True)


def send_mail_strict(to, subject, body):
    # The worker uses this so delivery failures can be retried.
    # Debug switch: skip the real SMTP call so a 500-email test is harmless.
    if config.SMTP_DRY_RUN:
        return

    # Build a plain-text message.
    msg = EmailMessage()
    msg["From"] = config.MAIL_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)  # plain text; an HTML version can be added later

    # 10 s timeout so a stuck mail server cannot freeze the worker.
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as smtp:
        if config.SMTP_USER:  # a real provider needs TLS and a login
            smtp.starttls()
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(msg)


# ---------- the three emails ----------
def send_otp(email, code):
    send_mail(
        email,
        f"{code} is your Snip verification code",
        f"Your code: {code}\n\n"
        f"It works once and expires in {MINUTES['otp']} minutes.\n"
        "Didn't ask for it? Ignore this email.",
    )


def send_magic_link(email, token):
    link = f"{config.FRONTEND_URL}/magic?token={token}"
    send_mail(
        email,
        "Your Snip sign-in link",
        f"Click to sign in:\n{link}\n\n"
        f"It works once and expires in {MINUTES['magic']} minutes.\n"
        "Didn't ask for it? Ignore this email.",
    )


def send_reset_link(email, token):
    link = f"{config.FRONTEND_URL}/reset?token={token}"
    send_mail(
        email,
        "Reset your Snip password",
        f"Choose a new password here:\n{link}\n\n"
        f"It works once and expires in {MINUTES['reset']} minutes.\n"
        "Didn't ask for it? Ignore this email, your password stays the same.",
    )


def send_invite(email, token):
    link = f"{config.FRONTEND_URL}/invite/accept?token={token}"
    send_mail(
        email,
        "Your Snip invite",
        f"Accept your invitation:\n{link}\n\n"
        "This invite works once and expires in 24 hours.",
    )
