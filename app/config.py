import logging
import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env file from project root
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("SSM_DATA_DIR", BASE_DIR / "data")).resolve()
SITES_DIR = Path(os.getenv("SSM_SITES_DIR", DATA_DIR / "sites")).resolve()
DB_PATH = Path(os.getenv("SSM_DB_PATH", DATA_DIR / "app.db")).resolve()
RECYCLE_DIR = Path(os.getenv("SSM_RECYCLE_DIR", DATA_DIR / "recycle_bin")).resolve()
LOCK_DIR = Path(os.getenv("SSM_LOCK_DIR", DATA_DIR / "locks")).resolve()

ADMIN_USERNAME = os.getenv("SSM_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("SSM_ADMIN_PASSWORD", "admin123")
SESSION_SECRET = os.getenv("SSM_SESSION_SECRET", "change-this-secret-in-production")

MAX_UPLOAD_BYTES = int(os.getenv("SSM_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024)))
MAX_UNZIPPED_BYTES = int(os.getenv("SSM_MAX_UNZIPPED_BYTES", str(200 * 1024 * 1024)))
MAX_FILES_PER_SITE = int(os.getenv("SSM_MAX_FILES_PER_SITE", "5000"))
MAX_RELEASES_PER_SITE = int(os.getenv("SSM_MAX_RELEASES_PER_SITE", "20"))

# Security & deployment config
SSM_ENV = os.getenv("SSM_ENV", "development")
SSM_ADMIN_HOSTS = [h.strip() for h in os.getenv("SSM_ADMIN_HOSTS", "").split(",") if h.strip()]
SSM_SITES_HOSTS = [h.strip() for h in os.getenv("SSM_SITES_HOSTS", "").split(",") if h.strip()]
SSM_FORCE_SECURE_COOKIES = os.getenv("SSM_FORCE_SECURE_COOKIES", "0") == "1"
SSM_LOG_LEVEL = os.getenv("SSM_LOG_LEVEL", "INFO")
RECYCLE_BIN_RETENTION_DAYS = int(os.getenv("SSM_RECYCLE_BIN_RETENTION_DAYS", "7"))
LOGIN_RATE_LIMIT = int(os.getenv("SSM_LOGIN_RATE_LIMIT", "5"))  # attempts per minute


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITES_DIR.mkdir(parents=True, exist_ok=True)
    RECYCLE_DIR.mkdir(parents=True, exist_ok=True)
    LOCK_DIR.mkdir(parents=True, exist_ok=True)


def validate_production_config() -> None:
    """Crash on startup if production config is unsafe."""
    if SSM_ENV != "production":
        return

    errors: list[str] = []

    if ADMIN_PASSWORD == "admin123":
        errors.append("SSM_ADMIN_PASSWORD must be changed from the default in production")
    if SESSION_SECRET == "change-this-secret-in-production":
        errors.append("SSM_SESSION_SECRET must be set to a random value in production")
    if not SSM_ADMIN_HOSTS:
        errors.append("SSM_ADMIN_HOSTS must be configured in production (e.g. admin.yourdomain.com)")
    if not SSM_SITES_HOSTS:
        errors.append("SSM_SITES_HOSTS must be configured in production (e.g. sites.yourdomain.com)")

    if errors:
        raise RuntimeError(
            "Production configuration errors:\n" + "\n".join(f"  - {e}" for e in errors)
        )


# Configure logging
logging.basicConfig(
    level=getattr(logging, SSM_LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
