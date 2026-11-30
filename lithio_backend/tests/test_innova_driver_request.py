"""Postulación de conductor en dos etapas desde una cuenta de pasajero (Innova)."""
from tests.test_api import auth_headers, client  # noqa: F401  (fixture compartido)

ADMIN = {"Authorization": "Bearer test-admin"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

FORM = {
    "moto_brand_model": "Bera SBR 150",
    "moto_color": "Rojo",
    "plate": "ab-12 cd",
    "moto_year": 2022,
    "license_number": "LIC-12345",
    "mobile_payment_number": "04141234567",
    "mobile_payment_bank": "Banesco",
    "mobile_payment_id": "V12345678",
    "inspection_proposed": "Viernes 5 dic, 10:00 a. m.",
}


def test_passenger_requests_to_drive_in_two_stages(client, tmp_path, monkeypatch):
    from app.routers import driver_applications

    monkeypatch.setattr(driver_applications, "MOTO_PHOTO_DIR", tmp_path)
    sofia = auth_headers(4)
    request = client.post(
        "/api/drivers/apply",
        json={"has_own_moto": True, "has_license": True, "moto_brand_model": "Bera SBR 150"},
        headers=sofia,
    )
    assert request.status_code == 201
    assert request.json()["status"] == "solicitud"
    assert client.get("/api/users/me", headers=sofia).json()["driver_status"] == "solicitud"
    # Una segunda solicitud no duplica la postulación.
    again = client.post(
        "/api/drivers/apply",
        json={"has_own_moto": True, "has_license": True, "moto_brand_model": "Otra"},
        headers=sofia,
    )
    assert again.status_code == 409

    # Antes de que el administrador lo habilite, el formulario está cerrado.
    assert client.put("/api/drivers/me/application", json=FORM, headers=sofia).status_code == 409
    pending = client.get("/api/admin/driver-applications", headers=ADMIN).json()
    assert any(item["user_id"] == 4 and item["request"]["has_own_moto"] for item in pending)
    client.put("/api/admin/driver-applications/4", json={"status": "formulario"}, headers=ADMIN)

    # Sin las 3 fotos no se puede enviar.
    assert client.put("/api/drivers/me/application", json=FORM, headers=sofia).status_code == 400
    for slot in ("frente", "lado", "placa"):
        upload = client.post(
            f"/api/drivers/me/application/photos/{slot}",
            files={"photo": ("moto.png", PNG, "image/png")},
            headers=sofia,
        )
        assert upload.status_code == 200, upload.text
    assert upload.json()["photos"] == ["frente", "lado", "placa"]

    sent = client.put("/api/drivers/me/application", json=FORM, headers=sofia)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "pendiente"
    assert sent.json()["inspection_proposed"] == FORM["inspection_proposed"]

    # Las fotos son privadas: solo el administrador las ve.
    assert client.get("/api/admin/driver-applications/4/photos/frente", headers=sofia).status_code == 403
    assert client.get("/api/admin/driver-applications/4/photos/frente", headers=ADMIN).status_code == 200

    client.put("/api/admin/driver-applications/4", json={"status": "aprobado"}, headers=ADMIN)
    me = client.get("/api/users/me", headers=sofia).json()
    assert me["role"] == "ambos" and me["driver_status"] == "aprobado"
