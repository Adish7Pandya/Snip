import hashlib
import hmac
import secrets

from app.core.config import JWT_SECRET

# one row per user per purpose: otp = 6 digits, magic = sign-in link, reset = password link
MINUTES = {"otp": 10, "magic": 10, "reset": 30}
MAX_TRIES = 5  # wrong OTP guesses allowed


def hash_code(code):
    # only 1 million possible OTPs, so a plain hash is easy to crack.
    # mixing in a secret key makes the saved hash useless without it
    return hmac.new(JWT_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()


def new_otp():
    return f"{secrets.randbelow(1000000):06}"  # like 048213


def new_token():
    return secrets.token_urlsafe(32)  # 43 characters, impossible to guess


def save_code(db, user_id, purpose, code):
    # a new code replaces the old one of the same purpose.
    # the WHERE makes people wait 60 seconds between emails, so nobody can
    # flood an inbox. returns True if saved (send the mail), False if too soon
    row = db.execute(
        "INSERT INTO email_codes (user_id, purpose, code_hash, expires_at) "
        "VALUES (%s, %s, %s, now() + make_interval(mins => %s)) "
        "ON CONFLICT (user_id, purpose) DO UPDATE SET "
        "code_hash = EXCLUDED.code_hash, attempts = 0, sent_at = now(), "
        "expires_at = EXCLUDED.expires_at "
        "WHERE email_codes.sent_at < now() - interval '60 seconds' "
        "RETURNING user_id",
        (user_id, purpose, hash_code(code), MINUTES[purpose]),
    ).fetchone()
    return row is not None


def check_otp(db, email, code):
    # Read the OTP first so expired and too-many-attempt codes can be
    # returned to the caller with a different result.
    row = db.execute(
        "SELECT c.user_id, c.code_hash, c.attempts, "
        "(c.expires_at <= now()) AS expired "
        "FROM email_codes c JOIN users u ON u.id = c.user_id "
        "WHERE u.email = %s AND c.purpose = 'otp'",
        (email.lower(),),
    ).fetchone()

    if not row:
        return "invalid", None

    if row["expired"]:
        db.execute("DELETE FROM email_codes WHERE user_id = %s AND purpose = 'otp'",
                   (row["user_id"],))
        return "expired", None

    # AC2: after MAX_TRIES wrong guesses the code is dead, even if the next one is correct.
    if row["attempts"] >= MAX_TRIES:
        db.execute("DELETE FROM email_codes WHERE user_id = %s AND purpose = 'otp'",
                   (row["user_id"],))
        return "invalidated", None

    # A correct code is accepted before counting a wrong attempt.
    if hmac.compare_digest(row["code_hash"], hash_code(code)):
        db.execute("DELETE FROM email_codes WHERE user_id = %s AND purpose = 'otp'",
                   (row["user_id"],))
        return "ok", row["user_id"]

    db.execute("UPDATE email_codes SET attempts = attempts + 1 "
               "WHERE user_id = %s AND purpose = 'otp'",
               (row["user_id"],))
    return "wrong", None


def use_token(db, purpose, token):
    # for links: the token is long, so no try-counting needed.
    # deleting the row while reading it makes the link work only once
    row = db.execute(
        "DELETE FROM email_codes WHERE purpose = %s AND code_hash = %s "
        "AND expires_at > now() RETURNING user_id",
        (purpose, hash_code(token)),
    ).fetchone()
    return row["user_id"] if row else None

