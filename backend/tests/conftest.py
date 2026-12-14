import os

os.environ.setdefault("SUPABASE_URL", "http://fake.local")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "fake")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-that-is-long-enough-for-hs256-ok")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import config  # noqa: E402
from app.core.supabase import supabase  # noqa: E402
from app.main import app  # noqa: E402

from tests.fake_supabase import FakeDB  # noqa: E402

PASSWORD = "password123"


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr(supabase, "_client", fake)
    monkeypatch.setattr(config, "ALLOW_DEMO_LOGIN", False)
    return fake


@pytest.fixture
def client(db):
    return TestClient(app)


@pytest.fixture
def make_user(client, db):
    """make_user('donor') -> auth headers. NGOs are auto-verified unless verified=False."""
    counter = {"n": 0}

    def _make(role, verified=True):
        counter["n"] += 1
        email = f"{role}{counter['n']}@example.com"
        r = client.post("/auth/register", json={"email": email, "password": PASSWORD, "role": role})
        assert r.status_code == 200, r.text
        user_id = r.json()["user_id"]
        if role == "ngo" and verified:
            for u in db.tables["users"]:
                if u["id"] == user_id:
                    u["verified"] = True
        login = client.post("/auth/login", json={"email": email, "password": PASSWORD}).json()
        h = {"Authorization": f"Bearer {login['access_token']}"}
        return type("U", (), {"headers": h, "id": user_id, "email": email})

    return _make


@pytest.fixture
def make_admin(client, db):
    from app.core.security import create_access_token, hash_password

    def _make():
        uid = "00000000-0000-4000-8000-00000000aaaa"
        db.tables["users"].append(
            {"id": uid, "email": "admin@example.com", "role": "admin", "verified": True,
             "password_hash": hash_password(PASSWORD)}
        )
        token = create_access_token({"sub": uid, "role": "admin"})
        return {"Authorization": f"Bearer {token}"}

    return _make


def future_iso(hours=3):
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


@pytest.fixture
def new_post(client):
    def _new(donor, **over):
        body = {"food_type": "Biryani", "quantity": "40 plates", "expiry_time": future_iso(),
                "pickup_lat": 13.0827, "pickup_lng": 80.2707}
        body.update(over)
        r = client.post("/food-posts", json=body, headers=donor.headers)
        assert r.status_code == 200, r.text
        return r.json()

    return _new
