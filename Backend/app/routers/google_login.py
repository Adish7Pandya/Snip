import base64
import hashlib
import logging
import os
import secrets
import time
from functools import lru_cache
from urllib.parse import urlencode

import jwt
import requests
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.core.config import FRONTEND_URL
from app.core.database import pool
from app.core.security import SECRET, start_session

router = APIRouter(prefix="/auth/google")
logger = logging.getLogger(__name__)

DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}


def settings():
    # these come from the Google Cloud console (see .env.example)
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise HTTPException(503, "Google login is not configured")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI",
                             "http://localhost:8000/auth/google/callback")
    return client_id, client_secret, redirect_uri


@lru_cache  # fetched once, then remembered
def discovery():
    # Google publishes all its URLs here, so we don't hardcode them
    r = requests.get(DISCOVERY_URL, timeout=10)
    r.raise_for_status()
    return r.json()


@lru_cache
def jwks_client():
    # downloads Google's public keys, used to check ID token signatures
    return jwt.PyJWKClient(discovery()["jwks_uri"])


# ---------- step 1: send the user to Google ----------
@router.get("/login")
def google_login():
    client_id, _, redirect_uri = settings()

    state = secrets.token_urlsafe(32)      # protects against forged callbacks
    nonce = secrets.token_urlsafe(32)      # ends up inside the ID token
    verifier = secrets.token_urlsafe(64)   # PKCE: a secret only we know
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()

    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,       # we send only the fingerprint
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    response = RedirectResponse(
        discovery()["authorization_endpoint"] + "?" + urlencode(params),
        status_code=302)

    # keep the 3 values until Google sends the user back (10 minutes),
    # in a signed cookie, so nothing has to be saved in the database
    box = jwt.encode({"state": state, "nonce": nonce, "verifier": verifier,
                      "exp": int(time.time()) + 600}, SECRET, algorithm="HS256")
    response.set_cookie("google_flow", box, max_age=600,
                        httponly=True, samesite="lax")
    return response


# ---------- step 2: Google sends the user back here ----------
@router.get("/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    # This is a full browser page, so show failures on the sign-in screen, not as JSON.
    try:
        return finish_login(request, code, state, error)
    except HTTPException as failure:
        query = urlencode({"google_error": failure.detail})
        return RedirectResponse(f"{FRONTEND_URL.rstrip('/')}/login?{query}",
                                status_code=302)


def finish_login(request, code, state, error):
    client_id, client_secret, redirect_uri = settings()
    if error:
        raise HTTPException(400, f"Google returned an error: {error}")

    # our own cookie from step 1 (tampered or older than 10 minutes fails)
    try:
        box = jwt.decode(request.cookies.get("google_flow", ""), SECRET,
                         algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(400, "login expired, please try again")

    # state must match what we sent, or the request may be forged
    if not code or not secrets.compare_digest(state.encode(), box["state"].encode()):
        raise HTTPException(400, "invalid state")

    # trade the code for tokens: server to Google, using our client secret
    resp = requests.post(
        discovery()["token_endpoint"],
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "client_secret": client_secret,
            "code_verifier": box["verifier"],  # proves we started this login
        },
        timeout=10,
    )
    if resp.status_code != 200:
        raise HTTPException(400, "Google token exchange failed")
    id_token = resp.json().get("id_token", "")

    # the ID token is a JWT from Google: check signature, audience and expiry
    try:
        key = jwks_client().get_signing_key_from_jwt(id_token).key
        claims = jwt.decode(
            id_token, key, algorithms=["RS256"], audience=client_id,
            options={"require": ["iss", "sub", "aud", "exp", "iat"]}, leeway=60)
    except jwt.PyJWTError as error:
        logger.warning("Google ID token validation failed: %s", error)
        raise HTTPException(400, "invalid ID token; check backend logs") from error

    # Extra checks: right issuer, same nonce, and Google must have verified the email.
    if claims["iss"] not in GOOGLE_ISSUERS:
        raise HTTPException(400, "invalid issuer")
    if claims.get("nonce") != box["nonce"]:   # stops a replayed token
        raise HTTPException(400, "invalid nonce")
    if not claims.get("email_verified") or not claims.get("email"):
        raise HTTPException(403, "Google email is not verified")

    sub = claims["sub"]                    # Google's permanent id for this person
    email = claims["email"].lower()

    # Match by Google id first; otherwise link to the Snip account with this email.
    with pool.connection() as db:
        # returning user: found by Google id
        user = db.execute("SELECT * FROM users WHERE google_sub = %s",
                          (sub,)).fetchone()
        if not user:
            # first Google login: link it to the Snip account with this email,
            # but only if that account isn't linked to another Google account
            user = db.execute(
                "UPDATE users SET google_sub = %s, "
                "email_verified_at = COALESCE(email_verified_at, now()) "
                "WHERE email = %s AND google_sub IS NULL RETURNING *",
                (sub, email)).fetchone()
    if not user:
        raise HTTPException(403, "no Snip account for this Google email, "
                                 "ask your admin")

    # from here it is the same as every other login: JWT, sessions row, cookie
    success_url = os.getenv("GOOGLE_SUCCESS_URL") or (
        f"{FRONTEND_URL.rstrip('/')}/home"
    )
    response = RedirectResponse(success_url, status_code=302)
    start_session(response, user["id"])
    response.delete_cookie("google_flow")
    return response
