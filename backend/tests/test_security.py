import pytest
from app.core.security import hash_password, verify_password
from app.utils.geo import haversine_km


def test_second_ngo_cannot_claim_same_food(client, make_user, new_post):
    donor, ngo1, ngo2 = make_user("donor"), make_user("ngo"), make_user("ngo")
    post = new_post(donor)
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo1.headers).status_code == 200
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo2.headers).status_code == 409


def test_db_unique_index_blocks_simultaneous_claim(client, make_user, new_post, db):
    """Simulate the race: both NGOs passed the status check before either wrote.
    The unique index must still reject the second insert (-> 409, not two claims)."""
    donor, ngo1, ngo2 = make_user("donor"), make_user("ngo"), make_user("ngo")
    post = new_post(donor)
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo1.headers).status_code == 200
    db.tables["food_posts"][0]["status"] = "POSTED"  # stale read by the losing request
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo2.headers).status_code == 409
    assert len([c for c in db.tables["claims"] if c["status"] != "CANCELLED"]) == 1


def test_unverified_ngo_cannot_claim_until_admin_approves(client, make_user, make_admin, new_post):
    donor, ngo = make_user("donor"), make_user("ngo", verified=False)
    post = new_post(donor)
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).status_code == 403
    admin = make_admin()
    assert client.post(f"/admin/ngos/{ngo.id}/verify", headers=admin).status_code == 200
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).status_code == 200


def test_other_ngo_cannot_touch_my_claim(client, make_user, new_post):
    donor, ngo1, ngo2 = make_user("donor"), make_user("ngo"), make_user("ngo")
    post = new_post(donor)
    cid = client.post(f"/food-posts/{post['id']}/claim", headers=ngo1.headers).json()["claim_id"]
    client.post(f"/claims/{cid}/pickup", headers=ngo1.headers)
    for path, body in [("pickup", None), ("cancel", None), ("verify", {"otp": "123456"}),
                       ("distribute", {"people_served": 5})]:
        r = client.post(f"/claims/{cid}/{path}", json=body, headers=ngo2.headers)
        assert r.status_code == 403, path


def test_role_guards(client, make_user, new_post, make_admin):
    donor, ngo = make_user("donor"), make_user("ngo")
    assert client.post("/food-posts", json={"food_type": "a", "quantity": "b", "expiry_time": "2999-01-01T00:00:00Z"},
                       headers=ngo.headers).status_code == 403
    post = new_post(donor)
    assert client.post(f"/food-posts/{post['id']}/claim", headers=donor.headers).status_code == 403
    assert client.get("/admin/overview", headers=donor.headers).status_code == 403
    assert client.get("/admin/ngos", headers=ngo.headers).status_code == 403
    assert client.get("/admin/overview", headers=make_admin()).status_code == 200


def test_donor_cannot_see_other_donors_otp(client, make_user, new_post):
    donor1, donor2, ngo = make_user("donor"), make_user("donor"), make_user("ngo")
    post = new_post(donor1)
    cid = client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).json()["claim_id"]
    client.post(f"/claims/{cid}/pickup", headers=ngo.headers)
    assert client.get("/claims/for-donor", headers=donor2.headers).json() == []


def test_invalid_uuid_is_422_not_500(client, make_user):
    ngo = make_user("ngo")
    assert client.post("/food-posts/not-a-uuid/claim", headers=ngo.headers).status_code == 422


def test_nearby_filters_by_radius_and_sorts(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    near = new_post(donor, food_type="near", pickup_lat=13.09, pickup_lng=80.28)    # ~1.5 km from Chennai centre
    far = new_post(donor, food_type="far", pickup_lat=12.9716, pickup_lng=77.5946)  # Bengaluru, ~290 km
    nowhere = new_post(donor, food_type="nocoords", pickup_lat=None, pickup_lng=None)
    r = client.get("/food-posts/nearby", params={"lat": 13.0827, "lng": 80.2707, "radius_km": 25}, headers=ngo.headers)
    ids = [p["id"] for p in r.json()]
    assert ids == [near["id"], nowhere["id"]] and far["id"] not in ids
    assert r.json()[0]["distance_km"] < 5
    r2 = client.get("/food-posts/nearby", params={"lat": 13.0827, "lng": 80.2707, "radius_km": 500}, headers=ngo.headers)
    assert far["id"] in [p["id"] for p in r2.json()]


def test_nearby_hides_claimed_food(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    post = new_post(donor)
    client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers)
    r = client.get("/food-posts/nearby", params={"lat": 13.0827, "lng": 80.2707}, headers=ngo.headers)
    assert r.json() == []


def test_password_hash_roundtrip_and_long_passwords():
    h = hash_password("a" * 200)
    assert verify_password("a" * 200, h) and not verify_password("a" * 199, h)
    assert not verify_password("x", "not-a-hash")


def test_haversine():
    assert haversine_km(13.0827, 80.2707, 13.0827, 80.2707) == pytest.approx(0, abs=1e-6)
    assert haversine_km(13.0827, 80.2707, 12.9716, 77.5946) == pytest.approx(290, rel=0.03)
