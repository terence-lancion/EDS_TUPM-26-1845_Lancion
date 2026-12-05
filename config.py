"""
Application configuration.

The secret key is never hard-coded here.  It is read from the environment
(or from a local .env file that is excluded by .gitignore).  A missing key
is a hard error in production and a loud warning in development, so the
evaluator is told what to do instead of silently running an insecure app.
"""

import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _load_dotenv(path: str) -> None:
    """Minimal .env reader.

    Avoids an extra dependency.  Lines are KEY=VALUE; blank lines and lines
    starting with '#' are ignored.  Existing environment variables win, so a
    real environment variable always overrides the file.
    """
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    except OSError:
        # A broken .env must not crash start-up; the secret-key check below
        # will still report the real problem.
        pass


_load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Base configuration shared by every environment."""

    # --- Security -----------------------------------------------------
    SECRET_KEY = os.environ.get("SECRET_KEY")
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # --- Database -----------------------------------------------------
    # User accounts persist in SQLite.  Research data stays in CSV files.
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "instance", "accounts.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- Research data paths -----------------------------------------
    DATA_ORIGINAL_DIR = os.path.join(BASE_DIR, "data", "original")
    DATA_PROCESSED_DIR = os.path.join(BASE_DIR, "data", "processed")
    OUTPUT_STATIC_DIR = os.path.join(BASE_DIR, "outputs", "static")
    OUTPUT_ANIMATION_DIR = os.path.join(BASE_DIR, "outputs", "animations")
    OUTPUT_TABLE_DIR = os.path.join(BASE_DIR, "outputs", "tables")

    # Name of the approved dataset file inside DATA_ORIGINAL_DIR.
    DATASET_FILENAME = os.environ.get("DATASET_FILENAME", "aved_raw.csv")

    # --- Research identity (shown on the dashboard, never a finding) ---
    TOPIC_ID = "IND-03"
    TOPIC_NAME = "Effluent Cooling Rates"
    ENGINEERING_PILLAR = "Industrial Process and Waste"


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


def resolve_config(env_name: str | None = None) -> type[Config]:
    """Pick a configuration class and validate the secret key.

    Raises RuntimeError with an actionable message rather than letting Flask
    fail later with an opaque session error.
    """
    name = (env_name or os.environ.get("FLASK_ENV") or "development").lower()
    chosen = ProductionConfig if name.startswith("prod") else DevelopmentConfig

    if not chosen.SECRET_KEY:
        if chosen is ProductionConfig:
            raise RuntimeError(
                "SECRET_KEY is not set. Create a .env file containing "
                "SECRET_KEY=<random value> (see README) before running in "
                "production. Generate one with: "
                "python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        # Development fallback: a per-process random key.  Sessions do not
        # survive a restart, which is correct — it makes the missing key
        # obvious instead of hiding it behind a committed default.
        chosen.SECRET_KEY = secrets.token_hex(32)
        print(
            "[config] WARNING: SECRET_KEY not set; using a temporary random key. "
            "Sessions will not persist across restarts. See README."
        )

    return chosen
