"""Vigencia de 1 mes (30 días) de los combos de viajes y migración de pases heredados."""
from datetime import datetime, timedelta

from app import seed, wallet_service
from app.models import PassPack, Ride, User
from app.timeutil import utcnow
from tests.test_api import auth_headers, client  # noqa: F401
from tests.test_combos_binance import INTERNAL, buy, make_internal
from tests.test_phase4a import give_diamonds


def test_combo_30_price_and_valid_days(client):
    store = client.get("/api/fe-store", headers=auth_headers(4)).json()
    combo30 = next(c for c in store["combos"] if c["id"] == "combo-30")
    assert combo30["price"] == 25.0
    assert combo30["valid_days"] == 30


def test_buying_combo_sets_expiry_in_30_days(client):
    give_diamonds(client, 4, 30)
    before = utcnow()
    resp = buy(client, "combo-5")
    assert resp.status_code == 200
    expires_iso = resp.json()["passes_expire_at"]
    assert expires_iso and expires_iso.endswith("Z")
    expires_at = datetime.fromisoformat(expires_iso.rstrip("Z"))
    expected = before + timedelta(days=30)
    assert abs((expires_at - expected).total_seconds()) < 60


def test_expired_pack_does_not_count_or_pay_ride(client):
    make_internal(client)
    give_diamonds(client, 4, 10)
    buy(client, "combo-5")
    with client.session_factory() as db:
        pack = db.query(PassPack).filter(PassPack.user_id == 4).first()
        pack.expires_at = utcnow() - timedelta(days=1)
        db.commit()

    store = client.get("/api/fe-store", headers=auth_headers(4)).json()
    assert store["ride_passes"] == 0
    assert store["passes_expire_at"] is None
    assert store["pass_packs"] == []

    ride = client.post("/api/rides?passenger_id=4", json=INTERNAL, headers=auth_headers(4))
    assert ride.status_code == 400


def test_oldest_expiring_pack_is_consumed_first_and_refunded_to_same_pack(client):
    make_internal(client)
    with client.session_factory() as db:
        user = db.get(User, 4)
        later = wallet_service.grant_pass_pack(db, user, "combo-10", 5, days=25)
        sooner = wallet_service.grant_pass_pack(db, user, "combo-5", 3, days=5)
        db.commit()
        later_id, sooner_id = later.id, sooner.id

    ride_resp = client.post("/api/rides?passenger_id=4", json=INTERNAL, headers=auth_headers(4))
    assert ride_resp.status_code == 200
    ride_id = ride_resp.json()["id"]

    with client.session_factory() as db:
        assert db.get(Ride, ride_id).pass_pack_id == sooner_id
        assert db.get(PassPack, sooner_id).remaining == 2
        assert db.get(PassPack, later_id).remaining == 5

    reject = client.put(f"/api/rides/{ride_id}/status", json={"status": "rechazado"}, headers=auth_headers(1))
    assert reject.status_code == 200

    with client.session_factory() as db:
        assert db.get(PassPack, sooner_id).remaining == 3
        assert db.get(PassPack, later_id).remaining == 5


def test_migrate_legacy_ride_passes_is_idempotent(client):
    with client.session_factory() as db:
        user = db.get(User, 4)
        user.ride_passes = 7
        db.commit()

        seed.migrate_legacy_ride_passes(db)
        seed.migrate_legacy_ride_passes(db)

        db.refresh(user)
        assert user.ride_passes == 0
        packs = db.query(PassPack).filter(PassPack.user_id == 4).all()
        assert len(packs) == 1
        assert packs[0].combo_id == "anterior"
        assert packs[0].total == 7 and packs[0].remaining == 7
        assert abs((packs[0].expires_at - (utcnow() + timedelta(days=30))).total_seconds()) < 60
