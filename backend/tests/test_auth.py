from tests.conftest import PASSWORD


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_login_me(client, make_user):
    u = make_user("donor")
    me = client.get("/auth/me", headers=u.headers).json()
    assert me["role"] == "donor" and me["email"] == u.email and me["verified"] is True


def test_password_is_hashed_not_stored_plain(client, db, make_user):
    make_user("donor")
    stored = db.tables["users"][0]["password_hash"]
    assert stored != PASSWORD and stored.startswith("$2")


def test_duplicate_email_rejected(client, make_user):
    u = make_user("donor")
    r = client.post("/auth/register", json={"email": u.email, "password": PASSWORD, "role": "donor"})
    assert r.status_code == 400


def test_wrong_password_rejected(client, make_user):
    u = make_user("donor")
    r = client.post("/auth/login", json={"email": u.email, "password": "wrong-password"})
    assert r.status_code == 401


def test_cannot_self_register_as_admin(client):
    r = client.post("/auth/register", json={"email": "x@example.com", "password": PASSWORD, "role": "admin"})
    assert r.status_code == 422


def test_short_password_rejected(client):
    r = client.post("/auth/register", json={"email": "x@example.com", "password": "short", "role": "donor"})
    assert r.status_code == 422


def test_ngo_starts_unverified(client):
    r = client.post("/auth/register", json={"email": "n@example.com", "password": PASSWORD, "role": "ngo"})
    assert r.json()["verified"] is False


def test_demo_login_disabled_by_default(client):
    assert client.post("/auth/login", json={"role": "donor"}).status_code == 403


def test_demo_login_when_enabled(client, monkeypatch):
    from app.core import config

    monkeypatch.setattr(config, "ALLOW_DEMO_LOGIN", True)
    r = client.post("/auth/login", json={"role": "donor"})
    assert r.status_code == 200 and r.json()["role"] == "donor"


def test_protected_routes_need_token(client):
    assert client.get("/food-posts/my").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_cors_allows_configured_origin_only(client):
    ok = client.options(
        "/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options(
        "/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in bad.headers
