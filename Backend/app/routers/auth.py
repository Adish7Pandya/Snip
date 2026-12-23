# These routes create accounts and sign users in with email or password.
# Company records are separate from the workspaces users join later.

from fastapi import (APIRouter, BackgroundTasks, Cookie, Depends,
                     HTTPException, Response)
from psycopg.errors import UniqueViolation

from app.core.database import pool
from app.core.security import (check_password, current_user, hash_password, sha,
                               start_session)
from app.schemas.models import Email, Login, Otp, ResetPassword, Signup
from app.services import mailer
from app.services.email_queue import queue_security_email
from app.services.codes import check_otp, new_otp, new_token, save_code, use_token

router = APIRouter(prefix="/auth")
PERSONAL = {"gmail.com", "yahoo.com", "outlook.com"}

# mails are sent with `tasks` (after the reply goes out), so the reply is
# equally fast whether the email exists or not, and nobody can tell


# ---------- small helpers ----------
def find_user(db, email):
    return db.execute("SELECT * FROM users WHERE email = %s",
                      (email.lower(),)).fetchone()


def mark_verified(db, user_id):
    # a correct OTP or link proves the email belongs to them
    db.execute("UPDATE users SET email_verified_at = "
               "COALESCE(email_verified_at, now()) WHERE id = %s", (user_id,))


# Anyone can create a company account; email verification happens afterward.
@router.post("/signup", status_code=201)
def signup(body: Signup, tasks: BackgroundTasks):
    email = body.email.lower()
    domain = email.split("@")[-1]
    # Personal domains cannot own a company, because the domain identifies the company.
    if "@" not in email or domain in PERSONAL:
        raise HTTPException(422, "use your company email")
    # Hash the password and make the OTP before touching the database.
    password_hash = hash_password(body.password)
    code = new_otp()

    try:
        with pool.connection() as db:
            # One company per email domain: later colleagues join by invite.
            existing = db.execute(
                "SELECT id FROM companies WHERE domain = %s",
                (domain,),
            ).fetchone()
            if existing:
                raise HTTPException(
                    409,
                    "Ask your admin for an invite.",
                )
            # Keep company, admin, and verification code in one transaction.
            company = db.execute(
                "INSERT INTO companies (name, domain) VALUES (%s, %s) RETURNING id",
                (body.company_name, domain),
            ).fetchone()
            user = db.execute(
                "INSERT INTO users (company_id, full_name, email, password_hash, role) "
                "VALUES (%s, %s, %s, %s, 'admin') RETURNING id",
                (company["id"], body.full_name, email, password_hash),
            ).fetchone()
            save_code(db, user["id"], "otp", code)
    # Two signups racing for the same email or domain: the database stops the second one.
    except UniqueViolation:
        raise HTTPException(409, "email or domain already registered")

    # Queue the OTP email (priority 9); inline send is the fallback.
    job = {"company_id": str(company["id"]), "email": email, "code": code}
    queue_security_email("otp", job, tasks, mailer.send_otp, email, code)
    return {"message": "signed up, verify with the OTP"}


# Anyone can sign in with their email and password.
@router.post("/login")
def login(body: Login, response: Response):
    with pool.connection() as db:
        user = find_user(db, body.email)
    # Same error for unknown email and wrong password, so nobody can probe which emails exist.
    if not user or not check_password(body.password, user["password_hash"]):
        raise HTTPException(401, "email or password is incorrect")
    # No sign-in until the email was proven by OTP, invite or link.
    if not user["email_verified_at"]:
        raise HTTPException(403, "verify your email first")
    return start_session(response, user["id"])


# Anyone can request a sign-in code; the response hides whether an account exists.
@router.post("/otp/request")
def otp_request(body: Email, tasks: BackgroundTasks):
    # Make a fresh 6-digit code for this request.
    code = new_otp()
    with pool.connection() as db:
        user = find_user(db, body.email)
        saved = user and save_code(db, user["id"], "otp", code)
    if saved:  # False when asked again within 60 seconds
        # Queue the OTP email (priority 9); inline send is the fallback.
        job = {"company_id": str(user["company_id"]), "email": user["email"], "code": code}
        queue_security_email("otp", job, tasks, mailer.send_otp, user["email"], code)
    # same reply either way, so nobody learns which emails exist
    return {"message": "if the email exists, a code was sent"}


# Anyone with the emailed code can verify their email and sign in.
@router.post("/otp/verify")
def otp_verify(body: Otp, response: Response):
    with pool.connection() as db:
        # check_otp counts wrong guesses and locks the code after too many.
        result, user_id = check_otp(db, body.email, body.code)
        if result == "ok":
            mark_verified(db, user_id)

    # Turn each outcome into a clear message for the user.
    if result == "expired":
        raise HTTPException(400, "OTP has expired")
    if result == "invalidated":
        raise HTTPException(400, "OTP invalidated after too many wrong attempts")
    if result == "wrong":
        raise HTTPException(400, "wrong OTP code")
    if result == "invalid":
        raise HTTPException(400, "invalid OTP code")
    return start_session(response, user_id)


# Anyone can request a sign-in link; the response hides whether an account exists.
@router.post("/magic/request")
def magic_request(body: Email, tasks: BackgroundTasks):
    # A long random token for the one-time link.
    token = new_token()
    with pool.connection() as db:
        user = find_user(db, body.email)
        saved = user and save_code(db, user["id"], "magic", token)
    if saved:
        # Queue the sign-in link email (priority 9); inline send is the fallback.
        job = {"company_id": str(user["company_id"]), "email": user["email"], "token": token}
        queue_security_email("magic_link", job, tasks, mailer.send_magic_link, user["email"], token)
    return {"message": "if the email exists, a link was sent"}


# Anyone with a valid sign-in token can use it once.
@router.get("/magic")
def magic_login(token: str, response: Response):
    with pool.connection() as db:
        # use_token deletes the token while reading it, so a link works only once.
        user_id = use_token(db, "magic", token)
        if user_id:
            mark_verified(db, user_id)
    if not user_id:
        raise HTTPException(400, "invalid or expired link")
    return start_session(response, user_id)


# Anyone can request a password reset; the response hides whether an account exists.
@router.post("/password/forgot")
def password_forgot(body: Email, tasks: BackgroundTasks):
    token = new_token()
    with pool.connection() as db:
        user = find_user(db, body.email)
        saved = user and save_code(db, user["id"], "reset", token)
    if saved:
        # Queue the password-reset email (priority 9); inline send is the fallback.
        job = {"company_id": str(user["company_id"]), "email": user["email"], "token": token}
        queue_security_email("password.reset", job, tasks, mailer.send_reset_link, user["email"], token)
    return {"message": "if the email exists, a link was sent"}


# Anyone with a valid reset token can set a new password.
@router.post("/password/reset")
def password_reset(body: ResetPassword):
    # Hash first, so the plain password is never kept or logged.
    password_hash = hash_password(body.new_password)
    with pool.connection() as db:
        user_id = use_token(db, "reset", body.token)
        if user_id:
            db.execute("UPDATE users SET password_hash = %s WHERE id = %s",
                       (password_hash, user_id))
            # log out every device, in case someone else was inside
            db.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
            mark_verified(db, user_id)
    if not user_id:
        raise HTTPException(400, "invalid or expired link")
    return {"message": "password changed, log in again"}


# Signed-in users can view their account details.
@router.get("/me")
def me(user=Depends(current_user)):
    return {
        "id": str(user["id"]),
        "name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
    }


# Signed-in users can end their current session.
@router.post("/logout")
def logout(response: Response, token: str = Cookie("")):
    if token:
        with pool.connection() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = %s", (sha(token),))
    response.delete_cookie("token")
    return {"message": "logged out"}
