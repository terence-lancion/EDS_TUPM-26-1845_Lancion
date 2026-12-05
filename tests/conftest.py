"""Shared pytest fixtures.

The test database is pointed at a throwaway file **before the application
package is imported**. That ordering matters: config.py reads DATABASE_URL at
import time, and Flask-SQLAlchemy builds its engine when create_app() first
calls create_all(). Overriding the URI after create_app() would leave the
engine bound to the real database, and the fixture teardown would then drop
the developer's own accounts table.

The guard in the app fixture makes that failure impossible to reintroduce
silently.
"""

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# --- Must happen before any project import -------------------------------
_TEST_DB_DIR = tempfile.mkdtemp(prefix="ind03-tests-")
_TEST_DB_PATH = os.path.join(_TEST_DB_DIR, "test_accounts.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-used-in-production")


@pytest.fixture()
def app():
    import app as app_module
    from models import db

    flask_app = app_module.create_app()
    flask_app.config.update(
        TESTING=True,
        # The forms are exercised directly; CSRF has its own dedicated test.
        WTF_CSRF_ENABLED=False,
    )

    # Refuse to run against anything but the throwaway database.
    in_use = flask_app.config["SQLALCHEMY_DATABASE_URI"]
    assert in_use == os.environ["DATABASE_URL"], (
        f"Tests would run against {in_use!r} instead of the temporary "
        f"database. Refusing, because the teardown drops every table."
    )
    assert "instance" not in in_use, "Tests must never touch instance/accounts.db"

    with flask_app.app_context():
        db.drop_all()
        db.create_all()
    yield flask_app
    with flask_app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def registered(client):
    client.post(
        "/register",
        data={
            "full_name": "Test Researcher",
            "email": "researcher@example.com",
            "password": "correct-horse-1",
            "confirm_password": "correct-horse-1",
        },
        follow_redirects=True,
    )
    return {"email": "researcher@example.com", "password": "correct-horse-1"}
