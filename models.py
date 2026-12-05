"""
Database models.

Retained from the Laboratory Activity 10 pattern: a single User model backed
by SQLite through Flask-SQLAlchemy, integrated with Flask-Login.  Passwords
are never stored in plaintext — only a Werkzeug PBKDF2 hash is kept.
"""

from __future__ import annotations

from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def _utc_now() -> datetime:
    """Timezone-aware UTC timestamp (datetime.utcnow() is deprecated)."""
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    """A registered researcher account."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=_utc_now, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # --- Password handling -------------------------------------------
    def set_password(self, password: str) -> None:
        """Hash and store a password.  The plaintext is never persisted."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Verify a candidate password against the stored hash."""
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)

    # --- Lookup helpers ----------------------------------------------
    @staticmethod
    def normalize_email(email: str) -> str:
        """Emails are compared case-insensitively and without surrounding space."""
        return (email or "").strip().lower()

    @classmethod
    def find_by_email(cls, email: str) -> "User | None":
        return cls.query.filter_by(email=cls.normalize_email(email)).first()

    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        return f"<User {self.id} {self.email}>"
