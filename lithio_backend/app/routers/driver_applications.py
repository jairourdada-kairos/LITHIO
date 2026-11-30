"""Postulación de conductores: el conductor sigue su estado y el
administrador revisa datos, cita la inspección de la moto y da la luz verde."""
import json
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..admin_alerts import alert_admins
from ..auth import get_current_user, require_admin
from ..config import EVIDENCE_DIR
from ..database import get_db
from ..drivers import (
    MOTO_PHOTO_SLOTS,
    VERIFICATION_STATUSES,
    application_payload,
    driver_profile,
    moto_photo_files,
)
from ..models import DriverProfile, User
from ..rate_limit import rate_limit
from ..realtime import manager
from .. import push_service
from ..timeutil import utcnow
from .legal import require_current_terms
from .profile import _detect_format, commit_or_discard, safe_evidence_path

router = APIRouter(prefix="/api", tags=["postulación de conductores"])

# Fotos de la moto: privadas (fuera de /media), solo las ve el administrador.
MOTO_PHOTO_DIR = EVIDENCE_DIR / "motos"
MAX_MOTO_PHOTO_BYTES = 4 * 1024 * 1024


class DriverRequestIn(BaseModel):
    """Etapa 1: solicitud corta desde la cuenta de pasajero."""
    has_own_moto: bool
    has_license: bool
    moto_brand_model: str = Field(min_length=2, max_length=60)
    note: Optional[str] = Field(default=None, max_length=300)


class DriverFormIn(BaseModel):
    """Etapa 2: formulario completo, cuando el administrador lo habilita."""
    moto_brand_model: str = Field(min_length=2, max_length=60)
    moto_color: str = Field(min_length=2, max_length=30)
    plate: str = Field(min_length=5, max_length=10)
    moto_year: Optional[int] = Field(default=None, ge=1990, le=2030)
    license_number: str = Field(min_length=5, max_length=20)
    helmet_provided: bool = True
    binance_address: Optional[str] = Field(default=None, max_length=120)
    mobile_payment_number: Optional[str] = Field(default=None, max_length=20)
    mobile_payment_bank: Optional[str] = Field(default=None, max_length=60)
    mobile_payment_id: Optional[str] = Field(default=None, max_length=20)
    bank_account_number: Optional[str] = Field(default=None, max_length=30)
    # Tentativa: el administrador la confirma o la cambia al pasar a "inspeccion".
    inspection_proposed: str = Field(min_length=5, max_length=60)

    @field_validator("plate")
    @classmethod
    def _plate(cls, value: str) -> str:
        return value.replace(" ", "").replace("-", "").upper()


@router.post(
    "/drivers/apply",
    status_code=201,
    dependencies=[Depends(require_current_terms), Depends(rate_limit("postulacion", 5, 600))],
)
async def request_to_drive(data: DriverRequestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Un pasajero pide ser conductor con su misma cuenta (sin registrarse de nuevo)."""
    profile = driver_profile(db, user)
    if profile and profile.verification_status not in {"rechazado", "eliminado"}:
        raise HTTPException(status_code=409, detail="Ya tienes una postulación de conductor en curso.")
    if profile is None:
        profile = DriverProfile(user_id=user.id, plate="", moto_color="")
        db.add(profile)
    profile.verification_status = "solicitud"
    profile.request_answers = json.dumps(data.model_dump(), ensure_ascii=False)
    profile.moto_brand_model = data.moto_brand_model
    profile.is_available = False
    profile.verification_notes = None
    profile.submitted_at = utcnow()
    db.commit()
    db.refresh(profile)
    await alert_admins(
        db, "conductor", "Quiere ser conductor",
        f"{user.name} pidió ser conductor ({data.moto_brand_model}).", user_id=user.id,
    )
    return application_payload(user, profile)


def _form_profile(db: Session, user: User) -> DriverProfile:
    profile = driver_profile(db, user)
    if not profile or profile.verification_status != "formulario":
        raise HTTPException(
            status_code=409,
            detail="El formulario de conductor se habilita cuando el administrador acepta tu solicitud.",
        )
    return profile


@router.post("/drivers/me/application/photos/{slot}", dependencies=[Depends(rate_limit("fotos_moto", 15, 600))])
async def upload_moto_photo(
    slot: str,
    photo: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if slot not in MOTO_PHOTO_SLOTS:
        raise HTTPException(status_code=404, detail="Foto no válida. Usa frente, lado o placa.")
    profile = _form_profile(db, user)
    data = await photo.read(MAX_MOTO_PHOTO_BYTES + 1)
    if len(data) > MAX_MOTO_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="La foto pesa más de 4 MB.")
    extension = _detect_format(data)
    if not extension:
        raise HTTPException(status_code=400, detail="Solo se aceptan fotos JPG, PNG o WEBP.")
    MOTO_PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{user.id}-{slot}-{secrets.token_hex(8)}.{extension}"
    (MOTO_PHOTO_DIR / filename).write_bytes(data)
    photos = moto_photo_files(profile)
    old = photos.get(slot)
    photos[slot] = filename
    profile.moto_photos = json.dumps(photos)
    commit_or_discard(db, MOTO_PHOTO_DIR / filename)
    old_path = safe_evidence_path(MOTO_PHOTO_DIR, old)
    if old_path:
        old_path.unlink(missing_ok=True)
    return application_payload(user, profile)


@router.put(
    "/drivers/me/application",
    dependencies=[Depends(require_current_terms), Depends(rate_limit("postulacion", 5, 600))],
)
async def submit_driver_form(data: DriverFormIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = _form_profile(db, user)
    missing = [slot for slot in MOTO_PHOTO_SLOTS if slot not in moto_photo_files(profile)]
    if missing:
        raise HTTPException(status_code=400, detail=f"Falta la foto de la moto: {', '.join(missing)}.")
    if not (data.mobile_payment_number or data.binance_address or data.bank_account_number):
        raise HTTPException(status_code=400, detail="Agrega al menos un dato de cobro: Pago Móvil, Binance o cuenta bancaria.")
    for field, value in data.model_dump().items():
        setattr(profile, field, value)
    profile.verification_status = "pendiente"
    profile.submitted_at = utcnow()
    db.commit()
    db.refresh(profile)
    await alert_admins(
        db, "conductor", "Conductor por verificar",
        f"{user.name} completó su formulario. Cita propuesta: {data.inspection_proposed}.", user_id=user.id,
    )
    return application_payload(user, profile)


@router.get("/admin/driver-applications/{user_id}/photos/{slot}", dependencies=[Depends(require_admin)])
def moto_photo(user_id: int, slot: str, db: Session = Depends(get_db)):
    profile = db.query(DriverProfile).filter(DriverProfile.user_id == user_id).first()
    path = safe_evidence_path(MOTO_PHOTO_DIR, moto_photo_files(profile).get(slot)) if profile else None
    if not path:
        raise HTTPException(status_code=404, detail="Foto no encontrada.")
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


class ApplicationReviewIn(BaseModel):
    status: str
    notes: Optional[str] = Field(default=None, max_length=500)
    inspection_date: Optional[str] = Field(default=None, max_length=60)


@router.get("/drivers/me/application")
def my_application(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = driver_profile(db, user)
    if not profile:
        raise HTTPException(status_code=404, detail="No tienes una postulación de conductor.")
    return application_payload(user, profile)


@router.get("/admin/driver-applications", dependencies=[Depends(require_admin)])
def list_applications(status: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(DriverProfile).join(User)
    if status:
        query = query.filter(DriverProfile.verification_status == status)
    else:
        # Las cuentas eliminadas no son postulaciones por revisar.
        query = query.filter(DriverProfile.verification_status.notin_(("aprobado", "eliminado")))
    result = []
    for profile in query.order_by(DriverProfile.submitted_at).all():
        item = application_payload(profile.user, profile)
        # Datos que el administrador necesita para verificar la identidad.
        item.update({
            "phone": profile.user.phone,
            "cedula": profile.user.cedula,
            "career": profile.user.career,
            "semester": profile.user.semester,
            "occupation": profile.user.occupation,
            "institution": profile.user.institution,
            "work_area": profile.user.work_area,
            "license_number": profile.license_number,
        })
        result.append(item)
    return result


@router.put("/admin/driver-applications/{user_id}", dependencies=[Depends(require_admin)])
async def review_application(user_id: int, data: ApplicationReviewIn, db: Session = Depends(get_db)):
    if data.status not in VERIFICATION_STATUSES:
        raise HTTPException(status_code=400, detail="Estado de postulación no válido.")
    profile = db.query(DriverProfile).filter(DriverProfile.user_id == user_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Postulación no encontrada.")
    profile.verification_status = data.status
    if data.notes is not None:
        profile.verification_notes = data.notes
    if data.inspection_date is not None:
        profile.inspection_date = data.inspection_date
    profile.reviewed_at = utcnow()
    if data.status != "aprobado":
        profile.is_available = False
    elif profile.user.role == "pasajero":
        # Postulación desde una cuenta de pasajero: conserva los dos modos.
        profile.user.role = "ambos"
    db.commit()
    payload = application_payload(profile.user, profile)
    # El conductor ve el cambio al instante si tiene la app abierta.
    await manager.send_personal_message({"type": "DRIVER_APPLICATION_UPDATED", "application": payload}, user_id=user_id)
    messages = {
        "formulario": ("¡Tu solicitud fue aceptada!", "Abre LITHIO y completa tu formulario de conductor."),
        "en_revision": ("Revisamos tu postulación", "Estamos verificando tus datos de conductor."),
        "inspeccion": ("Cita de inspección", f"Revisaremos tu moto: {profile.inspection_date or 'te contactaremos'}."),
        "aprobado": ("¡Luz verde, conductor!", "Tu cuenta está activa. Ya puedes recibir viajes en LITHIO."),
        "rechazado": ("Tu postulación necesita cambios", profile.verification_notes or "Revisa la nota en la app."),
    }
    if data.status in messages:
        title, body = messages[data.status]
        push_service.notify(db, user_id, title, body, {"type": "DRIVER_APPLICATION_UPDATED"})
    return payload


@router.get("/admin/drivers", dependencies=[Depends(require_admin)])
def list_all_drivers(db: Session = Depends(get_db)):
    """Todos los conductores, en cualquier estado de verificación (panel web)."""
    profiles = (
        db.query(DriverProfile).join(User)
        .filter(DriverProfile.verification_status != "eliminado")
        .order_by(User.name).all()
    )
    return [
        {
            **application_payload(profile.user, profile),
            "phone": profile.user.phone,
            "is_available": bool(profile.is_available),
            "has_push": bool(profile.user.push_token),
            "rating_avg": profile.rating_avg,
            "trips_count": profile.trips_count,
        }
        for profile in profiles
    ]
