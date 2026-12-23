import os

from dotenv import load_dotenv

load_dotenv()  # read the .env file

# Database and secrets come from .env, so they never live in the code.
DATABASE_URL = os.getenv("DATABASE_URL", "dbname=snip")
JWT_SECRET = os.environ["JWT_SECRET"]  # the app won't start without it

# Email server (SMTP). Use your Google SMTP/app-password settings in .env.
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER") or os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
MAIL_FROM = os.getenv(
    "SMTP_FROM", os.getenv("MAIL_FROM", "Snip <no-reply@snip.to>")
)

# AC1 says public providers (Gmail too) cannot create a company. Set to true to allow Gmail.
ALLOW_GMAIL_SIGNUP = os.getenv("ALLOW_GMAIL_SIGNUP", "").lower() in {"1", "true", "yes"}

# frontend pages used by email links
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
SHORT_BASE_URL = os.getenv("SHORT_BASE_URL", "http://localhost:8000").rstrip("/")

# Addresses of the other services the app talks to.
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://admin:admin123@localhost:5672/")

# Object storage for QR images and report files.
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "snip-qrs")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() in {"1", "true", "yes"}

REPORT_RETRY_DELAYS_MS = [
    int(value)
    for value in os.getenv("REPORT_RETRY_DELAYS_MS", "30000,120000,600000").split(",")
    if value.strip()
]

# Email waits: 10 s, 1 min, 10 min (use small numbers in tests).
EMAIL_RETRY_DELAYS_MS = [
    int(value)
    for value in os.getenv("EMAIL_RETRY_DELAYS_MS", "10000,60000,600000").split(",")
    if value.strip()
]

# Debug switches for the email worker (see AC20 and AC21).
# Seconds the worker sleeps before each email, so a backlog can build up.
EMAIL_SEND_DELAY_SECONDS = float(os.getenv("EMAIL_SEND_DELAY_SECONDS", "0"))
# Debug only: pretend to send (no SMTP call). Used by scripts/priority_test.py.
SMTP_DRY_RUN = os.getenv("SMTP_DRY_RUN", "").lower() in {"1", "true", "yes"}

# How long a link stays in Trash before the delayed message erases it.
# 2592000 seconds = 30 days. Use 5 in tests.
TRASH_ERASE_DELAY_SECONDS = int(os.getenv("TRASH_ERASE_DELAY_SECONDS", "2592000"))
