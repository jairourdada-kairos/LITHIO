"""Pruebas del Bloque F: caché negativa BCV, límite por correo, has_push y bulk wallet."""
from datetime import timedelta

from tests.test_api import auth_headers, client  # noqa: F401
from tests.test_phase4a import ADMIN, balance


def test_bcv_negative_cache_avoids_repeated_calls(client, monkeypatch):
    from app.models import ExchangeRate
    from app.routers import rates
    from app.timeutil import venezuela_today

    rates.reset_failure_cache()
    yesterday = venezuela_today() - timedelta(days=1)
    with client.session_factory() as db:
        db.query(ExchangeRate).delete()
        db.add(ExchangeRate(rate_date=yesterday, rate=52.5, source="dolarapi"))
        db.commit()

    calls = 0

    def failing_fetch():
        nonlocal calls
        calls += 1
        raise RuntimeError("fuente caída")

    monkeypatch.setattr(rates, "fetch_official_rate", failing_fetch)

    first = client.get("/api/rates/bcv")
    second = client.get("/api/rates/bcv")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["rate"] == 52.5
    assert first.json()["is_current"] is False
    assert second.json()["is_current"] is False
    assert calls == 1


def test_recover_rate_limited_per_email(client, monkeypatch):
    from app import crypto, rate_limit, validation
    from app.models import User
    from app.routers import recovery

    rate_limit.reset()
    with client.session_factory() as db:
        u1 = db.get(User, 1)
        u4 = db.get(User, 4)
        u1.cedula_hash = crypto.blind_index(validation.normalize_cedula("V-11111111"))
        u4.cedula_hash = crypto.blind_index(validation.normalize_cedula("V-22222222"))
        email_1 = u1.email
        email_4 = u4.email
        db.commit()

    sent: list[str] = []
    monkeypatch.setattr(recovery, "send_password_reset", sent.append)

    for _ in range(4):
        resp = client.post("/api/auth/recover", json={"cedula": "V-11111111"})
        assert resp.status_code == 200

    assert len(sent) == 3
    assert all(e == email_1 for e in sent)

    other = client.post("/api/auth/recover", json={"cedula": "V-22222222"})
    assert other.status_code == 200
    assert len(sent) == 4
    assert sent[-1] == email_4


def test_admin_drivers_includes_has_push(client):
    from app.models import DriverProfile, User

    with client.session_factory() as db:
        profiles = db.query(DriverProfile).all()
        assert len(profiles) >= 1
        driver_user = db.get(User, profiles[0].user_id)
        driver_user.push_token = "ExponentPushToken[driver-ok]"

        # Segundo conductor sin token de notificaciones.
        user_no_push = db.get(User, 4)
        user_no_push.push_token = None
        db.add(
            DriverProfile(
                user_id=user_no_push.id,
                moto_brand_model="Bera SBR",
                moto_color="Azul",
                plate="NOP-001",
                verification_status="pendiente",
            )
        )
        db.commit()
        with_push_id = driver_user.id
        without_push_id = user_no_push.id

    resp = client.get("/api/admin/drivers", headers=ADMIN)
    assert resp.status_code == 200
    by_user = {item["user_id"]: item for item in resp.json()}
    assert by_user[with_push_id]["has_push"] is True
    assert by_user[without_push_id]["has_push"] is False


def test_bulk_review_wallet(client):
    initial = balance(client, 4)
    t1 = client.post("/api/wallet/topups", json={"amount": 10, "reference": "BULK-1001"}, headers=auth_headers(4)).json()
    t2 = client.post("/api/wallet/topups", json={"amount": 15, "reference": "BULK-1002"}, headers=auth_headers(4)).json()

    resp = client.post(
        "/api/admin/wallet/bulk",
        json={"ids": [t1["id"], 999999, t2["id"]], "action": "aprobar"},
        headers=ADMIN,
    )
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert len(results) == 3
    assert results[0] == {"id": t1["id"], "ok": True, "status": "aprobado"}
    assert results[1]["id"] == 999999 and results[1]["ok"] is False and results[1].get("detail")
    assert results[2] == {"id": t2["id"], "ok": True, "status": "aprobado"}
    assert balance(client, 4) == initial + 25.0
