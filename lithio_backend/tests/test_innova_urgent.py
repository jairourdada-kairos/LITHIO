"""Bloque C de Innova: zonas, conductor favorito y pedido Urgente con reasignación."""
from datetime import timedelta

from tests.test_api import auth_headers, client  # noqa: F401  (fixture compartido)

ADMIN = {"Authorization": "Bearer test-admin"}
SOFIA = auth_headers(4)
URGENT = {"origin": "UNC", "destination": "BIBLIOTECA", "payment_method": "diamantes"}


def _db(client):
    return client.session_factory()


def _setup_zones(client):
    for name in ("UNC", "Biblioteca Marcel Roche"):
        assert client.post("/api/admin/zones", json={"name": name}, headers=ADMIN).status_code == 201


def _set_zone(client, driver_id, zone):
    res = client.put(
        f"/api/drivers/{driver_id}/availability",
        json={"is_available": True, "zone": zone},
        headers=auth_headers(driver_id),
    )
    assert res.status_code == 200, res.text
    return res


def _give_ions(client, cents=1000):
    from app.models import User

    db = _db(client)
    db.query(User).filter(User.id == 4).update({"diamonds_cents": cents})
    db.commit()
    db.close()


def _balance(client):
    from app.models import User

    db = _db(client)
    cents = db.get(User, 4).diamonds_cents
    db.close()
    return cents


def _age_offer(client, ride_id, seconds=90):
    from app.models import Ride
    from app.timeutil import utcnow

    db = _db(client)
    db.query(Ride).filter(Ride.id == ride_id).update({"offered_at": utcnow() - timedelta(seconds=seconds)})
    db.commit()
    db.close()


def _ride(client, ride_id):
    from app.models import Ride

    db = _db(client)
    ride = db.get(Ride, ride_id)
    data = {"status": ride.status, "driver_id": ride.driver_id}
    db.close()
    return data


def test_zone_crud_is_admin_only_and_seed_has_marcel_roche(client):
    from app.models import Zone
    from app.seed import ZONE_CATALOG, seed_zones

    assert "Biblioteca Marcel Roche" in ZONE_CATALOG
    assert client.post("/api/admin/zones", json={"name": "UNC"}, headers=SOFIA).status_code == 403
    created = client.post("/api/admin/zones", json={"name": "UNC"}, headers=ADMIN)
    assert created.status_code == 201
    assert client.post("/api/admin/zones", json={"name": "unc"}, headers=ADMIN).status_code == 409
    zone_id = created.json()["id"]
    client.put(f"/api/admin/zones/{zone_id}", json={"active": False}, headers=ADMIN)
    assert client.get("/api/zones").json() == []
    assert len(client.get("/api/admin/zones", headers=ADMIN).json()) == 1
    assert client.delete(f"/api/admin/zones/{zone_id}", headers=ADMIN).status_code == 200

    db = _db(client)
    seed_zones(db)
    seed_zones(db)  # idempotente
    assert db.query(Zone).count() == len(ZONE_CATALOG)
    db.close()


def test_driver_zone_is_saved_and_listed(client):
    _setup_zones(client)
    assert _set_zone(client, 1, "biblioteca marcel roche").json()["zone"] == "Biblioteca Marcel Roche"
    cards = client.get("/api/drivers", headers=SOFIA).json()
    assert next(d for d in cards if d["user_id"] == 1)["zone"] == "Biblioteca Marcel Roche"
    bad = client.put(
        "/api/drivers/1/availability", json={"is_available": True, "zone": "Marte"}, headers=auth_headers(1)
    )
    assert bad.status_code == 400


def test_favorite_driver(client):
    assert client.put("/api/users/me/favorite-driver", json={"driver_id": 2}, headers=SOFIA).status_code == 200
    assert client.get("/api/users/me", headers=SOFIA).json()["favorite_driver_id"] == 2
    assert client.put("/api/users/me/favorite-driver", json={"driver_id": 4}, headers=SOFIA).status_code == 400
    assert client.put("/api/users/me/favorite-driver", json={"driver_id": 99}, headers=SOFIA).status_code == 404
    client.put("/api/users/me/favorite-driver", json={"driver_id": None}, headers=SOFIA)
    assert client.get("/api/users/me", headers=SOFIA).json()["favorite_driver_id"] is None


def test_urgent_without_drivers_returns_409_and_holds_nothing(client):
    from app.models import DriverProfile

    _give_ions(client)
    db = _db(client)
    db.query(DriverProfile).update({"is_available": False})
    db.commit()
    db.close()
    res = client.post("/api/rides/urgent", json=URGENT, headers=SOFIA)
    assert res.status_code == 409
    assert _balance(client) == 1000


def test_urgent_prefers_favorite_then_zone(client):
    _setup_zones(client)
    _give_ions(client)
    _set_zone(client, 1, "UNC")
    _set_zone(client, 2, "Biblioteca Marcel Roche")

    # Sin favorito: gana el de la misma zona.
    res = client.post("/api/rides/urgent", json={**URGENT, "zone": "Biblioteca Marcel Roche"}, headers=SOFIA)
    assert res.status_code == 200, res.text
    assert res.json()["driver_id"] == 2 and res.json()["is_urgent"] is True
    assert _balance(client) == 1000 - 150  # tarifa retenida
    client.put(f"/api/rides/{res.json()['id']}/status", json={"status": "cancelado"}, headers=SOFIA)
    assert _balance(client) == 1000

    # Con favorito libre: gana el favorito aunque esté en otra zona.
    client.put("/api/users/me/favorite-driver", json={"driver_id": 1}, headers=SOFIA)
    res = client.post("/api/rides/urgent", json={**URGENT, "zone": "Biblioteca Marcel Roche"}, headers=SOFIA)
    assert res.json()["driver_id"] == 1


def test_urgent_tie_goes_to_driver_longest_without_trip(client):
    from app.models import Ride
    from app.timeutil import utcnow

    db = _db(client)
    db.add(Ride(passenger_id=4, driver_id=1, origin="UNC", destination="BIBLIOTECA", status="completado",
                payment_method="efectivo", fare_amount=1.5, created_at=utcnow() - timedelta(minutes=5)))
    db.add(Ride(passenger_id=4, driver_id=2, origin="UNC", destination="BIBLIOTECA", status="completado",
                payment_method="efectivo", fare_amount=1.5, created_at=utcnow() - timedelta(days=2)))
    db.commit()
    db.close()
    res = client.post("/api/rides/urgent", json={**URGENT, "payment_method": "efectivo"}, headers=SOFIA)
    assert res.json()["driver_id"] == 2


def test_disconnected_driver_is_not_chosen(client):
    from app.models import DriverProfile
    from app.timeutil import utcnow

    db = _db(client)
    db.query(DriverProfile).filter(DriverProfile.user_id == 2).update(
        {"last_seen_at": utcnow() - timedelta(hours=3)}
    )
    db.commit()
    db.close()
    client.put("/api/users/me/favorite-driver", json={"driver_id": 2}, headers=SOFIA)
    res = client.post("/api/rides/urgent", json={**URGENT, "payment_method": "efectivo"}, headers=SOFIA)
    assert res.json()["driver_id"] == 1


def test_unanswered_urgent_passes_to_next_then_cancels_and_refunds(client):
    from app import main

    _give_ions(client)
    client.put("/api/users/me/favorite-driver", json={"driver_id": 1}, headers=SOFIA)
    ride_id = client.post("/api/rides/urgent", json=URGENT, headers=SOFIA).json()["id"]
    assert _ride(client, ride_id)["driver_id"] == 1

    # Antes de 60 s no pasa nada.
    assert main.expire_stale_requests() == []

    _age_offer(client, ride_id)
    notices = main.expire_stale_requests()
    assert _ride(client, ride_id) == {"status": "solicitado", "driver_id": 2}
    reasons = {(user_id, message["type"], message.get("reason")) for user_id, message in notices}
    assert (1, "RIDE_STATUS_UPDATED", "reasignado") in reasons
    assert (2, "NEW_RIDE_REQUEST", None) in reasons
    assert _balance(client) == 1000 - 150

    # El primer conductor ya no puede aceptarlo.
    late = client.put(f"/api/rides/{ride_id}/status", json={"status": "aceptado"}, headers=auth_headers(1))
    assert late.status_code == 403

    # Nadie más queda: se cancela y se devuelve la retención.
    _age_offer(client, ride_id)
    notices = main.expire_stale_requests()
    assert _ride(client, ride_id)["status"] == "cancelado"
    assert any(message.get("reason") == "sin_conductores" for _, message in notices)
    assert _balance(client) == 1000


def test_rejected_urgent_goes_to_next_driver_who_accepts(client):
    _give_ions(client)
    client.put("/api/users/me/favorite-driver", json={"driver_id": 1}, headers=SOFIA)
    ride_id = client.post("/api/rides/urgent", json=URGENT, headers=SOFIA).json()["id"]
    rejected = client.put(f"/api/rides/{ride_id}/status", json={"status": "rechazado"}, headers=auth_headers(1))
    assert rejected.status_code == 200
    assert _ride(client, ride_id) == {"status": "solicitado", "driver_id": 2}
    pending = client.get("/api/rides/driver/2/pending", headers=auth_headers(2)).json()
    assert [r["id"] for r in pending] == [ride_id]

    accepted = client.put(f"/api/rides/{ride_id}/status", json={"status": "aceptado"}, headers=auth_headers(2))
    assert accepted.status_code == 200
    # Una segunda aceptación del mismo viaje no pasa.
    again = client.put(f"/api/rides/{ride_id}/status", json={"status": "aceptado"}, headers=auth_headers(2))
    assert again.status_code == 400
    # Aceptado: el temporizador de 60 s ya no lo mueve.
    _age_offer(client, ride_id)
    from app import main

    main.expire_stale_requests()
    assert _ride(client, ride_id) == {"status": "aceptado", "driver_id": 2}
    assert _balance(client) == 1000 - 150


def test_urgent_rejects_pago_movil(client):
    res = client.post("/api/rides/urgent", json={**URGENT, "payment_method": "pago_movil"}, headers=SOFIA)
    assert res.status_code == 400
