"""Authentication and route-protection tests."""

PROTECTED = [
    "/dashboard",
    "/dataset",
    "/methodology",
    "/api/results",
    "/research/figure/cooling_curve.png",
    "/research/animation/temperature_progression.html",
    "/research/table/analysis_results.json",
    "/research/data/discharge_phases.csv",
]


def test_home_is_public(client):
    assert client.get("/").status_code == 200


def test_registration_creates_account(client):
    response = client.post(
        "/register",
        data={
            "full_name": "Ada Lovelace",
            "email": "ada@example.com",
            "password": "analytical-engine",
            "confirm_password": "analytical-engine",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Account created" in response.data


def test_password_is_hashed_not_stored(app, client):
    from models import User

    client.post(
        "/register",
        data={
            "full_name": "Ada",
            "email": "hash@example.com",
            "password": "plaintext-secret",
            "confirm_password": "plaintext-secret",
        },
    )
    with app.app_context():
        user = User.find_by_email("hash@example.com")
        assert user is not None
        assert "plaintext-secret" not in user.password_hash
        assert user.check_password("plaintext-secret")
        assert not user.check_password("wrong")


def test_duplicate_registration_is_rejected(client, registered):
    response = client.post(
        "/register",
        data={
            "full_name": "Impostor",
            "email": registered["email"],
            "password": "another-password",
            "confirm_password": "another-password",
        },
    )
    assert b"already exists" in response.data


def test_password_confirmation_must_match(client):
    response = client.post(
        "/register",
        data={
            "full_name": "Mismatch",
            "email": "mismatch@example.com",
            "password": "password-one",
            "confirm_password": "password-two",
        },
    )
    assert b"do not match" in response.data


def test_invalid_email_is_rejected(client):
    response = client.post(
        "/register",
        data={
            "full_name": "Bad Email",
            "email": "not-an-email",
            "password": "password-one",
            "confirm_password": "password-one",
        },
    )
    assert b"valid email address" in response.data


def test_login_succeeds_and_opens_dashboard(client, registered):
    response = client.post("/login", data=registered, follow_redirects=True)
    assert response.status_code == 200
    assert b"Research dashboard" in response.data


def test_login_with_wrong_password_is_rejected(client, registered):
    response = client.post(
        "/login", data={"email": registered["email"], "password": "wrong"}
    )
    assert response.status_code == 401
    assert b"Incorrect email address or password" in response.data


def test_protected_routes_redirect_when_signed_out(client):
    for path in PROTECTED:
        response = client.get(path)
        assert response.status_code in (302, 401), path
        if response.status_code == 302:
            assert "/login" in response.headers["Location"], path


def test_logout_requires_post(client, registered):
    client.post("/login", data=registered)
    assert client.get("/logout").status_code == 405


def test_logout_ends_session_and_reprotects(client, registered):
    client.post("/login", data=registered)
    assert client.get("/dashboard").status_code == 200
    response = client.post("/logout", follow_redirects=True)
    assert response.status_code == 200
    assert b"Signed out" in response.data
    assert client.get("/dashboard").status_code == 302


def test_csrf_token_is_required_for_logout(app, client, registered):
    # Sign in first, then turn CSRF protection on, so the logout POST is the
    # only request missing a token.
    client.post("/login", data=registered)
    assert client.get("/dashboard").status_code == 200
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/logout", data={})
    assert response.status_code == 400
    # The session must survive a rejected logout.
    app.config["WTF_CSRF_ENABLED"] = False
    assert client.get("/dashboard").status_code == 200


def test_tests_never_use_the_real_account_database(app):
    """Regression guard.

    An earlier version of the fixture overrode the database URI *after*
    create_app() had already built the engine, so the teardown dropped the
    developer's own users table. This test fails loudly if that returns.
    """
    import os

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    assert uri == os.environ["DATABASE_URL"]
    assert "instance/accounts.db" not in uri
