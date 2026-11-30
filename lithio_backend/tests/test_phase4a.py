"""Fase 4A: postulación de conductores, billetera de diamantes, enlaces,
niveles por elemento y Reacción del día."""
from sqlalchemy import text

from app.links_service import level_for, threshold_for
from app.routers import quiz as quiz_module
from tests.test_api import VALID_REGISTRATION, auth_headers, client  # noqa: F401  (fixture compartido)

ADMIN = {"Authorization": "Bearer test-admin"}


def friend_code(client, user_id):
    return client.get("/api/users/me/summary", headers=auth_headers(user_id)).json()["friend_code"]


def link_users(client, a, b):
    """a envía la solicitud con el código de b y b la acepta."""
    created = client.post("/api/links", json={"code": friend_code(client, b)}, headers=auth_headers(a))
    assert created.status_code == 201
    accepted = client.post(f"/api/links/{created.json()['link_id']}/accept", headers=auth_headers(b))
    assert accepted.status_code == 200


def give_diamonds(client, user_id, amount):
    topup = client.post(
        "/api/wallet/topups", json={"amount": amount, "reference": "PM-123456"}, headers=auth_headers(user_id)
    ).json()
    reviewed = client.put(f"/api/admin/wallet/transactions/{topup['id']}", json={"action": "aprobar"}, headers=ADMIN)
    assert reviewed.status_code == 200


def balance(client, user_id):
    return client.get("/api/wallet", headers=auth_headers(user_id)).json()["balance"]


# --- Postulación de conductores ----------------------------------------------

def test_new_driver_waits_for_admin_approval(client):
    driver = client.post(
        "/api/drivers/register",
        json={**VALID_REGISTRATION, "age": 24, "plate": "AB123CD", "license_number": "LIC-778899", "moto_year": 2021},
        headers={"Authorization": "Bearer test-new-user"},
    )
    assert driver.status_code == 201
    driver_id = driver.json()["id"]
    headers = {"Authorization": "Bearer test-new-user"}

    application = client.get("/api/drivers/me/application", headers=headers).json()
    assert application["status"] == "pendiente"
    assert [step["done"] for step in application["steps"]] == [True, True, True, False, False, False]

    # Mientras está en revisión no aparece ni puede conectarse ni retirar.
    assert all(d["user_id"] != driver_id for d in client.get("/api/drivers", headers=headers).json())
    toggle = client.put(f"/api/drivers/{driver_id}/availability", json={"is_available": True}, headers=headers)
    assert toggle.status_code == 403
    assert "revisión" in toggle.json()["detail"]
    ride = client.post(
        "/api/rides?passenger_id=4",
        json={"driver_id": driver_id, "origin": "UNC", "destination": "IVIC", "payment_method": "efectivo"},
        headers=auth_headers(4),
    )
    assert ride.status_code == 404

    # Solo el administrador revisa postulaciones.
    assert client.get("/api/admin/driver-applications", headers=auth_headers(4)).status_code == 403
    pending = client.get("/api/admin/driver-applications", headers=ADMIN).json()
    assert [item["user_id"] for item in pending] == [driver_id]
    assert pending[0]["license_number"] == "LIC-778899"

    inspection = client.put(
        f"/api/admin/driver-applications/{driver_id}",
        json={"status": "inspeccion", "inspection_date": "Lunes 9:00, estacionamiento UNC", "notes": "Trae tus papeles"},
        headers=ADMIN,
    ).json()
    assert inspection["inspection_date"].startswith("Lunes")
    assert [step["done"] for step in inspection["steps"]] == [True, True, True, True, True, False]

    approved = client.put(f"/api/admin/driver-applications/{driver_id}", json={"status": "aprobado"}, headers=ADMIN)
    assert approved.json()["status"] == "aprobado"
    assert client.put(f"/api/drivers/{driver_id}/availability", json={"is_available": True}, headers=headers).status_code == 200
    assert any(d["user_id"] == driver_id and d["is_available"] for d in client.get("/api/drivers", headers=headers).json())

    with client.session_factory() as db:
        raw = db.execute(text("SELECT license_number FROM driver_profiles WHERE user_id = :id"), {"id": driver_id}).scalar_one()
    assert "LIC-778899" not in raw


def test_application_status_must_be_valid(client):
    assert client.put("/api/admin/driver-applications/1", json={"status": "vip"}, headers=ADMIN).status_code == 400


# --- Billetera ---------------------------------------------------------------

def test_topup_is_not_spendable_until_admin_approves(client):
    topup = client.post("/api/wallet/topups", json={"amount": 10, "reference": "PM-4821"}, headers=auth_headers(4))
    assert topup.status_code == 201
    assert topup.json()["status"] == "pendiente"
    assert balance(client, 4) == 0

    pending = client.get("/api/admin/wallet/pending", headers=ADMIN).json()
    assert pending[0]["reference"] == "PM-4821"
    client.put(f"/api/admin/wallet/transactions/{topup.json()['id']}", json={"action": "aprobar"}, headers=ADMIN)
    assert balance(client, 4) == 10
    # Procesar dos veces no duplica el saldo.
    again = client.put(f"/api/admin/wallet/transactions/{topup.json()['id']}", json={"action": "aprobar"}, headers=ADMIN)
    assert again.status_code == 409
    assert balance(client, 4) == 10


def test_transfers_only_to_links_and_within_limits(client):
    give_diamonds(client, 4, 120)
    code_2 = friend_code(client, 2)

    not_linked = client.post("/api/wallet/transfers", json={"to_code": code_2, "amount": 5}, headers=auth_headers(4))
    assert not_linked.status_code == 404

    link_users(client, 4, 2)
    sent = client.post("/api/wallet/transfers", json={"to_code": code_2.lower(), "amount": 5.25, "note": "Pasaje"}, headers=auth_headers(4))
    assert sent.status_code == 201
    assert balance(client, 4) == 114.75
    assert balance(client, 2) == 5.25

    too_big = client.post("/api/wallet/transfers", json={"to_code": code_2, "amount": 60}, headers=auth_headers(4))
    assert too_big.status_code == 400
    for _ in range(2):
        assert client.post("/api/wallet/transfers", json={"to_code": code_2, "amount": 45}, headers=auth_headers(4)).status_code == 201
    daily_limit = client.post("/api/wallet/transfers", json={"to_code": code_2, "amount": 10}, headers=auth_headers(4))
    assert daily_limit.status_code == 400
    assert "límite diario" in daily_limit.json()["detail"]


def test_cannot_send_more_than_balance(client):
    link_users(client, 4, 2)
    response = client.post("/api/wallet/transfers", json={"to_code": friend_code(client, 2), "amount": 1}, headers=auth_headers(4))
    assert response.status_code == 400
    assert "Saldo insuficiente" in response.json()["detail"]


def test_donations_feed_the_solidarity_fund(client):
    give_diamonds(client, 4, 10)
    donation = client.post("/api/wallet/donations", json={"amount": 3}, headers=auth_headers(4))
    assert donation.status_code == 201
    wallet = client.get("/api/wallet", headers=auth_headers(4)).json()
    assert wallet["balance"] == 7
    assert wallet["fund"] == {"donated": 3.0, "donors": 1}
    assert wallet["transactions"][0]["label"] == "Donación al Fondo Solidario"


def test_driver_withdrawal_and_workshop_hold_until_reviewed(client):
    from app.models import WorkshopReward

    with client.session_factory() as db:
        db.add(WorkshopReward(title="Cambio de aceite", cost_cents=800))
        db.commit()
    give_diamonds(client, 1, 20)
    # Un pasajero no puede retirar.
    assert client.post("/api/wallet/withdrawals", json={"amount": 5, "destination": "0412-1234567 BDV"}, headers=auth_headers(4)).status_code == 403

    withdrawal = client.post("/api/wallet/withdrawals", json={"amount": 5, "destination": "0412-1234567 BDV"}, headers=auth_headers(1)).json()
    assert balance(client, 1) == 15  # Retenido mientras se revisa
    client.put(f"/api/admin/wallet/transactions/{withdrawal['id']}", json={"action": "rechazar", "note": "Datos incompletos"}, headers=ADMIN)
    assert balance(client, 1) == 20  # Devuelto

    catalog = client.get("/api/wallet/workshop", headers=auth_headers(1)).json()
    oil = next(item for item in catalog if item["title"] == "Cambio de aceite")
    redeem = client.post(f"/api/wallet/workshop/{oil['id']}/redeem", headers=auth_headers(1))
    assert redeem.status_code == 201
    assert balance(client, 1) == 12
    client.put(f"/api/admin/wallet/transactions/{redeem.json()['id']}", json={"action": "aprobar"}, headers=ADMIN)
    assert balance(client, 1) == 12


def test_ride_paid_with_diamonds_is_held_then_settled(client):
    ride_payload = {"driver_id": 1, "origin": "UNC", "destination": "IVIC", "payment_method": "diamantes", "fare_amount": 2}
    insufficient = client.post("/api/rides?passenger_id=4", json=ride_payload, headers=auth_headers(4))
    assert insufficient.status_code == 400

    give_diamonds(client, 4, 5)
    ride = client.post("/api/rides?passenger_id=4", json=ride_payload, headers=auth_headers(4)).json()
    assert balance(client, 4) == 3  # Tarifa retenida

    for status in ("aceptado", "en_curso", "completado"):
        assert client.put(f"/api/rides/{ride['id']}/status", json={"status": status}, headers=auth_headers(1)).status_code == 200
    assert balance(client, 4) == 3
    assert balance(client, 1) == 2


def test_cancelled_diamond_ride_is_refunded(client):
    give_diamonds(client, 4, 5)
    ride = client.post(
        "/api/rides?passenger_id=4",
        json={"driver_id": 1, "origin": "UNC", "destination": "IVIC", "payment_method": "diamantes", "fare_amount": 2},
        headers=auth_headers(4),
    ).json()
    client.put(f"/api/rides/{ride['id']}/status", json={"status": "rechazado"}, headers=auth_headers(1))
    assert balance(client, 4) == 5



def set_route_fare(client, destination, fare):
    from app.models import Route

    with client.session_factory() as db:
        db.query(Route).filter(Route.origin == "UNC", Route.destination == destination).update({"fare_usd": fare})
        db.commit()


def test_diamond_payment_requires_minimum_fare(client):
    give_diamonds(client, 4, 5)
    set_route_fare(client, "IVIC", 0.49)
    payload = {"driver_id": 1, "origin": "UNC", "destination": "IVIC", "payment_method": "diamantes", "fare_amount": 0.49}
    too_small = client.post("/api/rides?passenger_id=4", json=payload, headers=auth_headers(4))
    assert too_small.status_code == 400 and "0.50" in too_small.json()["detail"]
    assert balance(client, 4) == 5

    set_route_fare(client, "IVIC", 0.5)
    assert client.post("/api/rides?passenger_id=4", json=payload, headers=auth_headers(4)).status_code == 200
    assert balance(client, 4) == 4.5


def test_fare_comes_from_the_route_catalog_not_the_phone(client):
    give_diamonds(client, 4, 5)
    cheat = {"driver_id": 1, "origin": "UNC", "destination": "IVIC", "payment_method": "diamantes", "fare_amount": 0.5}
    ride = client.post("/api/rides?passenger_id=4", json=cheat, headers=auth_headers(4)).json()
    assert ride["fare_amount"] == 2.0  # Tarifa de la ruta UNC → IVIC
    assert balance(client, 4) == 3
    client.put(f"/api/rides/{ride['id']}/status", json={"status": "rechazado"}, headers=auth_headers(1))

    unknown = {**cheat, "destination": "LUNA"}
    assert client.post("/api/rides?passenger_id=4", json=unknown, headers=auth_headers(4)).status_code == 400

# --- Enlaces -------------------------------------------------------------------

def test_links_request_accept_and_remove(client):
    code_1 = friend_code(client, 1)
    assert code_1.startswith("Li-") and len(code_1) == 7

    assert client.post("/api/links", json={"code": friend_code(client, 4)}, headers=auth_headers(4)).status_code == 400
    assert client.post("/api/links", json={"code": "Li-ZZZZ"}, headers=auth_headers(4)).status_code == 404

    request = client.post("/api/links", json={"code": code_1}, headers=auth_headers(4)).json()
    assert client.post("/api/links", json={"code": code_1}, headers=auth_headers(4)).status_code == 409
    incoming = client.get("/api/links", headers=auth_headers(1)).json()["incoming"]
    assert incoming[0]["name"] == "Sofia"

    # Si el otro también envía el código, el enlace se acepta.
    mutual = client.post("/api/links", json={"code": friend_code(client, 4)}, headers=auth_headers(1))
    assert mutual.status_code == 201
    links = client.get("/api/links", headers=auth_headers(4)).json()["links"]
    assert links[0]["name"] == "Jairo"
    assert links[0]["bond"] == "nuevo"
    assert links[0]["element"]["symbol"] == "H"

    # Un tercero no puede aceptar ni borrar el enlace ajeno.
    assert client.delete(f"/api/links/{request['link_id']}", headers=auth_headers(2)).status_code == 404
    assert client.delete(f"/api/links/{request['link_id']}", headers=auth_headers(4)).status_code == 200
    assert client.get("/api/links", headers=auth_headers(4)).json()["links"] == []


# --- Niveles y Reacción del día -------------------------------------------------

def test_levels_follow_the_periodic_table():
    assert [threshold_for(z) for z in (1, 2, 3, 4)] == [0, 50, 150, 300]
    assert level_for(0)["symbol"] == "H"
    assert level_for(149)["symbol"] == "He"
    lithium = level_for(150)
    assert (lithium["z"], lithium["symbol"], lithium["next_symbol"], lithium["next_threshold"]) == (3, "Li", "Be", 300)
    assert level_for(10**9)["symbol"] == "Kr"
    assert level_for(10**9)["next_threshold"] is None


def test_daily_reaction_awards_fe_once(client, monkeypatch):
    day = quiz_module.venezuela_today()
    _, _, correct, _ = quiz_module.question_for(day)

    today = client.get("/api/quiz/today", headers=auth_headers(4)).json()
    assert today["answered"] is False
    assert len(today["options"]) == 3
    assert "correct_index" not in today  # La respuesta no se filtra antes de contestar

    before = client.get("/api/users/me/summary", headers=auth_headers(4)).json()
    answer = client.post("/api/quiz/today", json={"option": correct}, headers=auth_headers(4)).json()
    assert answer["correct"] is True and answer["fe_awarded"] == 10
    after = client.get("/api/users/me/summary", headers=auth_headers(4)).json()
    assert after["points"] == before["points"] + 10
    assert after["level"]["fe_lifetime"] == before["level"]["fe_lifetime"] + 10

    again = client.post("/api/quiz/today", json={"option": correct}, headers=auth_headers(4))
    assert again.status_code == 409
    assert client.get("/api/quiz/today", headers=auth_headers(4)).json()["answered"] is True


def test_quiz_correct_answer_position_varies():
    from datetime import date, timedelta

    start = date(2026, 1, 1)
    positions = {quiz_module.question_for(start + timedelta(days=i))[2] for i in range(30)}
    assert len(positions) > 1


# --- Foto de perfil, niveles y administrador -------------------------------------

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_avatar_upload_replace_and_delete(client):
    headers = auth_headers(4)
    fake = client.post("/api/users/me/avatar", files={"photo": ("x.png", b"<script>", "image/png")}, headers=headers)
    assert fake.status_code == 400  # Se valida la firma real del archivo

    big = client.post("/api/users/me/avatar", files={"photo": ("x.png", PNG + b"0" * (2 * 1024 * 1024), "image/png")}, headers=headers)
    assert big.status_code == 413

    first = client.post("/api/users/me/avatar", files={"photo": ("a.png", PNG, "image/png")}, headers=headers).json()
    assert first["avatar_url"].startswith("/media/avatars/4-") and first["avatar_url"].endswith(".png")
    assert client.get(first["avatar_url"]).content == PNG

    second = client.post("/api/users/me/avatar", files={"photo": ("b.png", PNG, "image/png")}, headers=headers).json()
    assert client.get(first["avatar_url"]).status_code == 404  # La anterior se borra
    assert client.get("/api/users/me", headers=headers).json()["avatar_url"] == second["avatar_url"]

    assert client.delete("/api/users/me/avatar", headers=headers).json() == {"avatar_url": None}
    assert client.get(second["avatar_url"]).status_code == 404
    assert client.post("/api/users/me/avatar", files={"photo": ("a.png", PNG, "image/png")}).status_code == 401


def test_levels_table_marks_progress_and_perks(client):
    with client.session_factory() as db:
        db.execute(text("UPDATE users SET fe_lifetime = 160 WHERE id = 4"))
        db.commit()
    table = client.get("/api/levels", headers=auth_headers(4)).json()
    assert table["current"]["symbol"] == "Li"
    assert table["current"]["next_perk"]["symbol"] == "C"
    elements = table["elements"]
    assert len(elements) == 36
    assert [e["symbol"] for e in elements if e["unlocked"]] == ["H", "He", "Li"]
    assert next(e for e in elements if e["current"])["symbol"] == "Li"
    assert next(e for e in elements if e["symbol"] == "Fe")["perk"].startswith("10 %")


def test_summary_flags_admins(client):
    assert client.get("/api/users/me/summary", headers=auth_headers(4)).json()["is_admin"] is False
    assert client.get("/api/users/me/summary", headers=ADMIN).json()["is_admin"] is True


def test_same_pair_earns_fe_on_at_most_three_rides_a_day(client):
    from app.links_service import MAX_REWARDED_RIDES_PER_PAIR_PER_DAY, RIDE_FE

    def complete_ride():
        ride = client.post(
            "/api/rides?passenger_id=4",
            json={"driver_id": 1, "origin": "UNC", "destination": "IVIC", "payment_method": "efectivo", "fare_amount": 2},
            headers=auth_headers(4),
        ).json()
        for status in ("aceptado", "en_curso", "completado"):
            client.put(f"/api/rides/{ride['id']}/status", json={"status": status}, headers=auth_headers(1))
        return ride["id"]

    start = client.get("/api/fe-store", headers=auth_headers(4)).json()["points"]
    for _ in range(MAX_REWARDED_RIDES_PER_PAIR_PER_DAY + 1):
        complete_ride()
    end = client.get("/api/fe-store", headers=auth_headers(4)).json()["points"]
    assert end - start == RIDE_FE * MAX_REWARDED_RIDES_PER_PAIR_PER_DAY


# --- Innova: presencia de conductores y vencimiento de solicitudes ---

def test_driver_seen_long_ago_is_not_offered(client):
    from datetime import timedelta
    from app.models import DriverProfile
    from app.timeutil import utcnow

    db = client.session_factory()
    profile = db.query(DriverProfile).filter(DriverProfile.verification_status == "aprobado").first()
    driver_id = profile.user_id
    profile.is_available = True
    profile.last_seen_at = utcnow() - timedelta(hours=2)
    db.commit()
    db.close()

    drivers = client.get("/api/drivers", headers=auth_headers(4)).json()
    assert not any(d["user_id"] == driver_id and d["is_available"] for d in drivers)

    db = client.session_factory()
    db.query(DriverProfile).filter(DriverProfile.user_id == driver_id).update({"last_seen_at": utcnow()})
    db.commit()
    db.close()
    drivers = client.get("/api/drivers", headers=auth_headers(4)).json()
    assert any(d["user_id"] == driver_id and d["is_available"] for d in drivers)


def test_unanswered_request_expires_and_refunds(client):
    from datetime import timedelta
    from app import main
    from app.models import Ride, User
    from app.timeutil import utcnow

    db = client.session_factory()
    passenger = db.query(User).filter(User.id == 4).first()
    driver = db.query(User).filter(User.id != 4, User.driver_profile != None).first()  # noqa: E711
    ride = Ride(
        passenger_id=passenger.id, driver_id=driver.id, origin="UNC", destination="BIBLIOTECA",
        status="solicitado", payment_method="efectivo", fare_amount=2.5,
        created_at=utcnow() - timedelta(minutes=4),
    )
    fresh = Ride(
        passenger_id=passenger.id, driver_id=driver.id, origin="UNC", destination="BIBLIOTECA",
        status="solicitado", payment_method="efectivo", fare_amount=2.5,
        created_at=utcnow(),
    )
    db.add_all([ride, fresh])
    db.commit()
    stale_id, fresh_id = ride.id, fresh.id
    db.close()

    notices = main.expire_stale_requests()
    assert {message["ride_id"] for _, message in notices} == {stale_id}
    assert all(message["reason"] == "vencido" for _, message in notices)

    db = client.session_factory()
    assert db.get(Ride, stale_id).status == "cancelado"
    assert db.get(Ride, fresh_id).status == "solicitado"
    db.close()
