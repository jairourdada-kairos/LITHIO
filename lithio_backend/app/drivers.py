"""Reglas de verificación de conductores.

Un conductor se registra como postulante y solo puede recibir viajes,
aparecer en el directorio o usar su billetera de conductor cuando el
administrador aprueba su postulación (datos, inspección de la moto y luz verde).
"""
import json
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import DriverProfile, User
from .realtime import manager
from .timeutil import utcnow

# solicitud -> formulario: postulación desde una cuenta de pasajero (solicitud corta,
# el administrador habilita el formulario completo). Los registros directos de
# conductor empiezan en "pendiente" con esas dos etapas ya cumplidas.
VERIFICATION_STEPS = ["solicitud", "formulario", "pendiente", "en_revision", "inspeccion", "aprobado"]
MOTO_PHOTO_SLOTS = ("frente", "lado", "placa")
VERIFICATION_STATUSES = set(VERIFICATION_STEPS) | {"rechazado"}

STATUS_MESSAGES = {
    "solicitud": "Recibimos tu solicitud. Te avisaremos cuando puedas llenar el formulario de conductor.",
    "formulario": "¡Tu solicitud fue aceptada! Completa los datos de tu moto, sus fotos y propone tu cita de revisión.",
    "pendiente": "Recibimos tu postulación. Pronto empezaremos a revisar tus datos.",
    "en_revision": "Estamos verificando tus datos y documentos.",
    "inspeccion": "Tus datos están en orden. Te contactaremos para inspeccionar tu moto.",
    "aprobado": "¡Tu cuenta de conductor está activa!",
    "rechazado": "Tu postulación no fue aprobada. Revisa la nota del administrador.",
}


def driver_profile(db: Session, user: User) -> DriverProfile | None:
    return db.query(DriverProfile).filter(DriverProfile.user_id == user.id).first()


def is_approved(profile: DriverProfile | None) -> bool:
    return profile is not None and profile.verification_status == "aprobado"


def require_approved_driver(db: Session, user: User) -> DriverProfile:
    profile = driver_profile(db, user)
    if profile is None:
        raise HTTPException(status_code=403, detail="Esta cuenta no tiene perfil de conductor.")
    if not is_approved(profile):
        raise HTTPException(
            status_code=403,
            detail="Tu postulación de conductor aún está en revisión. Te avisaremos cuando sea aprobada.",
        )
    return profile


def _json(value: str | None):
    try:
        return json.loads(value) if value else None
    except ValueError:
        return None


def moto_photo_files(profile: DriverProfile) -> dict:
    return _json(profile.moto_photos) or {}


def application_payload(user: User, profile: DriverProfile) -> dict:
    status = profile.verification_status
    reached = VERIFICATION_STEPS.index(status) if status in VERIFICATION_STEPS else -1
    return {
        "user_id": user.id,
        "name": user.name,
        "last_name": user.last_name,
        "email": user.email,
        "status": status,
        "message": STATUS_MESSAGES.get(status, ""),
        "notes": profile.verification_notes,
        "inspection_date": profile.inspection_date,
        "inspection_proposed": profile.inspection_proposed,
        "request": _json(profile.request_answers) or None,
        "photos": [slot for slot in MOTO_PHOTO_SLOTS if slot in (_json(profile.moto_photos) or {})],
        "submitted_at": profile.submitted_at.isoformat() if profile.submitted_at else None,
        "reviewed_at": profile.reviewed_at.isoformat() if profile.reviewed_at else None,
        "steps": [
            {"key": key, "done": reached >= index}
            for index, key in enumerate(VERIFICATION_STEPS)
        ],
        "moto": {
            "brand_model": profile.moto_brand_model,
            "color": profile.moto_color,
            "plate": profile.plate,
            "year": profile.moto_year,
            "helmet_provided": profile.helmet_provided,
        },
    }


# Estados del ciclo de vida de un viaje compartidos entre módulos.
OPEN_RIDE_STATUSES = ("solicitado", "aceptado", "en_camino", "en_curso")
BUSY_RIDE_STATUSES = ("aceptado", "en_camino", "en_curso")

# La placa del conductor solo se muestra cuando ya aceptó ese viaje: antes,
# nadie (ni el directorio de conductores ni una solicitud pendiente) la ve.
PLATE_VISIBLE_STATUSES = ("aceptado", "en_camino", "en_curso", "completado")


def visible_plate(ride, profile: DriverProfile | None) -> str | None:
    if not profile or getattr(ride, "status", None) not in PLATE_VISIBLE_STATUSES:
        return None
    return profile.plate


# Un conductor "disponible" solo cuenta si la app está abierta (WebSocket conectado)
# o se cerró hace poco: con la app en segundo plano sigue recibiendo la notificación.
# Así, quien cerró la app hace horas no recibe pedidos que nunca va a ver.
PRESENCE_WINDOW = timedelta(minutes=15)


def is_online(profile: DriverProfile) -> bool:
    if manager.is_connected(profile.user_id):
        return True
    seen = profile.last_seen_at
    return seen is not None and utcnow() - seen <= PRESENCE_WINDOW


def is_reachable(profile: DriverProfile | None) -> bool:
    """Disponible y conectado (o visto hace poco)."""
    return profile is not None and bool(profile.is_available) and is_online(profile)
