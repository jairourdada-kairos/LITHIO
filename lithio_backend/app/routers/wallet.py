"""Billetera de diamantes: saldo, recargas, envíos a enlaces, donaciones al
Fondo Solidario, retiros y canjes del taller aliado para conductores.

Las recargas y las donaciones por Pago Móvil se pagan al Pago Móvil del
administrador (los datos de su perfil de conductor), llevan la captura del
pago y quedan en revisión hasta que el administrador las aprueba."""
import secrets
from ..rate_limit import rate_limit
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import wallet_service as wallet
from ..admin_alerts import alert_admins
from ..auth import admin_users, get_current_user, is_admin, require_admin
from ..config import BINANCE_PAY_ID, BINANCE_PAY_URL, EVIDENCE_DIR
from ..database import get_db
from ..drivers import require_approved_driver
from ..links_service import are_linked
from datetime import timezone

from ..config import VENEZUELA_TZ
from ..models import DriverProfile, ExchangeRate, User, WalletTransaction, WorkshopReward
from ..realtime import manager
from ..validation import normalize_payment_reference, payment_reference_key
from .legal import require_current_terms
from .. import push_service
from .profile import _detect_format, commit_or_discard, safe_evidence_path

RECEIPT_DIR = EVIDENCE_DIR / "wallet"
MAX_RECEIPT_BYTES = 4 * 1024 * 1024
# Movimientos que el administrador revisa a mano.
REVIEWED_KINDS = {"recarga", "donacion_pm", "retiro", "taller"}
# Movimientos que se pagan por Pago Móvil y llevan captura.
RECEIPT_KINDS = {"recarga", "donacion_pm"}

router = APIRouter(prefix="/api", tags=["billetera"])

KIND_LABELS = {
    "recarga": "Recarga",
    "retiro": "Retiro",
    "envio": "Envío",
    "recepcion": "Recibido",
    "donacion": "Donación al Fondo Solidario",
    "donacion_pm": "Donación por Pago Móvil",
    "pago_viaje": "Pago de viaje",
    "cobro_viaje": "Cobro de viaje",
    "taller": "Canje en el taller",
    "bono_bienvenida": "Bono de bienvenida",
    "combo": "Combo de viajes",
    "pase_viaje": "Pase de viaje",
}


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    label: str = ""
    amount: float = 0
    status: str
    counterpart_name: Optional[str] = None
    note: Optional[str] = None
    has_receipt: bool = False
    created_at: str = ""


class AmountIn(BaseModel):
    amount: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)


class TopupIn(AmountIn):
    reference: str = Field(min_length=4, max_length=30)
    # Por dónde se pagó la recarga: Pago Móvil del administrador o Binance Pay de LITHIO.
    method: Literal["pago_movil", "binance_pay"] = "pago_movil"


class DonationIn(AmountIn):
    method: Literal["diamantes", "pago_movil"] = "diamantes"
    reference: Optional[str] = Field(default=None, min_length=4, max_length=30)


class CreditIn(AmountIn):
    friend_code: str = Field(min_length=4, max_length=12)
    note: Optional[str] = Field(default=None, max_length=120)


class TransferIn(AmountIn):
    to_code: str = Field(min_length=4, max_length=12)
    note: Optional[str] = Field(default=None, max_length=80)


class WithdrawalIn(AmountIn):
    destination: str = Field(min_length=6, max_length=120, description="Pago Móvil o cuenta donde recibir")


class ReviewIn(BaseModel):
    action: Literal["aprobar", "rechazar"]
    note: Optional[str] = Field(default=None, max_length=200)


class BulkReviewIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=50)
    action: Literal["aprobar", "rechazar"]
    note: Optional[str] = Field(default=None, max_length=200)


def serialize(db: Session, tx: WalletTransaction) -> TransactionOut:
    counterpart = db.get(User, tx.counterpart_id) if tx.counterpart_id else None
    return TransactionOut(
        id=tx.id,
        kind=tx.kind,
        label=KIND_LABELS.get(tx.kind, tx.kind),
        amount=wallet.as_diamonds(tx.amount_cents),
        status=tx.status,
        counterpart_name=counterpart.name if counterpart else None,
        note=tx.note,
        has_receipt=bool(tx.receipt_file),
        created_at=tx.created_at.isoformat() if tx.created_at else "",
    )


def pago_movil_destination(db: Session) -> Optional[dict]:
    """Pago Móvil donde se pagan recargas y donaciones: el del administrador."""
    for admin in admin_users(db):
        profile = db.query(DriverProfile).filter(DriverProfile.user_id == admin.id).first()
        if profile and profile.mobile_payment_number:
            return {
                "holder": " ".join(filter(None, [admin.name, admin.last_name])),
                "phone": profile.mobile_payment_number,
                "bank": profile.mobile_payment_bank,
                "id_number": profile.mobile_payment_id,
            }
    return None


def binance_pay_destination() -> Optional[dict]:
    """Binance Pay donde se pagan las recargas (BINANCE_PAY_ID del .env); None si no está configurado."""
    if not BINANCE_PAY_ID:
        return None
    return {"pay_id": BINANCE_PAY_ID, "url": BINANCE_PAY_URL}


def fund_stats(db: Session) -> dict:
    # Las donaciones con iones se guardan en negativo; las de Pago Móvil, en positivo.
    donated = db.query(func.coalesce(func.sum(func.abs(WalletTransaction.amount_cents)), 0)).filter(
        WalletTransaction.kind.in_(["donacion", "donacion_pm"]), WalletTransaction.status == "aprobado"
    ).scalar()
    donors = db.query(func.count(func.distinct(WalletTransaction.user_id))).filter(
        WalletTransaction.kind.in_(["donacion", "donacion_pm"]), WalletTransaction.status == "aprobado"
    ).scalar()
    return {"donated": wallet.as_diamonds(donated), "donors": donors}


@router.get("/wallet")
def get_wallet(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    transactions = (
        db.query(WalletTransaction)
        # Los pases de combo no mueven diamantes: no van en el historial de la billetera.
        .filter(WalletTransaction.user_id == user.id, WalletTransaction.kind != "pase_viaje")
        .order_by(WalletTransaction.id.desc())
        .limit(40)
        .all()
    )
    return {
        "balance": wallet.as_diamonds(user.diamonds_cents or 0),
        "points": user.points,
        "friend_code": user.friend_code,
        "transactions": [serialize(db, tx) for tx in transactions],
        "fund": fund_stats(db),
        "pago_movil": pago_movil_destination(db),
        "binance_pay": binance_pay_destination(),
        "ride_passes": wallet.active_passes(db, user.id),
        "passes_expire_at": wallet.next_pass_expiry(db, user.id),
    }


def _normalize_payment_reference(reference: str | None) -> str:
    try:
        cleaned = normalize_payment_reference(reference)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return payment_reference_key(cleaned)


def _ensure_unique_reference(db: Session, reference: str) -> str:
    """Impide reutilizar una misma referencia de Pago Móvil o Binance Pay."""
    normalized = _normalize_payment_reference(reference)
    existing = (
        db.query(WalletTransaction.reference)
        .filter(
            WalletTransaction.kind.in_(("recarga", "donacion_pm")),
            WalletTransaction.status != "rechazado",
            WalletTransaction.reference.isnot(None),
        )
        .all()
    )
    for (stored,) in existing:
        if stored and payment_reference_key(stored) == normalized:
            raise HTTPException(
                status_code=409,
                detail="Esta referencia de pago ya fue registrada.",
            )
    return reference.strip()


@router.post("/wallet/topups", status_code=201, response_model=TransactionOut, dependencies=[Depends(require_current_terms), Depends(rate_limit("billetera", 20, 600))])
async def request_topup(data: TopupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def _sync():
        cents = wallet.to_cents(data.amount)
        if cents > wallet.MAX_TOPUP_CENTS:
            raise HTTPException(status_code=400, detail="La recarga máxima es de Li⁺ 500.")
        if data.method == "binance_pay" and not binance_pay_destination():
            raise HTTPException(status_code=400, detail="La recarga por Binance Pay no está disponible. Usa Pago Móvil.")
        clean_ref = _ensure_unique_reference(db, data.reference)
        method_label = "Binance Pay" if data.method == "binance_pay" else "Pago Móvil"
        tx = wallet.record(
            db, user, "recarga", cents, status="pendiente",
            reference=clean_ref, note=f"{method_label} en revisión",
        )
        db.commit()
        return tx, clean_ref, method_label, serialize(db, tx)

    tx, clean_ref, method_label, out = await run_in_threadpool(_sync)
    await alert_admins(
        db, "recarga", "Recarga por aprobar",
        f"{user.name} pidió una recarga de Li⁺ {data.amount:.2f} por {method_label} (ref. {clean_ref}).", tx_id=tx.id,
    )
    return out


@router.post("/wallet/transfers", status_code=201, response_model=TransactionOut, dependencies=[Depends(require_current_terms), Depends(rate_limit("billetera", 20, 600))])
async def transfer(data: TransferIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def _sync():
        cents = wallet.to_cents(data.amount)
        if cents > wallet.MAX_TRANSFER_CENTS:
            raise HTTPException(status_code=400, detail="El envío máximo es de Li⁺ 50.")
        recipient = db.query(User).filter(func.upper(User.friend_code) == data.to_code.strip().upper()).first()
        # Misma respuesta si el código no existe o no es un enlace: no se puede usar para adivinar códigos.
        if not recipient or recipient.id == user.id or not are_linked(db, user.id, recipient.id):
            raise HTTPException(status_code=404, detail="No encontramos un enlace con ese código. Solo puedes enviar iones a tus enlaces.")
        # Se bloquea en orden de id (dos envíos cruzados no se traban entre sí) y el límite
        # diario se revisa con el bloqueo puesto: envíos simultáneos no pueden saltárselo.
        first, second = sorted((user.id, recipient.id))
        locked = {first: wallet.lock_user(db, first), second: wallet.lock_user(db, second)}
        sender, receiver = locked[user.id], locked[recipient.id]
        if wallet.outgoing_today_cents(db, user.id) + cents > wallet.MAX_DAILY_OUTGOING_CENTS:
            raise HTTPException(status_code=400, detail="Superas el límite diario de Li⁺ 100 en envíos y donaciones.")
        sent = wallet.record(db, sender, "envio", -cents, counterpart_id=receiver.id, note=data.note)
        wallet.record(db, receiver, "recepcion", cents, counterpart_id=sender.id, note=data.note)
        db.commit()
        push_service.notify(
            db, receiver.id, f"Recibiste Li⁺ {wallet.as_diamonds(cents):.2f}",
            f"{sender.name} te envió iones." + (f" «{data.note}»" if data.note else ""),
            {"type": "WALLET_UPDATED"},
        )
        return cents, sender.name, receiver.id, serialize(db, sent)

    cents, sender_name, receiver_id, out = await run_in_threadpool(_sync)
    await manager.send_personal_message(
        {"type": "WALLET_UPDATED", "reason": "recepcion", "amount": wallet.as_diamonds(cents), "from": sender_name},
        user_id=receiver_id,
    )
    return out


@router.post("/wallet/donations", status_code=201, response_model=TransactionOut, dependencies=[Depends(require_current_terms), Depends(rate_limit("billetera", 20, 600))])
async def donate(data: DonationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def _sync():
        cents = wallet.to_cents(data.amount)
        if data.method == "pago_movil":
            if not data.reference:
                raise HTTPException(status_code=400, detail="Escribe la referencia del Pago Móvil.")
            if cents > wallet.MAX_TOPUP_CENTS:
                raise HTTPException(status_code=400, detail="La donación máxima por Pago Móvil es de Li⁺ 500.")
            clean_ref = _ensure_unique_reference(db, data.reference)
            # No suma al saldo de quien dona: va al Fondo Solidario cuando el administrador la confirma.
            tx = WalletTransaction(
                user_id=user.id, kind="donacion_pm", amount_cents=cents, status="pendiente",
                reference=clean_ref, note="Fondo Solidario LITHIO · Pago Móvil en revisión",
            )
            db.add(tx)
            db.commit()
            return tx.id, clean_ref, serialize(db, tx)
        donor = wallet.lock_user(db, user.id)
        if wallet.outgoing_today_cents(db, user.id) + cents > wallet.MAX_DAILY_OUTGOING_CENTS:
            raise HTTPException(status_code=400, detail="Superas el límite diario de Li⁺ 100 en envíos y donaciones.")
        tx = wallet.record(db, donor, "donacion", -cents, note="Fondo Solidario LITHIO")
        db.commit()
        return None, None, serialize(db, tx)

    tx_id, clean_ref, out = await run_in_threadpool(_sync)
    if tx_id is not None:
        await alert_admins(
            db, "donacion_pm", "Donación por confirmar",
            f"{user.name} donó Li⁺ {data.amount:.2f} por Pago Móvil (ref. {clean_ref}).", tx_id=tx_id,
        )
    return out


@router.post("/wallet/withdrawals", status_code=201, response_model=TransactionOut, dependencies=[Depends(require_current_terms), Depends(rate_limit("billetera", 20, 600))])
async def request_withdrawal(data: WithdrawalIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def _sync():
        require_approved_driver(db, user)
        cents = wallet.to_cents(data.amount)
        if cents > wallet.MAX_TOPUP_CENTS:
            raise HTTPException(status_code=400, detail="El retiro máximo por solicitud es de Li⁺ 500.")
        driver = wallet.lock_user(db, user.id)
        tx = wallet.record(
            db, driver, "retiro", -cents, status="pendiente",
            reference=data.destination.strip(), note="Retiro en revisión",
        )
        db.commit()
        return tx.id, serialize(db, tx)

    tx_id, out = await run_in_threadpool(_sync)
    await alert_admins(db, "retiro", "Retiro por pagar", f"{user.name} pidió retirar Li⁺ {data.amount:.2f}.", tx_id=tx_id)
    return out


@router.get("/wallet/workshop")
def workshop_catalog(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(WorkshopReward).filter(WorkshopReward.is_active.is_(True)).order_by(WorkshopReward.cost_cents).all()
    return [
        {"id": r.id, "title": r.title, "description": r.description, "cost": wallet.as_diamonds(r.cost_cents), "icon": r.icon}
        for r in items
    ]


@router.post("/wallet/workshop/{reward_id}/redeem", status_code=201, response_model=TransactionOut, dependencies=[Depends(require_current_terms)])
async def redeem_workshop(reward_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def _sync():
        require_approved_driver(db, user)
        reward = db.get(WorkshopReward, reward_id)
        if not reward or not reward.is_active:
            raise HTTPException(status_code=404, detail="Servicio no disponible.")
        driver = wallet.lock_user(db, user.id)
        tx = wallet.record(
            db, driver, "taller", -reward.cost_cents, status="pendiente",
            reward_id=reward.id, note=reward.title,
        )
        db.commit()
        return tx.id, reward.title, serialize(db, tx)

    tx_id, reward_title, out = await run_in_threadpool(_sync)
    await alert_admins(db, "taller", "Pedido del taller", f"{user.name} canjeó «{reward_title}» en el taller.", tx_id=tx_id)
    return out


def _own_receipt_tx(tx_id: int, user: User, db: Session) -> WalletTransaction:
    tx = db.get(WalletTransaction, tx_id)
    if not tx or (tx.user_id != user.id and not is_admin(user)):
        raise HTTPException(status_code=404, detail="Movimiento no encontrado.")
    return tx


@router.post("/wallet/transactions/{tx_id}/receipt", dependencies=[Depends(rate_limit("comprobantes", 10, 600))])
async def upload_wallet_receipt(
    tx_id: int,
    photo: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Captura del Pago Móvil de una recarga o donación en revisión."""
    def _validate():
        tx = _own_receipt_tx(tx_id, user, db)
        if tx.user_id != user.id:
            raise HTTPException(status_code=403, detail="Solo el titular puede adjuntar el comprobante.")
        if tx.kind not in RECEIPT_KINDS:
            raise HTTPException(status_code=400, detail="Este movimiento no lleva comprobante.")
        if tx.status != "pendiente":
            raise HTTPException(status_code=409, detail="Este movimiento ya fue revisado.")
        return tx.kind

    tx_kind = await run_in_threadpool(_validate)
    data = await photo.read(MAX_RECEIPT_BYTES + 1)
    if len(data) > MAX_RECEIPT_BYTES:
        raise HTTPException(status_code=413, detail="La foto pesa más de 4 MB.")
    extension = _detect_format(data)
    if not extension:
        raise HTTPException(status_code=400, detail="Solo se aceptan fotos JPG, PNG o WEBP.")

    def _save():
        tx = _own_receipt_tx(tx_id, user, db)
        RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{tx.id}-{secrets.token_hex(8)}.{extension}"
        (RECEIPT_DIR / filename).write_bytes(data)
        old = tx.receipt_file
        tx.receipt_file = filename
        commit_or_discard(db, RECEIPT_DIR / filename)
        old_path = safe_evidence_path(RECEIPT_DIR, old)
        if old_path:
            old_path.unlink(missing_ok=True)
        return serialize(db, tx)

    out = await run_in_threadpool(_save)
    await alert_admins(
        db, "comprobante", "Comprobante recibido",
        f"{user.name} adjuntó la captura de su {KIND_LABELS[tx_kind].lower()}.", tx_id=tx_id,
    )
    return out


@router.get("/wallet/transactions/{tx_id}/receipt")
def get_wallet_receipt(tx_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tx = _own_receipt_tx(tx_id, user, db)
    path = safe_evidence_path(RECEIPT_DIR, tx.receipt_file)
    if not path:
        raise HTTPException(status_code=404, detail="Este movimiento no tiene comprobante.")
    return FileResponse(path)


# --- Administración -----------------------------------------------------------

# Movimientos que se pagan o se cobran en bolívares.
BS_KINDS = {"recarga", "donacion_pm", "retiro"}


@router.get("/admin/wallet/pending", dependencies=[Depends(require_admin)])
def pending_transactions(db: Session = Depends(get_db)):
    """Recargas, donaciones por Pago Móvil, retiros y canjes del taller esperando revisión."""
    rows = (
        db.query(WalletTransaction)
        .filter(WalletTransaction.status == "pendiente", WalletTransaction.kind.in_(REVIEWED_KINDS))
        .order_by(WalletTransaction.id)
        .all()
    )
    result = []
    rates: dict = {}

    def rate_for(created_at):
        # Tasa BCV del día (hora de Venezuela) en que se pidió el movimiento, o la anterior más cercana.
        day = created_at.replace(tzinfo=timezone.utc).astimezone(VENEZUELA_TZ).date()
        if day not in rates:
            row = (
                db.query(ExchangeRate)
                .filter(ExchangeRate.rate_date <= day)
                .order_by(ExchangeRate.rate_date.desc())
                .first()
            )
            rates[day] = row.rate if row else None
        return rates[day]

    for tx in rows:
        owner = db.get(User, tx.user_id)
        item = serialize(db, tx).model_dump()
        rate = rate_for(tx.created_at) if tx.created_at and tx.kind in BS_KINDS else None
        item.update({
            "user_id": owner.id, "user_name": owner.name, "user_email": owner.email,
            "friend_code": owner.friend_code, "reference": tx.reference,
            # El administrador compara este monto con el Pago Móvil que recibió.
            "bcv_rate": rate,
            "amount_bs": round(abs(wallet.as_diamonds(tx.amount_cents)) * rate, 2) if rate else None,
        })
        result.append(item)
    return result


def _review_tx_sync(db: Session, tx_id: int, action: Literal["aprobar", "rechazar"], note: Optional[str]) -> tuple[dict, TransactionOut]:
    tx = db.get(WalletTransaction, tx_id)
    if not tx or tx.kind not in REVIEWED_KINDS:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado.")
    if action == "aprobar":
        wallet.approve(db, tx)
    else:
        wallet.reject(db, tx)
    if note:
        tx.note = note
    db.commit()
    label = {"recarga": "Recarga", "donacion_pm": "Donación", "retiro": "Retiro", "taller": "Canje del taller"}[tx.kind]
    amount = f"Li⁺ {abs(wallet.as_diamonds(tx.amount_cents)):.2f}"
    if tx.status == "aprobado":
        push_service.notify(db, tx.user_id, f"{label} aprobado", f"Tu {label.lower()} de {amount} fue aprobado.", {"type": "WALLET_UPDATED"})
    else:
        push_service.notify(
            db, tx.user_id, f"{label} rechazado",
            note or f"Tu {label.lower()} de {amount} no fue aprobado.", {"type": "WALLET_UPDATED"},
        )
    ws_msg = {
        "user_id": tx.user_id,
        "payload": {"type": "WALLET_UPDATED", "reason": tx.kind, "status": tx.status, "amount": wallet.as_diamonds(tx.amount_cents)},
    }
    return ws_msg, serialize(db, tx)


@router.put("/admin/wallet/transactions/{tx_id}", dependencies=[Depends(require_admin)], response_model=TransactionOut)
async def review_transaction(tx_id: int, data: ReviewIn, db: Session = Depends(get_db)):
    ws_msg, out = await run_in_threadpool(_review_tx_sync, db, tx_id, data.action, data.note)
    await manager.send_personal_message(ws_msg["payload"], user_id=ws_msg["user_id"])
    return out


@router.post("/admin/wallet/bulk", dependencies=[Depends(require_admin)])
async def bulk_review_transactions(data: BulkReviewIn, db: Session = Depends(get_db)):
    def _sync():
        results = []
        ws_notices = []
        for tx_id in data.ids:
            try:
                ws_msg, out = _review_tx_sync(db, tx_id, data.action, data.note)
                results.append({"id": tx_id, "ok": True, "status": out.status})
                ws_notices.append(ws_msg)
            except HTTPException as exc:
                db.rollback()
                results.append({"id": tx_id, "ok": False, "detail": str(exc.detail)})
            except Exception as exc:
                db.rollback()
                results.append({"id": tx_id, "ok": False, "detail": str(exc)})
        return results, ws_notices

    results, ws_notices = await run_in_threadpool(_sync)
    for ws_msg in ws_notices:
        await manager.send_personal_message(ws_msg["payload"], user_id=ws_msg["user_id"])
    return {"results": results}


@router.post("/admin/wallet/credit", status_code=201, dependencies=[Depends(require_admin)], response_model=TransactionOut)
async def credit_diamonds(data: CreditIn, db: Session = Depends(get_db)):
    """Acredita iones a mano (p. ej. un Pago Móvil recibido sin solicitud en la app)."""
    def _sync():
        target = db.query(User).filter(func.upper(User.friend_code) == data.friend_code.strip().upper()).first()
        if not target:
            raise HTTPException(status_code=404, detail="No hay ningún usuario con ese código.")
        cents = wallet.to_cents(data.amount)
        if cents > wallet.MAX_TOPUP_CENTS:
            raise HTTPException(status_code=400, detail="El máximo por acreditación es de Li⁺ 500.")
        tx = wallet.record(
            db, wallet.lock_user(db, target.id), "recarga", cents,
            note=(data.note or "").strip() or "Acreditado por el administrador",
        )
        db.commit()
        push_service.notify(
            db, target.id, f"Recibiste Li⁺ {data.amount:.2f}", "El administrador acreditó iones en tu billetera.",
            {"type": "WALLET_UPDATED"},
        )
        return target.id, serialize(db, tx)

    target_id, out = await run_in_threadpool(_sync)
    await manager.send_personal_message(
        {"type": "WALLET_UPDATED", "reason": "recarga", "status": "aprobado", "amount": data.amount}, user_id=target_id
    )
    return out


# ---------------- Catálogo del taller (administración) ----------------

class WorkshopIn(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    description: Optional[str] = Field(default=None, max_length=200)
    cost: float = Field(gt=0, le=500)
    is_active: bool = True


def workshop_admin_payload(item: WorkshopReward) -> dict:
    return {
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "cost": wallet.as_diamonds(item.cost_cents),
        "is_active": bool(item.is_active),
    }


@router.get("/admin/workshop", dependencies=[Depends(require_admin)])
def admin_workshop(db: Session = Depends(get_db)):
    return [workshop_admin_payload(r) for r in db.query(WorkshopReward).order_by(WorkshopReward.cost_cents).all()]


@router.post("/admin/workshop", status_code=201, dependencies=[Depends(require_admin)])
def create_workshop_item(data: WorkshopIn, db: Session = Depends(get_db)):
    item = WorkshopReward(title=data.title, description=data.description, cost_cents=wallet.to_cents(data.cost), is_active=data.is_active)
    db.add(item)
    db.commit()
    return workshop_admin_payload(item)


@router.put("/admin/workshop/{item_id}", dependencies=[Depends(require_admin)])
def update_workshop_item(item_id: int, data: WorkshopIn, db: Session = Depends(get_db)):
    item = db.get(WorkshopReward, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Servicio no encontrado.")
    item.title, item.description = data.title, data.description
    item.cost_cents, item.is_active = wallet.to_cents(data.cost), data.is_active
    db.commit()
    return workshop_admin_payload(item)


@router.delete("/admin/workshop/{item_id}", dependencies=[Depends(require_admin)])
def delete_workshop_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(WorkshopReward, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Servicio no encontrado.")
    # Si ya hay canjes que lo citan, solo se desactiva para no romper el historial.
    if db.query(WalletTransaction).filter(WalletTransaction.reward_id == item_id).first():
        item.is_active = False
    else:
        db.delete(item)
    db.commit()
    return {"ok": True}
