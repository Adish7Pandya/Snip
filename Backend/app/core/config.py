import os

from dotenv import load_dotenv

load_dotenv()  # read the .env file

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

# frontend pages used by email links
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
SHORT_BASE_URL = os.getenv("SHORT_BASE_URL", "http://localhost:8000").rstrip("/")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://admin:admin123@localhost:5672/")
TRUSTED_PROXY_IPS = [
    ip.strip()
    for ip in os.getenv("TRUSTED_PROXY_IPS", "").split(",")
    if ip.strip()
]

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "snip-qrs")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() in {"1", "true", "yes"}
