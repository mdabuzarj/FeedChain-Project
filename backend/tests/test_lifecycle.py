from tests.conftest import future_iso


def full_flow(client, donor, ngo, post):
    claim_id = client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).json()["claim_id"]
    assert client.post(f"/claims/{claim_id}/pickup", headers=ngo.headers).status_code == 200
    otp = client.get("/claims/for-donor", headers=donor.headers).json()[0]["pickup_otp"]
    return claim_id, otp


def test_end_to_end_lifecycle(client, make_user, new_post, db):
    donor, ngo = make_user("donor"), make_user("ngo")
    post = new_post(donor)
    assert post["status"] == "POSTED"

    claim_id, otp = full_flow(client, donor, ngo, post)
    assert otp and len(otp) == 6 and otp.isdigit()

    assert client.post(f"/claims/{claim_id}/verify", json={"otp": otp}, headers=ngo.headers).status_code == 200
    r = client.post(
        f"/claims/{claim_id}/distribute",
        json={"people_served": 45, "location": "Shelter A", "impact_note": "families"},
        headers=ngo.headers,
    )
    assert r.status_code == 200

    assert client.get(f"/food-posts/{post['id']}", headers=donor.headers).json()["status"] == "CLOSED"
    impact = client.get("/impact/summary").json()
    assert impact == {"meals_served": 45, "active_ngos": 1, "successful_distributions": 1}


def test_donor_sees_otp_only_while_pending(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    post = new_post(donor)
    claim_id = client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).json()["claim_id"]
    assert client.get("/claims/for-donor", headers=donor.headers).json()[0]["pickup_otp"] is None
    client.post(f"/claims/{claim_id}/pickup", headers=ngo.headers)
    otp = client.get("/claims/for-donor", headers=donor.headers).json()[0]["pickup_otp"]
    client.post(f"/claims/{claim_id}/verify", json={"otp": otp}, headers=ngo.headers)
    assert client.get("/claims/for-donor", headers=donor.headers).json()[0]["pickup_otp"] is None


def test_otp_is_not_leaked_to_ngo_response(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    post = new_post(donor)
    cid = client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).json()["claim_id"]
    body = client.post(f"/claims/{cid}/pickup", headers=ngo.headers).json()
    assert "otp_for_demo" not in body and "otp" not in body


def test_wrong_otp_rejected_and_locks_out(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    post = new_post(donor)
    cid, otp = full_flow(client, donor, ngo, post)
    wrong = "000000" if otp != "000000" else "111111"
    for _ in range(5):
        assert client.post(f"/claims/{cid}/verify", json={"otp": wrong}, headers=ngo.headers).status_code == 400
    # even the correct code is refused after too many attempts
    assert client.post(f"/claims/{cid}/verify", json={"otp": otp}, headers=ngo.headers).status_code == 429
    # restarting pickup after expiry/lockout is the only way forward; claim is still CLAIMED
    assert client.get("/claims/my", headers=ngo.headers).json()[0]["status"] == "CLAIMED"


def test_expired_otp_rejected(client, make_user, new_post, db):
    donor, ngo = make_user("donor"), make_user("ngo")
    cid, otp = full_flow(client, donor, ngo, new_post(donor))
    db.tables["pickup_verification"][0]["expires_at"] = "2000-01-01T00:00:00+00:00"
    r = client.post(f"/claims/{cid}/verify", json={"otp": otp}, headers=ngo.headers)
    assert r.status_code == 400 and "expired" in r.json()["detail"].lower()
    # starting pickup again issues a fresh code
    client.post(f"/claims/{cid}/pickup", headers=ngo.headers)
    assert len(db.tables["pickup_verification"]) == 2


def test_cannot_distribute_before_verified_pickup(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    cid, _ = full_flow(client, donor, ngo, new_post(donor))
    r = client.post(f"/claims/{cid}/distribute", json={"people_served": 5}, headers=ngo.headers)
    assert r.status_code == 400


def test_cancel_restores_post_and_allows_reclaim(client, make_user, new_post):
    donor, ngo1, ngo2 = make_user("donor"), make_user("ngo"), make_user("ngo")
    post = new_post(donor)
    cid = client.post(f"/food-posts/{post['id']}/claim", headers=ngo1.headers).json()["claim_id"]
    assert client.post(f"/claims/{cid}/cancel", headers=ngo1.headers).status_code == 200
    assert client.get(f"/food-posts/{post['id']}", headers=donor.headers).json()["status"] == "POSTED"
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo2.headers).status_code == 200


def test_cannot_cancel_after_pickup(client, make_user, new_post):
    donor, ngo = make_user("donor"), make_user("ngo")
    cid, otp = full_flow(client, donor, ngo, new_post(donor))
    client.post(f"/claims/{cid}/verify", json={"otp": otp}, headers=ngo.headers)
    assert client.post(f"/claims/{cid}/cancel", headers=ngo.headers).status_code == 400


def test_expired_food_cannot_be_posted_or_claimed(client, make_user, new_post, db):
    donor, ngo = make_user("donor"), make_user("ngo")
    r = client.post("/food-posts", json={"food_type": "x", "quantity": "1", "expiry_time": "2000-01-01T00:00:00Z"},
                    headers=donor.headers)
    assert r.status_code == 400
    post = new_post(donor)
    db.tables["food_posts"][0]["expiry_time"] = "2000-01-01T00:00:00+00:00"
    assert client.post(f"/food-posts/{post['id']}/claim", headers=ngo.headers).status_code == 400
