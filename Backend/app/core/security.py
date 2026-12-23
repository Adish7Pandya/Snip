import hashlib
import secrets
import time

import bcrypt
import jwt
from fastapi import Cookie, HTTPException, Response

from app.core.config import JWT_SECRET as SECRET  # signs the JWT
from app.core.database import pool

# How long one login lasts.
MINUTES = 30


# ---------- hashing ----------
def sha(text):
    # for the JWT saved in sessions: we save the hash, not the real value
    return hashlib.sha256(text.encode()).hexdigest()


def hash_password(password):
    # slow on purpose, with a random salt
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password, saved_hash):
    return bcrypt.checkpw(password.encode(), saved_hash.encode())


# ---------- JWT ----------
def start_session(response: Response, user_id):
    # used by all three logins: password, OTP and magic link
    token = jwt.encode(
        {
            "sub": str(user_id),                      # who
            "exp": int(time.time()) + MINUTES * 60,   # until when
            "jti": secrets.token_hex(8),              # makes each token unique
        },
        SECRET,
        algorithm="HS256",
    )
    # Refuse disabled accounts, and remember the session so logout can cancel it.
    with pool.connection() as db:
        user = db.execute("SELECT disabled_at FROM users WHERE id = %s",
                          (user_id,)).fetchone()
        if user["disabled_at"]:
            raise HTTPException(403, "account disabled")
        # saving the token's hash lets us cancel it (logout)
        db.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) "
            "VALUES (%s, %s, now() + make_interval(mins => %s))",
            (sha(token), user_id, MINUTES),
        )
    # httponly: JavaScript can't read it. Add secure=True when on HTTPS
    response.set_cookie("token", token, httponly=True, samesite="lax")
    return {"message": "logged in"}


def current_user(token: str = Cookie("")):
    # check 1: is the JWT really ours and not expired?
    try:
        jwt.decode(token, SECRET, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "not logged in")

    # check 2: is it still active (not logged out, user not disabled)?
    with pool.connection() as db:
        user = db.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.expires_at > now() "
            "AND u.disabled_at IS NULL",
            (sha(token),),
        ).fetchone()
    if not user:
        raise HTTPException(401, "not logged in")
    return user
