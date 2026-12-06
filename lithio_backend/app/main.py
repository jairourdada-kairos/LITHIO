"""LITHIO: servidor (backend). Este archivo arranca la app y contiene las rutas principales.

=========================== MAPA PARA EDITAR ===========================
Busca con Ctrl+Shift+F la palabra AQUÍ: cada punto editable está comentado.

  QUÉ QUIERES CAMBIAR                         ARCHIVO
  Colores y tamaño de letra de la app         app/tema_app.py          (se ve al instante)
  Preguntas de la Reacción del día            app/quiz_questions.py    (añadir, editar, eliminar)
  Fe que da la pregunta del día               app/routers/quiz.py      (FE_REWARD)
  Fe por viaje y por reseña                   app/links_service.py     (RIDE_FE, REVIEW_FE)
  Precios de la tienda de Fe                  app/routers/fe_store.py  (COUPON_PRICES, VOUCHER_COST)
  Límites de la billetera (iones)         app/wallet_service.py
  Carreras, instituciones y áreas             app/validation.py        (CAREERS, WORK_AREAS)
  Rutas y precios de los viajes               panel web /dashboard     (o ROUTE_CATALOG en app/seed.py)
  Colores y letras del panel web              ../lithio_dashboard/style.css

CÓMO SE VE EL CAMBIO
  - tema_app.py: guarda el archivo y recarga la app (F5 en la web; cerrar y abrir en el teléfono).
  - Los demás archivos .py: guarda y haz doble clic en reiniciar_servidor.bat (tarda unos segundos).
  - style.css y páginas .html: guarda y recarga el navegador con Ctrl+F5.
========================================================================
"""
from . import config  # Carga el .env antes que cualquier otro módulo de la app
from .rate_limit import rate_limit
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from contextlib import asynccontextmanager
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, contains_eager, joinedload
from typing import List
import hashlib
import hmac
import json
import asyncio
import logging
import os
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

from . import crypto
from . import validation
from .validation import normalize_phone
from .database import engine, get_db, Base, SessionLocal
from .models import User, DriverProfile, Ride, Review, Route, Coupon
from .auth import (
    EMAIL_VERIFICATION_REQUIRED,
    FirebaseIdentity,
    get_current_user,
    get_firebase_identity,
    get_user_for_identity,
    is_admin,
    require_admin,
    require_allowed_identity_email,
    session_is_current,
    verify_firebase_token,
)
from .schemas import (
    AdminDriverCreate, AdminDriverUpdate, AdminProfileUpdate,
    AdminRouteIn, AdminRouteUpdate,
    UserResponse, SwitchRoleRequest, DriverCardItem, DriverFinancialResponse,
    AdminProfileResponse, AdminDriverResponse, AdminRouteResponse,
    ToggleAvailabilityRequest, RideCreate, RideStatusUpdate,
    RideResponse, ReviewCreate, ReviewResponse,
    PassengerRegisterRequest, DriverRegisterRequest,
    FavoriteDriverRequest, UrgentRideCreate,
)
from .seed import ROUTE_CATALOG, seed_database
from . import wallet_service
from .drivers import BUSY_RIDE_STATUSES, OPEN_RIDE_STATUSES, is_approved, is_reachable, require_approved_driver, visible_plate
from .links_service import (
    MAX_REWARDED_RIDES_PER_PAIR_PER_DAY,
    PRIORITY_LEVEL,
    REVIEW_FE,
    RIDE_FE,
    award_fe,
    level_for,
    user_z,
)
from . import push_service
from . import security_log
from . import retention_service
from .routers import app_version, driver_applications, fe_store, legal, links, profile, quiz, rates, recovery, retention, ride_details, theme, wallet, zones
from .timeutil import utcnow

ACTIVE_RIDE_STATUSES = OPEN_RIDE_STATUSES
VENEZUELA_TZ = config.VENEZUELA_TZ
logger = logging.getLogger("lithio")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Falla al arrancar si faltan las claves de cifrado, antes de tocar datos.
    crypto.validate_configuration()
    # Y si alguna ruta de administrador quedó sin require_admin.
    security_log.assert_admin_routes_protected(_app)
    # Crear tablas, migrar columnas, cifrar datos heredados y sembrar datos iniciales
    Base.metadata.create_all(bind=engine)
    seed_database()
    _grant_presence_grace()
    reminders = asyncio.create_task(retention_service.reminders_loop())
    expiry = asyncio.create_task(ride_expiry_loop())
    yield
    reminders.cancel()
    expiry.cancel()


app = FastAPI(
    title="LITHIO API",
    description="Linked Intelligent Transport for Higher Innovative Opportunities (Transporte Inteligente Vinculado para Oportunidades Innovadoras).",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if config.API_DOCS_ENABLED else None,
    redoc_url="/redoc" if config.API_DOCS_ENABLED else None,
    openapi_url="/openapi.json" if config.API_DOCS_ENABLED else None,
)

# Configuración de CORS
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:8080,http://127.0.0.1:8080",
    ).split(",")
    if origin.strip()
]
if "*" in cors_origins:
    raise ValueError("CORS_ALLOWED_ORIGINS no puede incluir el origen comodín.")

app.include_router(wallet.router)
app.include_router(zones.router)
app.include_router(links.router)
app.include_router(quiz.router)
app.include_router(driver_applications.router)
app.include_router(profile.router)
app.include_router(fe_store.router)
app.include_router(rates.router)
app.include_router(ride_details.router)
app.include_router(recovery.router)
app.include_router(app_version.router)
app.include_router(retention.router)
app.include_router(legal.router)
app.include_router(theme.router)

# Fotos de perfil subidas por los usuarios.
config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=config.MEDIA_DIR), name="media")

security_log.configure_security_log()
app.middleware("http")(security_log.audit_admin_requests)
app.middleware("http")(security_log.add_security_headers)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    # En local, permite la web de Expo abierta por localhost o por la IP local de la PC.
    allow_origin_regex=None
    if config.IS_PRODUCTION
    else r"http://(localhost|127\.0\.0\.1|(\d{1,3}\.){3}\d{1,3}):80(8[0-2]|00)",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Session-Id"],
    # La app web necesita leerla para cerrar la sesión cuando otro dispositivo entra.
    expose_headers=["X-Session-Replaced", "X-Email-Verification", "X-Email-Domain", "X-Terms-Required"],
)

# Montar Dashboard Web (HTML / CSS / JS)
dashboard_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "lithio_dashboard"))
if os.path.isdir(dashboard_dir):
    app.mount("/dashboard", StaticFiles(directory=dashboard_dir, html=True), name="dashboard")

# Versión web de la app para pasajeros y conductores (iPhone, computadoras), compilada
# con scripts/exportar_web.ps1. Va en la misma dirección que la API: un solo link.
web_app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "lithio_mobile", "dist-web"))
class _FreshWebApp(StaticFiles):
    """Sirve la web de la app pidiendo al navegador que revise si hay versión nueva (sin esto, muestra la vieja)."""

    async def get_response(self, path, scope):
        if path.lower().endswith(".map"):
            return PlainTextResponse("Not Found", status_code=404)
        response = await super().get_response(path, scope)
        # Los archivos de _expo/static llevan un hash en el nombre: se guardan un año sin volver a preguntar.
        # En Windows la ruta llega con "\", por eso se normaliza.
        if path.replace("\\", "/").startswith("_expo/static/") and response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/app", _FreshWebApp(directory=web_app_dir, html=True, check_dir=False), name="web_app")

# Página de descarga del APK con la guía de instalación. El .apk no va en git:
# lo baja de Expo scripts/actualizar_descarga.ps1 (también al final de generar_apk).
download_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "lithio_descarga"))
APK_NAME = "LITHIO.apk"
# En la nube el APK vive en el disco permanente (/data/descarga/LITHIO.apk): el enlace
# de Expo vence a los 14 días y el .apk no entra en la imagen de Docker.
APK_PATH = os.getenv("APK_PATH", "").strip()
# Si existe, el APK se descarga desde fuera (p. ej. GitHub Releases) y Railway no
# paga el tráfico: el enlace de siempre solo redirige. Vacía = se sirve del disco.
APK_URL = os.getenv("APK_URL", "").strip()


@app.api_route(f"/descargar/{APK_NAME}", methods=["GET", "HEAD"], include_in_schema=False)
def download_apk():
    if APK_URL:
        return RedirectResponse(url=APK_URL, status_code=302)
    candidates = [p for p in (APK_PATH, os.path.join(download_dir, APK_NAME)) if p]
    path = next((p for p in candidates if os.path.isfile(p)), None)
    if not path:
        raise HTTPException(status_code=404, detail="El instalador aún no está disponible.")
    # Con este tipo, Android lo reconoce como app y ofrece instalarla al terminar.
    return FileResponse(path, media_type="application/vnd.android.package-archive", filename=APK_NAME)


app.mount("/descargar", StaticFiles(directory=download_dir, html=True, check_dir=False), name="descarga")


@app.get("/")
def root_page():
    """La dirección pública abre la app; el panel de administración está en /dashboard."""
    if os.path.isfile(os.path.join(web_app_dir, "index.html")):
        return RedirectResponse(url="/app/")
    return RedirectResponse(url="/dashboard")

# -------------------------------------------------------------
# GESTOR DE CONEXIONES EN TIEMPO REAL (WEBSOCKETS)
# Permite enviar notificaciones instantáneas a los teléfonos
# -------------------------------------------------------------
from .admin_alerts import alert_admins
from .realtime import manager  # noqa: E402  (gestor compartido de WebSockets)


def serialize_ride_for_socket(ride: Ride) -> dict:
    """Resumen del viaje que viaja por WebSocket (sin datos de pago)."""
    profile = ride.driver.driver_profile if ride.driver else None
    return {
        "id": ride.id,
        "passenger_id": ride.passenger_id,
        "driver_id": ride.driver_id,
        "passenger_name": ride.passenger.name if ride.passenger else None,
        "driver_name": ride.driver.name if ride.driver else None,
        "driver_plate": visible_plate(ride, profile),
        "driver_moto_brand_model": profile.moto_brand_model if profile else None,
        "driver_moto_color": profile.moto_color if profile else None,
        "driver_is_verified": bool(profile and profile.verification_status == "aprobado"),
        "has_review": bool(ride.review),
        "origin": ride.origin,
        "destination": ride.destination,
        "is_scheduled": ride.is_scheduled,
        "scheduled_time": ride.scheduled_time,
        "status": ride.status,
        "payment_method": ride.payment_method,
        "fare_amount": ride.fare_amount,
        "points_rewarded": ride.points_rewarded,
        "created_at": ride.created_at.isoformat() if ride.created_at else None,
        "is_urgent": bool(ride.is_urgent),
    }


def _populate_ride_driver_meta(res: RideResponse, ride: Ride) -> RideResponse:
    """Completa placa, vehículo, estado verificado del conductor y si ya fue calificado."""
    profile = ride.driver.driver_profile if ride.driver else None
    res.driver_plate = visible_plate(ride, profile)
    res.driver_moto_brand_model = profile.moto_brand_model if profile else None
    res.driver_moto_color = profile.moto_color if profile else None
    res.driver_is_verified = bool(profile and profile.verification_status == "aprobado")
    res.has_review = bool(ride.review)
    return res


def _populate_ride_driver_payment(res: RideResponse, profile: DriverProfile | None) -> None:
    """Completa los datos de cobro del conductor para viajes pagados por Pago Móvil."""
    if not profile:
        return
    res.driver_mobile_payment_number = profile.mobile_payment_number
    res.driver_mobile_payment_bank = profile.mobile_payment_bank
    res.driver_mobile_payment_id = profile.mobile_payment_id
    res.driver_bank_account_number = profile.bank_account_number
    res.driver_binance_address = profile.binance_address


# Estados en los que pasajero y conductor pueden llamarse.
CONTACT_RIDE_STATUSES = {"aceptado", "en_camino", "en_curso"}


def get_active_ride(db: Session, user_id: int) -> Ride | None:
    return db.query(Ride).filter(
        (Ride.passenger_id == user_id) | (Ride.driver_id == user_id),
        Ride.status.in_(ACTIVE_RIDE_STATUSES),
    ).order_by(Ride.id.desc()).first()


def driver_is_busy(db: Session, driver_id: int, exclude_ride_id: int | None = None) -> bool:
    query = db.query(Ride.id).filter(
        Ride.driver_id == driver_id,
        Ride.status.in_(BUSY_RIDE_STATUSES),
    )
    if exclude_ride_id is not None:
        query = query.filter(Ride.id != exclude_ride_id)
    return query.first() is not None


@app.get("/webhooks/whatsapp")
async def verify_whatsapp_webhook(request: Request):
    """Endpoint de verificacion que Meta llama al guardar el webhook."""
    params = request.query_params
    verify_token = os.getenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", "")
    # Sin token configurado no se acepta nada (un token vacío igualaría a un parámetro vacío).
    if (
        verify_token
        and params.get("hub.mode") == "subscribe"
        and hmac.compare_digest(params.get("hub.verify_token", ""), verify_token)
    ):
        return PlainTextResponse(params.get("hub.challenge", ""))
    raise HTTPException(status_code=403, detail="Token de verificacion invalido")


def whatsapp_signature_is_valid(raw_body: bytes, signature_header: str | None) -> bool:
    """Meta firma cada POST con HMAC-SHA256 del cuerpo usando el App Secret.

    Sin WHATSAPP_APP_SECRET configurado no se acepta nada: no hay forma de
    saber si el mensaje viene de Meta.
    """
    secret = os.getenv("WHATSAPP_APP_SECRET", "")
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.removeprefix("sha256="))


@app.post("/webhooks/whatsapp")
async def receive_whatsapp_webhook(request: Request):
    """Recibe mensajes entrantes y actualizaciones de estado de WhatsApp."""
    raw_body = await request.body()
    if not whatsapp_signature_is_valid(raw_body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=403, detail="Firma de WhatsApp no válida")
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Cuerpo no válido") from None
    print("WhatsApp webhook recibido:", payload.get("object", "unknown"))
    return {"received": True}


def whatsapp_ride_message(recipient: str, ride: Ride, passenger_name: str) -> dict:
    """Mensaje de WhatsApp para el conductor con la nueva solicitud.

    Meta solo entrega texto libre si el conductor escribió al número en las
    últimas 24 h. Para avisos automáticos hace falta una plantilla aprobada:
    si WHATSAPP_TEMPLATE_NAME está configurada se usa, con 5 variables en este
    orden: pasajero, origen, destino, tarifa y horario.
    """
    schedule = ride.scheduled_time or "inmediato"
    fare = f"${ride.fare_amount:.2f}"
    template = os.getenv("WHATSAPP_TEMPLATE_NAME", "").strip()
    if template:
        values = [passenger_name, ride.origin, ride.destination, fare, schedule]
        return {
            "messaging_product": "whatsapp",
            "to": recipient,
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "es")},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": v} for v in values]}],
            },
        }
    return {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": (
                "LITHIO: nueva solicitud de viaje\n"
                f"Pasajero: {passenger_name}\n"
                f"Origen: {ride.origin}\n"
                f"Destino: {ride.destination}\n"
                f"Tarifa: {fare}\n"
                f"Horario: {schedule}\n"
                "Abre LITHIO para aceptarla."
            ),
        },
    }


async def notify_driver_whatsapp(driver: User, ride: Ride, passenger_name: str = "") -> str:
    """Envía una alerta por WhatsApp Cloud API cuando las credenciales están configuradas."""
    token = os.getenv("WHATSAPP_ACCESS_TOKEN")
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    if not token or not phone_number_id or not driver.phone:
        return "not_configured"

    recipient = "".join(character for character in driver.phone if character.isdigit())
    payload = json.dumps(whatsapp_ride_message(recipient, ride, passenger_name)).encode("utf-8")
    request = urllib.request.Request(
        f"https://graph.facebook.com/v22.0/{phone_number_id}/messages",
        data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST"
    )

    try:
        await asyncio.to_thread(urllib.request.urlopen, request, timeout=10)
        return "sent"
    except urllib.error.HTTPError as error:
        print("WhatsApp rechazó el aviso:", error.code, error.read()[:300])
        return "failed"
    except urllib.error.URLError:
        return "failed"

def _socket_login(identity: FirebaseIdentity, session_id: str | None) -> tuple[int, bool, dict | None]:
    """(id del usuario, sesión reemplazada, viaje activo) para quien abre el WebSocket."""
    db = SessionLocal()
    try:
        user = get_user_for_identity(identity, db)
        if not session_is_current(user, session_id):
            return user.id, True, None
        active_ride = get_active_ride(db, user.id)
        return user.id, False, serialize_ride_for_socket(active_ride) if active_ride else None
    finally:
        db.close()


def _touch_driver_presence(user_id: int) -> None:
    """Guarda la hora de la última conexión de la app (si la cuenta es de conductor)."""
    db = SessionLocal()
    try:
        db.query(DriverProfile).filter(DriverProfile.user_id == user_id).update(
            {DriverProfile.last_seen_at: utcnow()}, synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


def _grant_presence_grace() -> None:
    """Al reiniciar el servidor se caen todos los WebSockets: los conductores
    disponibles reciben una ventana de presencia nueva mientras la app se reconecta."""
    db = SessionLocal()
    try:
        db.query(DriverProfile).filter(DriverProfile.is_available.is_(True)).update(
            {DriverProfile.last_seen_at: utcnow()}, synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    user_id = None
    await websocket.accept()
    try:
        try:
            raw_auth_message = await asyncio.wait_for(
                websocket.receive_text(),
                timeout=10,
            )
        except asyncio.TimeoutError:
            await websocket.close(code=1008, reason="Tiempo de autenticación agotado")
            return

        if len(raw_auth_message) > 8192:
            await websocket.close(code=1008, reason="Mensaje de autenticación no válido")
            return

        try:
            auth_message = json.loads(raw_auth_message)
        except json.JSONDecodeError:
            await websocket.close(code=1008, reason="Mensaje de autenticación no válido")
            return

        if not isinstance(auth_message, dict) or auth_message.get("type") != "AUTH":
            await websocket.close(code=1008, reason="Autenticación requerida")
            return

        token = auth_message.get("token")
        if not isinstance(token, str) or not token:
            await websocket.close(code=1008, reason="Autenticación requerida")
            return

        # Firebase y la base de datos son llamadas que bloquean: van en un hilo para no frenar a los demás.
        identity = await asyncio.to_thread(verify_firebase_token, token)
        session_id = auth_message.get("session_id") if isinstance(auth_message.get("session_id"), str) else None
        logged_in_id, replaced, snapshot = await asyncio.to_thread(_socket_login, identity, session_id)
        if replaced:
            await websocket.send_json({"type": "SESSION_REPLACED"})
            await websocket.close(code=4001, reason="Sesión iniciada en otro dispositivo")
            return
        user_id = logged_in_id

        manager.connect(user_id, websocket, session_id)
        await asyncio.to_thread(_touch_driver_presence, user_id)
        await websocket.send_json({"type": "AUTHENTICATED", "user_id": user_id})
        # Tras cada (re)conexión el cliente recibe el viaje activo para
        # recuperar cualquier cambio de estado que se perdió estando offline.
        await websocket.send_json({"type": "ACTIVE_RIDE_SYNC", "ride": snapshot})
        while True:
            raw_message = await websocket.receive_text()
            if len(raw_message) > 8192:
                continue
            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                continue
            # Latido de la app para detectar conexiones muertas (redes móviles).
            if isinstance(message, dict) and message.get("type") == "PING":
                await websocket.send_json({"type": "PONG"})
    except WebSocketDisconnect:
        pass
    except HTTPException:
        try:
            await websocket.close(code=1008, reason="Sesión no válida")
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass
    finally:
        if user_id is not None:
            manager.disconnect(user_id, websocket)
            # Desde aquí corre la ventana de presencia (drivers.PRESENCE_WINDOW).
            try:
                await asyncio.to_thread(_touch_driver_presence, user_id)
            except Exception:
                logger.exception("No se pudo guardar la última conexión del conductor %s", user_id)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Usado por Railway/Render para saber si el servicio está vivo."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Base de datos no disponible") from None
    return {"status": "ok", "environment": config.APP_ENV}


@app.get("/api/auth/config")
def get_firebase_web_config():
    api_key = os.getenv("FIREBASE_WEB_API_KEY")
    project_id = os.getenv("FIREBASE_PROJECT_ID")
    if not api_key or not project_id:
        raise HTTPException(
            status_code=503,
            detail=(
                "Configura FIREBASE_PROJECT_ID y FIREBASE_WEB_API_KEY "
                "en lithio_backend/.env y reinicia el backend."
            ),
        )
    return {
        "apiKey": api_key,
        "authDomain": os.getenv(
            "FIREBASE_AUTH_DOMAIN",
            f"{project_id}.firebaseapp.com",
        ),
        "projectId": project_id,
    }


# -------------------------------------------------------------
# RUTAS PREDEFINIDAS Y TARIFAS
# -------------------------------------------------------------
def _serialize_route(route: Route) -> dict:
    return {
        "id": route.id,
        "origin": route.origin,
        "destination": route.destination,
        "fare_usd": route.fare_usd,
        "estimated_minutes": route.estimated_minutes,
        "popular": route.popular,
        "tag": route.tag,
        "scope": route.scope or "externa",
    }


@app.get("/api/routes")
def get_preset_routes(db: Session = Depends(get_db)):
    """Retorna las rutas más solicitadas por la comunidad UNC, IVIC, San Antonio y Caracas."""
    routes = db.query(Route).all()
    if not routes:
        for item in ROUTE_CATALOG:
            db.add(Route(**item))
        db.commit()
        routes = db.query(Route).all()
    return [_serialize_route(route) for route in routes]


@app.post(
    "/api/admin/routes",
    status_code=201,
    response_model=AdminRouteResponse,
    dependencies=[Depends(require_admin)],
)
def create_route_admin(data: AdminRouteIn, db: Session = Depends(get_db)):
    payload = data.model_dump()
    route = Route(
        origin=payload.get("origin", ""),
        destination=payload.get("destination", ""),
        fare_usd=float(payload.get("fare_usd", 2.5)),
        estimated_minutes=int(payload.get("estimated_minutes", 10)),
        popular=bool(payload.get("popular", True)),
        tag=payload.get("tag"),
        scope=payload.get("scope", "externa")
    )
    db.add(route)
    db.commit()
    db.refresh(route)
    return _serialize_route(route)


@app.put(
    "/api/admin/routes/{route_id}",
    response_model=AdminRouteResponse,
    dependencies=[Depends(require_admin)],
)
def update_route_admin(route_id: int, data: AdminRouteUpdate, db: Session = Depends(get_db)):
    payload = data.model_dump(exclude_unset=True)
    route = db.query(Route).filter(Route.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Ruta no encontrada")

    for field in ("origin", "destination", "tag"):
        if field in payload:
            setattr(route, field, payload[field])
    if "fare_usd" in payload:
        route.fare_usd = float(payload["fare_usd"])
    if "estimated_minutes" in payload:
        route.estimated_minutes = int(payload["estimated_minutes"])
    if "popular" in payload:
        route.popular = bool(payload["popular"])
    if payload.get("scope"):
        route.scope = payload["scope"]

    db.commit()
    db.refresh(route)
    return _serialize_route(route)


@app.delete("/api/admin/routes/{route_id}", dependencies=[Depends(require_admin)])
def delete_route_admin(route_id: int, db: Session = Depends(get_db)):
    route = db.query(Route).filter(Route.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Ruta no encontrada")
    db.delete(route)
    db.commit()
    return {"message": "Ruta eliminada correctamente"}


@app.post(
    "/api/admin/drivers",
    status_code=201,
    response_model=AdminDriverResponse,
    dependencies=[Depends(require_admin)],
)
def create_admin_driver(data: AdminDriverCreate, db: Session = Depends(get_db)):
    payload = data.model_dump()
    email = payload.get("email")
    if not email:
        raise HTTPException(status_code=400, detail="El correo es obligatorio")

    # Antes el panel inventaba correos driver-…@lithio.local: esas cuentas nunca podían
    # entrar a la app, pero salían disponibles y recibían viajes que nadie aceptaba.
    email = email.strip().lower()
    if email.endswith("@lithio.local"):
        raise HTTPException(status_code=400, detail="Escribe el correo real del conductor: con él entrará a la app.")
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Ya existe una cuenta con ese correo")

    user = User(
        name=payload.get("name", "Conductor"),
        last_name=payload.get("last_name"),
        age=payload.get("age"),
        email=email,
        phone=payload.get("phone", ""),
        role="conductor",
        avatar_url=payload.get("avatar_url"),
        points=100,
        fe_lifetime=100,
        xp_level=payload.get("xp_level", "Conductor UNC")
    )
    db.add(user)
    db.flush()

    driver_profile = DriverProfile(
        user_id=user.id,
        verification_status="aprobado",
        moto_brand_model=payload.get("moto_brand_model", "Bera SBR 150"),
        moto_color=payload.get("moto_color", "Negro"),
        plate=payload.get("plate", "ABC123"),
        helmet_provided=bool(payload.get("helmet_provided", True)),
        # No recibe viajes hasta que entre a la app con ese correo y se ponga disponible.
        is_available=False,
        rating_avg=float(payload.get("rating_avg", 0.0)),
        trips_count=int(payload.get("trips_count", 0)),
        current_location_tag=payload.get("current_location_tag", "Campus UNC"),
    )
    db.add(driver_profile)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
    }


@app.put(
    "/api/admin/profile/{user_id}",
    response_model=AdminProfileResponse,
    dependencies=[Depends(require_admin)],
)
def update_admin_profile(user_id: int, data: AdminProfileUpdate, db: Session = Depends(get_db)):
    payload = data.model_dump(exclude_unset=True)
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not is_admin(user):
        raise HTTPException(status_code=404, detail="Administrador no encontrado")
    # El correo es el del acceso con Firebase: cambiarlo solo aquí dejaría la cuenta desfasada.
    if "name" in payload and payload["name"]:
        user.name = " ".join(str(payload["name"]).split())
    if "phone" in payload and payload["phone"]:
        try:
            user.phone = normalize_phone(payload["phone"])
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
    db.commit()
    db.refresh(user)
    return {"id": user.id, "name": user.name, "email": user.email, "phone": user.phone}


@app.delete("/api/admin/drivers/{driver_id}", dependencies=[Depends(require_admin)])
def delete_admin_driver(driver_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == driver_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Conductor no encontrado")
    # No se borra la fila: sus viajes, reseñas y movimientos siguen en el historial de otras personas.
    profile.erase_account(db, user)
    return {"message": "Conductor eliminado correctamente"}


@app.put(
    "/api/admin/drivers/{driver_id}",
    response_model=AdminDriverResponse,
    dependencies=[Depends(require_admin)],
)
def update_admin_driver(driver_id: int, data: AdminDriverUpdate, db: Session = Depends(get_db)):
    payload = data.model_dump(exclude_unset=True)
    user = db.query(User).filter(User.id == driver_id).first()
    profile = db.query(DriverProfile).filter(DriverProfile.user_id == driver_id).first()
    if not user or not profile:
        raise HTTPException(status_code=404, detail="Conductor no encontrado")

    for field in ("name", "last_name", "phone", "avatar_url", "xp_level"):
        if field in payload:
            setattr(user, field, payload[field])
    for field in ("moto_brand_model", "moto_color", "plate", "current_location_tag"):
        if field in payload:
            setattr(profile, field, payload[field])
    if "is_available" in payload:
        profile.is_available = bool(payload["is_available"])
    if "helmet_provided" in payload:
        profile.helmet_provided = bool(payload["helmet_provided"])
    if "rating_avg" in payload:
        profile.rating_avg = float(payload["rating_avg"])
    if "trips_count" in payload:
        profile.trips_count = int(payload["trips_count"])

    db.commit()
    return {
        "id": user.id,
        "name": user.name,
        "phone": user.phone,
        "moto_brand_model": profile.moto_brand_model,
        "plate": profile.plate,
        "is_available": profile.is_available,
        "rating_avg": profile.rating_avg,
        "trips_count": profile.trips_count,
        "xp_level": user.xp_level,
    }


# -------------------------------------------------------------
# PERFILES Y ROLES DE USUARIO
# -------------------------------------------------------------
@app.get("/api/users/me", response_model=UserResponse)
def get_my_user(user: User = Depends(get_current_user)):
    return user


@app.get("/api/admin/me", response_model=AdminProfileResponse)
def get_admin_profile(user: User = Depends(require_admin)):
    return user


@app.get("/api/users/me/financial", response_model=DriverFinancialResponse)
def get_my_financial_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(DriverProfile).filter(DriverProfile.user_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Perfil de conductor no encontrado")
    return profile


@app.get("/api/users/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.id != user_id and not is_admin(current_user):
        raise HTTPException(status_code=403, detail="No puedes consultar el perfil de otro usuario.")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return user

@app.post("/api/users/{user_id}/switch-role")
def switch_user_role(
    user_id: int,
    req: SwitchRoleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Solo puedes cambiar tu propio rol.")
    if req.new_role not in {"pasajero", "conductor", "ambos"}:
        raise HTTPException(status_code=400, detail="El rol solicitado no es válido.")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if req.new_role in {"conductor", "ambos"}:
        profile = db.query(DriverProfile).filter(DriverProfile.user_id == user_id).first()
        if not profile:
            raise HTTPException(status_code=400, detail="Debes registrar un perfil de conductor primero.")
        if profile.verification_status != "aprobado":
            raise HTTPException(status_code=403, detail="Tu postulación de conductor debe estar aprobada.")
    user.role = req.new_role
    db.commit()
    return {"message": f"Rol cambiado a {req.new_role}", "role": user.role}


# -------------------------------------------------------------
# REGISTRO DE NUEVOS USUARIOS (PASAJERO Y CONDUCTOR)
# -------------------------------------------------------------
@app.get("/api/registration/options")
def registration_options():
    """Listas del registro: universidades, carreras, instituciones y áreas de trabajo."""
    return validation.registration_options()


def ensure_cedula_available(db: Session, cedula: str, owner_id: int | None = None) -> str:
    """Devuelve el índice ciego de la cédula o 409 si ya pertenece a otra cuenta."""
    cedula_hash = crypto.blind_index(cedula)
    holder = db.query(User.id).filter(User.cedula_hash == cedula_hash).first()
    if holder and holder.id != owner_id:
        raise HTTPException(status_code=409, detail="Ya existe una cuenta registrada con esa cédula.")
    return cedula_hash


def fill_missing_identity(user: User, data: PassengerRegisterRequest | DriverRegisterRequest, db: Session):
    """Completa cédula, carrera y semestre de cuentas creadas antes de estos campos."""
    if not user.cedula_hash:
        user.cedula_hash = ensure_cedula_available(db, data.cedula, owner_id=user.id)
        user.cedula = data.cedula
    user.career = user.career or data.career
    user.semester = user.semester or data.semester
    user.occupation = user.occupation or data.occupation
    user.institution = user.institution or data.institution
    user.work_area = user.work_area or data.work_area


def require_verified_email_to_link(existing: User, identity: FirebaseIdentity):
    """Una cuenta creada antes de Firebase solo se vincula si el correo está verificado."""
    if not existing.firebase_uid and not identity.email_verified:
        raise HTTPException(
            status_code=EMAIL_VERIFICATION_REQUIRED,
            detail="Este correo ya tiene un perfil en LITHIO. Verifica tu correo para vincularlo a tu cuenta.",
        )


def commit_registration(db: Session, user: User, terms_version: str) -> User:
    legal.record_acceptance(user, terms_version)
    try:
        db.commit()
    except IntegrityError:
        # Dos registros simultáneos con la misma cédula o correo.
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con esa cédula o correo.") from None
    db.refresh(user)
    return user


@app.post("/api/passengers/register", response_model=UserResponse, status_code=201, dependencies=[Depends(rate_limit("registro", 5, 600))])
def register_passenger(
    data: PassengerRegisterRequest,
    identity: FirebaseIdentity = Depends(get_firebase_identity),
    db: Session = Depends(get_db),
):
    """
    Registra un nuevo pasajero con nombres, apellidos, cédula, correo,
    carrera, semestre y teléfono (validados en schemas.RegistrationFields).
    La cuenta queda vinculada al UID de Firebase del token, nunca a uno enviado.
    """
    email = data.email
    require_allowed_identity_email(identity)
    if not identity.email or identity.email != email:
        raise HTTPException(status_code=403, detail="El correo debe coincidir con la cuenta Firebase autenticada.")
    existing = db.query(User).filter(User.firebase_uid == identity.uid).first()
    if existing:
        if existing.role == "pasajero":
            return existing
        raise HTTPException(status_code=409, detail="Esta cuenta ya tiene un perfil.")
    existing_email = db.query(User).filter(User.email == email).first()
    if existing_email:
        require_verified_email_to_link(existing_email, identity)
        if (
            identity.email_verified
            and not existing_email.firebase_uid
            and existing_email.role in {"pasajero", "ambos"}
        ):
            existing_email.firebase_uid = identity.uid
            fill_missing_identity(existing_email, data, db)
            return commit_registration(db, existing_email, data.accepted_terms_version)
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.")

    cedula_hash = ensure_cedula_available(db, data.cedula)
    new_user = User(
        name=data.name,
        last_name=data.last_name,
        age=data.age,
        email=email,
        phone=data.phone,
        cedula=data.cedula,
        cedula_hash=cedula_hash,
        career=data.career,
        semester=data.semester,
        occupation=data.occupation,
        institution=data.institution,
        work_area=data.work_area,
        role="pasajero",
        avatar_url=data.avatar_url,
        firebase_uid=identity.uid,
        points=100,  # Bono de bienvenida
        fe_lifetime=100,  # Cuenta para el nivel desde el primer día
        xp_level="Pasajero Novato"
    )
    db.add(new_user)
    db.flush()  # Obtener el ID para registrar el bono de bienvenida
    wallet_service.grant_welcome_bonus(db, new_user)
    return commit_registration(db, new_user, data.accepted_terms_version)


@app.post("/api/drivers/register", response_model=UserResponse, status_code=201, dependencies=[Depends(rate_limit("registro", 5, 600))])
async def register_driver(
    data: DriverRegisterRequest,
    identity: FirebaseIdentity = Depends(get_firebase_identity),
    db: Session = Depends(get_db),
):
    """
    Registra un nuevo conductor con datos personales, de la moto y
    métodos de pago (Binance, pago móvil, cuenta bancaria).
    """
    email = data.email
    require_allowed_identity_email(identity)
    if not identity.email or identity.email != email:
        raise HTTPException(status_code=403, detail="El correo debe coincidir con la cuenta Firebase autenticada.")
    existing = db.query(User).filter(User.firebase_uid == identity.uid).first()
    if existing:
        if existing.role == "conductor" and existing.driver_profile:
            return existing
        raise HTTPException(status_code=409, detail="Esta cuenta ya tiene un perfil.")
    existing_email = db.query(User).filter(User.email == email).first()
    if existing_email:
        require_verified_email_to_link(existing_email, identity)
        if (
            identity.email_verified
            and not existing_email.firebase_uid
            and existing_email.role in {"conductor", "ambos"}
            and existing_email.driver_profile
        ):
            existing_email.firebase_uid = identity.uid
            fill_missing_identity(existing_email, data, db)
            return commit_registration(db, existing_email, data.accepted_terms_version)
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.")

    cedula_hash = ensure_cedula_available(db, data.cedula)
    new_user = User(
        name=data.name,
        last_name=data.last_name,
        age=data.age,
        email=email,
        phone=data.phone,
        cedula=data.cedula,
        cedula_hash=cedula_hash,
        career=data.career,
        semester=data.semester,
        occupation=data.occupation,
        institution=data.institution,
        work_area=data.work_area,
        role="conductor",
        avatar_url=data.avatar_url,
        firebase_uid=identity.uid,
        points=100,
        fe_lifetime=100,
        xp_level="Conductor Novato"
    )
    db.add(new_user)
    db.flush()  # Obtener el ID antes del commit
    wallet_service.grant_welcome_bonus(db, new_user)

    driver_profile = DriverProfile(
        user_id=new_user.id,
        moto_brand_model=data.moto_brand_model,
        moto_color=data.moto_color,
        plate=data.plate,
        helmet_provided=data.helmet_provided,
        # No aparece en el directorio hasta que el administrador lo apruebe.
        is_available=False,
        verification_status="pendiente",
        license_number=data.license_number,
        moto_year=data.moto_year,
        rating_avg=0.0,
        trips_count=0,
        current_location_tag="Entrada UNC - Altos Mirandinos",
        binance_address=data.binance_address,
        mobile_payment_number=data.mobile_payment_number,
        mobile_payment_bank=data.mobile_payment_bank,
        mobile_payment_id=data.mobile_payment_id,
        bank_account_number=data.bank_account_number
    )
    db.add(driver_profile)
    registered = commit_registration(db, new_user, data.accepted_terms_version)
    await alert_admins(
        db, "conductor", "Conductor por verificar",
        f"{new_user.name} se registró como conductor ({data.moto_brand_model}).", user_id=new_user.id,
    )
    return registered


# -------------------------------------------------------------
# DIRECTO DE CONDUCTORES (LO QUE VE EL PASAJERO)
# -------------------------------------------------------------
@app.get("/api/drivers", response_model=List[DriverCardItem])
def list_drivers(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Retorna el listado de conductores con su estado, moto y nivel"""
    # Una sola consulta: el usuario de cada conductor llega con el mismo JOIN.
    drivers = (
        db.query(DriverProfile)
        .join(User)
        .options(contains_eager(DriverProfile.user))
        .filter(DriverProfile.verification_status == "aprobado")
        .all()
    )
    busy_driver_ids = {
        driver_id
        for (driver_id,) in db.query(Ride.driver_id).filter(Ride.status.in_(BUSY_RIDE_STATUSES)).distinct()
    }
    results = []
    for dp in drivers:
        results.append(DriverCardItem(
            user_id=dp.user.id,
            name=dp.user.name,
            avatar_url=dp.user.avatar_url,
            moto_brand_model=dp.moto_brand_model,
            moto_color=dp.moto_color,
            is_verified=dp.verification_status == "aprobado",
            helmet_provided=dp.helmet_provided,
            # Un conductor con un viaje aceptado nunca aparece disponible.
            is_available=is_reachable(dp) and dp.user_id not in busy_driver_ids,
            rating_avg=dp.rating_avg,
            trips_count=dp.trips_count,
            xp_level=dp.user.xp_level,
            zone=dp.current_location_tag,
        ))
    return results

@app.put("/api/drivers/{driver_id}/availability", dependencies=[Depends(legal.require_current_terms)])
async def toggle_driver_availability(
    driver_id: int, 
    req: ToggleAvailabilityRequest, 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """El conductor cambia entre Disponible y Fuera de Servicio"""
    if current_user.id != driver_id:
        raise HTTPException(status_code=403, detail="Solo puedes cambiar tu propia disponibilidad.")
    def _sync():
        profile = require_approved_driver(db, current_user)
        if req.is_available and driver_is_busy(db, driver_id):
            raise HTTPException(
                status_code=409,
                detail="Tienes un viaje en curso. Finalízalo antes de marcarte como disponible.",
            )
        zone = zones.resolve_zone(db, req.zone)
        profile.is_available = req.is_available
        if zone:
            profile.current_location_tag = zone
        if req.is_available:
            # Marcarse disponible es señal de que la app está abierta.
            profile.last_seen_at = utcnow()
        db.commit()
        return profile.is_available, profile.current_location_tag

    is_available, location_tag = await run_in_threadpool(_sync)

    # Avisar a todos los clientes que el listado de conductores cambió
    await manager.broadcast({
        "type": "DRIVER_AVAILABILITY_CHANGED",
        "driver_id": driver_id,
        "is_available": req.is_available,
        "zone": location_tag,
    })

    return {"message": "Estado actualizado", "is_available": is_available, "zone": location_tag}


@app.put("/api/users/me/favorite-driver")
def set_favorite_driver(
    req: FavoriteDriverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Marca (o quita, con driver_id null) al conductor favorito del pasajero."""
    if req.driver_id is not None:
        if req.driver_id == current_user.id:
            raise HTTPException(status_code=400, detail="No puedes ser tu propio conductor favorito.")
        profile = db.query(DriverProfile).filter(DriverProfile.user_id == req.driver_id).first()
        if not is_approved(profile):
            raise HTTPException(status_code=404, detail="Ese conductor no existe.")
    current_user.favorite_driver_id = req.driver_id
    db.commit()
    return {"favorite_driver_id": current_user.favorite_driver_id}


# -------------------------------------------------------------
# SOLICITUD Y GESTIÓN DE VIAJES
# -------------------------------------------------------------
def validate_ride_payment(
    db: Session, passenger: User, origin: str, destination: str, payment_method: str, coupon_id: int | None
) -> tuple[float, Coupon | None]:
    """Tarifa de la ruta (con cupón) y validación del método de pago. Lanza 400 si algo no sirve."""
    # La tarifa sale del catálogo de rutas, nunca de lo que envía el teléfono:
    # si no, cualquiera podría pedir un viaje a $0.01 o pagarlo casi sin iones.
    route = (
        db.query(Route)
        .filter(Route.origin == origin, Route.destination == destination)
        .first()
    )
    if not route:
        # El pasajero puede invertir la ruta (BIBLIOTECA → UNC): misma tarifa y alcance que la registrada.
        route = (
            db.query(Route)
            .filter(Route.origin == destination, Route.destination == origin)
            .first()
        )
    if not route:
        raise HTTPException(status_code=400, detail="Esa ruta no está disponible. Elige una de la lista.")
    fare = round(float(route.fare_usd), 2)
    coupon = None
    if coupon_id is not None:
        coupon = db.query(Coupon).filter(
            Coupon.id == coupon_id, Coupon.user_id == passenger.id, Coupon.status == "activo"
        ).first()
        if not coupon:
            raise HTTPException(status_code=400, detail="Ese cupón no está disponible.")
        fare = round(fare * (100 - coupon.percent) / 100, 2)
    if payment_method == "pase":
        # Los pases de combo solo valen en rutas internas y no se combinan con cupones.
        if (route.scope or "externa") != "interna":
            raise HTTPException(status_code=400, detail="Los pases de combo solo sirven en rutas internas (dentro del IVIC).")
        if coupon:
            raise HTTPException(status_code=400, detail="Un pase de combo no se combina con cupones.")
        if wallet_service.active_passes(db, passenger.id) < 1:
            raise HTTPException(status_code=400, detail="No tienes pases de viaje. Compra un combo en la Tienda Fe.")
    # round() y no to_cents(): con un cupón del 100 % la tarifa es 0 y to_cents la rechaza con otro mensaje.
    if payment_method == "diamantes" and round(fare * 100) < wallet_service.MIN_RIDE_PAYMENT_CENTS:
        raise HTTPException(
            status_code=400,
            detail="El mínimo para pagar con iones es Li⁺ 0.50. Elige efectivo o Pago Móvil para este viaje.",
        )
    if payment_method == "diamantes" and (passenger.diamonds_cents or 0) < wallet_service.to_cents(fare):
        raise HTTPException(status_code=400, detail="No tienes iones suficientes para este viaje. Recarga tu billetera.")
    return fare, coupon


async def announce_new_ride(db: Session, new_ride: Ride, driver: User, passenger: User) -> str:
    """Avisa al conductor de una solicitud nueva (WhatsApp, push y WebSocket)."""
    whatsapp_status = await notify_driver_whatsapp(driver, new_ride, passenger.name)

    when = f" · programado {new_ride.scheduled_time}" if new_ride.is_scheduled else ""
    push_service.notify(
        db, driver.id, "Nueva solicitud de viaje",
        f"{passenger.name}: {new_ride.origin} → {new_ride.destination}{when}",
        {"type": "NEW_RIDE_REQUEST", "ride_id": new_ride.id},
    )

    # Notificar al conductor por WebSocket
    await manager.send_personal_message(
        {
            "type": "NEW_RIDE_REQUEST",
            "ride_id": new_ride.id,
            "passenger_name": passenger.name,
            "origin": new_ride.origin,
            "destination": new_ride.destination,
            "is_scheduled": new_ride.is_scheduled,
            "scheduled_time": new_ride.scheduled_time,
            "fare_amount": new_ride.fare_amount,
            "payment_method": new_ride.payment_method,
            "ride": serialize_ride_for_socket(new_ride),
        },
        user_id=new_ride.driver_id
    )
    return whatsapp_status


@app.post("/api/rides", response_model=RideResponse, dependencies=[Depends(legal.require_current_terms), Depends(rate_limit("viajes", 10, 600))])
async def request_ride(
    ride_data: RideCreate, 
    passenger_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Un pasajero solicita un viaje eligiendo directamente a su conductor.
    Envía una alerta en tiempo real a la app del conductor seleccionado.
    """
    if passenger_id is not None and passenger_id != current_user.id:
        raise HTTPException(status_code=403, detail="No puedes solicitar un viaje como otro usuario.")
    passenger = current_user

    def _sync():
        driver = db.query(User).filter(User.id == ride_data.driver_id).first()

        if not driver or not driver.driver_profile:
            raise HTTPException(status_code=404, detail="Pasajero o conductor no válido")
        if driver.id == passenger.id:
            raise HTTPException(status_code=400, detail="No puedes solicitar un viaje a tu propia cuenta.")
        if ride_data.payment_method not in {"diamantes", "efectivo", "pago_movil", "pase"}:
            raise HTTPException(
                status_code=400,
                detail="Método de pago no válido. Usa iones, efectivo, Pago Móvil o un pase de combo.",
            )
        if not is_approved(driver.driver_profile):
            raise HTTPException(status_code=404, detail="Pasajero o conductor no válido")
        fare, coupon = validate_ride_payment(
            db, passenger, ride_data.origin, ride_data.destination, ride_data.payment_method, ride_data.coupon_id
        )
        if ride_data.is_scheduled:
            try:
                scheduled_at = datetime.strptime(ride_data.scheduled_time or "", "%Y-%m-%d %H:%M")
            except ValueError:
                raise HTTPException(status_code=400, detail="La hora programada debe tener el formato AAAA-MM-DD HH:MM.") from None
            now_in_venezuela = datetime.now(VENEZUELA_TZ).replace(tzinfo=None)
            if scheduled_at <= now_in_venezuela:
                raise HTTPException(status_code=400, detail="La hora programada ya pasó. Elige una fecha y hora futuras.")
        if get_active_ride(db, passenger.id):
            raise HTTPException(status_code=409, detail="Ya tienes un viaje activo. Finalízalo o cancélalo primero.")
        if not is_reachable(driver.driver_profile) or driver_is_busy(db, driver.id):
            raise HTTPException(status_code=409, detail="Este conductor no está disponible en este momento.")

        new_ride = Ride(
            passenger_id=passenger.id,
            driver_id=ride_data.driver_id,
            origin=ride_data.origin,
            destination=ride_data.destination,
            is_scheduled=ride_data.is_scheduled,
            scheduled_time=ride_data.scheduled_time,
            status="solicitado",
            payment_method=ride_data.payment_method,
            payment_reference=ride_data.payment_reference,
            fare_amount=fare,
            points_rewarded=RIDE_FE
        )
        log_status(new_ride, "solicitado")
        db.add(new_ride)
        db.flush()
        if coupon:
            claimed_coupon = (
                db.query(Coupon)
                .filter(Coupon.id == coupon.id, Coupon.user_id == passenger.id, Coupon.status == "activo")
                .update({"status": "usado", "ride_id": new_ride.id}, synchronize_session=False)
            )
            if not claimed_coupon:
                raise HTTPException(status_code=400, detail="Ese cupón no está disponible.")
        if new_ride.payment_method == "diamantes":
            # La tarifa queda retenida y se cobra al completar el viaje.
            wallet_service.hold_ride_payment(db, wallet_service.lock_user(db, passenger.id), new_ride)
        elif new_ride.payment_method == "pase":
            wallet_service.hold_ride_pass(db, wallet_service.lock_user(db, passenger.id), new_ride)
        db.commit()
        db.refresh(new_ride)
        resp = _populate_ride_driver_meta(RideResponse.model_validate(new_ride), new_ride)
        resp.passenger_name = passenger.name
        resp.driver_name = driver.name
        # El pasajero puede llamar a su conductor desde que pide el viaje.
        resp.counterpart_phone = driver.phone
        if ride_data.payment_method == "pago_movil":
            _populate_ride_driver_payment(resp, driver.driver_profile)
        return new_ride, driver, resp

    new_ride, driver, resp = await run_in_threadpool(_sync)
    resp.whatsapp_status = await announce_new_ride(db, new_ride, driver, passenger)
    return resp

# -------------------------------------------------------------
# PEDIDO URGENTE: el servidor elige la moto (favorito → misma zona → cualquiera)
# -------------------------------------------------------------
# Si el conductor no acepta en este tiempo, el pedido pasa al siguiente.
URGENT_OFFER_TIMEOUT = timedelta(seconds=60)
URGENT_PAYMENT_METHODS = {"diamantes", "efectivo", "pase"}


def pick_urgent_driver(
    db: Session, passenger_id: int, zone: str | None, favorite_id: int | None, exclude: set[int]
) -> DriverProfile | None:
    """Conductor libre para un pedido urgente.

    Orden: el favorito, luego uno de la misma zona, luego cualquiera. Dentro de cada
    grupo gana el que lleva más tiempo sin viaje. Solo cuentan los conectados
    (is_reachable) y sin otra solicitud o viaje abierto."""
    profiles = (
        db.query(DriverProfile)
        .join(User)
        .options(contains_eager(DriverProfile.user))
        .filter(
            DriverProfile.verification_status == "aprobado",
            DriverProfile.is_available.is_(True),
            DriverProfile.user_id != passenger_id,
        )
        .all()
    )
    occupied = {
        driver_id
        for (driver_id,) in db.query(Ride.driver_id).filter(Ride.status.in_(OPEN_RIDE_STATUSES)).distinct()
    }
    candidates = [
        profile for profile in profiles
        if profile.user_id not in exclude and profile.user_id not in occupied and is_reachable(profile)
    ]
    if not candidates:
        return None
    last_trip = dict(
        db.query(Ride.driver_id, func.max(Ride.created_at))
        .filter(Ride.driver_id.in_([p.user_id for p in candidates]), Ride.status == "completado")
        .group_by(Ride.driver_id)
        .all()
    )

    def rank(profile: DriverProfile):
        if favorite_id and profile.user_id == favorite_id:
            group = 0
        elif zone and profile.current_location_tag == zone:
            group = 1
        else:
            group = 2
        return (group, last_trip.get(profile.user_id) or datetime.min, profile.user_id)

    return min(candidates, key=rank)


def _known_zone(db: Session, name: str | None) -> str | None:
    """La zona que recuerda el teléfono puede haberse desactivado: entonces se ignora."""
    try:
        return zones.resolve_zone(db, name)
    except HTTPException:
        return None


@app.post(
    "/api/rides/urgent",
    response_model=RideResponse,
    dependencies=[Depends(legal.require_current_terms), Depends(rate_limit("viajes", 10, 600))],
)
async def request_urgent_ride(
    data: UrgentRideCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Pedido en 2 toques: el pasajero elige ruta y pago; el servidor elige la moto."""
    passenger = current_user
    if data.payment_method not in URGENT_PAYMENT_METHODS:
        raise HTTPException(status_code=400, detail="El pedido urgente se paga con iones, efectivo o un pase de combo.")

    def _sync():
        zone = _known_zone(db, data.zone)
        fare, _ = validate_ride_payment(db, passenger, data.origin, data.destination, data.payment_method, None)
        if get_active_ride(db, passenger.id):
            raise HTTPException(status_code=409, detail="Ya tienes un viaje activo. Finalízalo o cancélalo primero.")
        favorite_id = data.preferred_driver_id or passenger.favorite_driver_id
        profile = pick_urgent_driver(db, passenger.id, zone, favorite_id, set())
        if not profile:
            raise HTTPException(
                status_code=409,
                detail="Ahora no hay conductores disponibles. Programa tu viaje y te avisamos cuando se conecte uno.",
            )
        driver = profile.user
        new_ride = Ride(
            passenger_id=passenger.id,
            driver_id=driver.id,
            origin=data.origin,
            destination=data.destination,
            is_scheduled=False,
            status="solicitado",
            payment_method=data.payment_method,
            fare_amount=fare,
            points_rewarded=RIDE_FE,
            is_urgent=True,
            offered_at=utcnow(),
            pickup_zone=zone,
            tried_driver_ids=json.dumps([driver.id]),
        )
        log_status(new_ride, "solicitado")
        db.add(new_ride)
        db.flush()
        if new_ride.payment_method == "diamantes":
            wallet_service.hold_ride_payment(db, wallet_service.lock_user(db, passenger.id), new_ride)
        elif new_ride.payment_method == "pase":
            wallet_service.hold_ride_pass(db, wallet_service.lock_user(db, passenger.id), new_ride)
        db.commit()
        db.refresh(new_ride)
        resp = _populate_ride_driver_meta(RideResponse.model_validate(new_ride), new_ride)
        resp.passenger_name = passenger.name
        resp.driver_name = driver.name
        resp.counterpart_phone = driver.phone
        return new_ride, driver, resp

    new_ride, driver, resp = await run_in_threadpool(_sync)
    resp.whatsapp_status = await announce_new_ride(db, new_ride, driver, passenger)
    return resp


def pass_urgent_ride(db: Session, ride_id: int, reason: str) -> list[tuple[int, dict]]:
    """Ofrece el pedido urgente al siguiente conductor; si no queda nadie, lo cancela
    y devuelve lo retenido. Bloquea la fila: una aceptación simultánea espera a que
    termine y, como el conductor ya cambió, el anterior no puede aceptarlo.
    Hace commit. Devuelve los avisos de WebSocket por enviar."""
    ride = db.query(Ride).filter(Ride.id == ride_id).with_for_update().first()
    if not ride or ride.status != "solicitado" or not ride.is_urgent:
        db.rollback()
        return []
    old_driver_id = ride.driver_id
    tried = set(json.loads(ride.tried_driver_ids or "[]")) | {old_driver_id}
    passenger = ride.passenger
    favorite_id = passenger.favorite_driver_id if passenger else None
    nxt = pick_urgent_driver(db, ride.passenger_id, ride.pickup_zone, favorite_id, tried)
    withdrawn_snapshot = {**serialize_ride_for_socket(ride), "status": "cancelado"}

    if nxt is None:
        claimed = (
            db.query(Ride)
            .filter(Ride.id == ride.id, Ride.status == "solicitado", Ride.driver_id == old_driver_id)
            .update({Ride.status: "cancelado"}, synchronize_session=False)
        )
        if not claimed:
            db.rollback()
            return []
        ride.status = "cancelado"
        log_status(ride, "cancelado")
        wallet_service.refund_ride_payment(db, ride)
        db.commit()
        db.refresh(ride)
        push_service.notify(
            db, ride.passenger_id, "No encontramos moto",
            "Ningún conductor pudo tomar tu pedido urgente. No se te cobró nada: inténtalo en un momento.",
            {"type": "RIDE_STATUS_UPDATED", "ride_id": ride.id},
        )
        message = {
            "type": "RIDE_STATUS_UPDATED",
            "ride_id": ride.id,
            "new_status": "cancelado",
            "previous_status": "solicitado",
            "reason": "sin_conductores",
            "fe_awarded": 0,
            "ride": serialize_ride_for_socket(ride),
        }
        return [(user_id, message) for user_id in {ride.passenger_id, old_driver_id}]

    claimed = (
        db.query(Ride)
        .filter(Ride.id == ride.id, Ride.status == "solicitado", Ride.driver_id == old_driver_id)
        .update(
            {
                Ride.driver_id: nxt.user_id,
                Ride.offered_at: utcnow(),
                Ride.tried_driver_ids: json.dumps(sorted(tried | {nxt.user_id})),
            },
            synchronize_session=False,
        )
    )
    if not claimed:
        db.rollback()
        return []
    entries = json.loads(ride.status_log) if ride.status_log else []
    entries.append({"status": "reasignado", "at": utcnow().isoformat(), "motivo": reason})
    db.query(Ride).filter(Ride.id == ride.id).update({Ride.status_log: json.dumps(entries)}, synchronize_session=False)
    db.commit()
    db.expire_all()
    ride = db.get(Ride, ride_id)
    passenger_name = ride.passenger.name if ride.passenger else "Un pasajero"
    push_service.notify(
        db, nxt.user_id, "Pedido urgente",
        f"{passenger_name}: {ride.origin} → {ride.destination}. Tienes 60 s para aceptarlo.",
        {"type": "NEW_RIDE_REQUEST", "ride_id": ride.id},
    )
    snapshot = serialize_ride_for_socket(ride)
    return [
        (old_driver_id, {
            "type": "RIDE_STATUS_UPDATED",
            "ride_id": ride.id,
            "new_status": "cancelado",
            "previous_status": "solicitado",
            "reason": "reasignado",
            "fe_awarded": 0,
            "ride": withdrawn_snapshot,
        }),
        (nxt.user_id, {
            "type": "NEW_RIDE_REQUEST",
            "ride_id": ride.id,
            "passenger_name": passenger_name,
            "origin": ride.origin,
            "destination": ride.destination,
            "is_scheduled": False,
            "scheduled_time": None,
            "fare_amount": ride.fare_amount,
            "payment_method": ride.payment_method,
            "ride": snapshot,
        }),
        (ride.passenger_id, {
            "type": "RIDE_STATUS_UPDATED",
            "ride_id": ride.id,
            "new_status": "solicitado",
            "previous_status": "solicitado",
            "reason": "reasignado",
            "fe_awarded": 0,
            "ride": snapshot,
        }),
    ]


@app.get("/api/rides/driver/{driver_id}/pending", response_model=List[RideResponse])
def get_pending_rides_for_driver(
    driver_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Viajes pendientes por aceptar para este conductor"""
    if current_user.id != driver_id:
        raise HTTPException(status_code=403, detail="Solo el conductor asignado puede ver estas solicitudes.")
    rides = (
        db.query(Ride)
        .options(joinedload(Ride.passenger), joinedload(Ride.driver))
        .filter(Ride.driver_id == driver_id, Ride.status == "solicitado")
        .order_by(Ride.id)
        .all()
    )
    # Beneficio del Argón (Z=18): sus solicitudes aparecen primero.
    rides.sort(key=lambda r: user_z(r.passenger) < PRIORITY_LEVEL)
    results = []
    for r in rides:
        res = _populate_ride_driver_meta(RideResponse.model_validate(r), r)
        res.passenger_name = r.passenger.name
        res.driver_name = r.driver.name
        results.append(res)
    return results

@app.get("/api/rides/active/{user_id}", response_model=RideResponse)
def get_active_ride_for_user(
    user_id: int,
    role: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Obtiene el viaje activo de un usuario (como pasajero, conductor o ambos)."""
    if current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Solo puedes consultar tus propios viajes.")
    ride = db.query(Ride).filter(
        participant_filter(user_id, role),
        Ride.status.in_(BUSY_RIDE_STATUSES if role == "conductor" else ACTIVE_RIDE_STATUSES)
    ).order_by(Ride.id.desc()).first()

    if not ride:
        raise HTTPException(status_code=404, detail="No hay viaje activo")

    res = _populate_ride_driver_meta(RideResponse.model_validate(ride), ride)
    res.passenger_name = ride.passenger.name
    res.driver_name = ride.driver.name
    # Con el viaje aceptado, cada uno ve el teléfono del otro para poder llamarlo. El pasajero
    # ve el del conductor desde que pide el viaje; el conductor, el del pasajero solo al aceptar.
    is_passenger = current_user.id == ride.passenger_id
    if ride.status in CONTACT_RIDE_STATUSES or (ride.status == "solicitado" and is_passenger):
        counterpart = ride.driver if current_user.id == ride.passenger_id else ride.passenger
        res.counterpart_phone = counterpart.phone if counterpart else None
    if current_user.id == ride.passenger_id and ride.status in BUSY_RIDE_STATUSES:
        _populate_ride_driver_payment(res, ride.driver.driver_profile if ride.driver else None)
    return res

def participant_filter(user_id: int, role: str | None):
    if role == "pasajero":
        return Ride.passenger_id == user_id
    if role == "conductor":
        return Ride.driver_id == user_id
    if role is None:
        return (Ride.passenger_id == user_id) | (Ride.driver_id == user_id)
    raise HTTPException(status_code=400, detail="role debe ser 'pasajero' o 'conductor'.")


@app.get("/api/rides/mine", response_model=List[RideResponse])
def list_my_rides(
    scope: str = "history",
    role: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Viajes del usuario autenticado, como pasajero o conductor.
    scope=history: completados, cancelados y rechazados (más recientes primero).
    scope=scheduled: programados que siguen pendientes.
    role=pasajero|conductor limita a los viajes de la sesión actual.
    """
    query = (
        db.query(Ride)
        .options(joinedload(Ride.passenger), joinedload(Ride.driver))
        .filter(participant_filter(current_user.id, role))
    )
    if scope == "history":
        query = query.filter(Ride.status.in_(["completado", "cancelado", "rechazado"]))
    elif scope == "scheduled":
        query = query.filter(Ride.is_scheduled.is_(True), Ride.status.in_(ACTIVE_RIDE_STATUSES))
    else:
        raise HTTPException(status_code=400, detail="scope debe ser 'history' o 'scheduled'.")

    results = []
    for ride in query.order_by(Ride.id.desc()).limit(50).all():
        item = _populate_ride_driver_meta(RideResponse.model_validate(ride), ride)
        item.passenger_name = ride.passenger.name
        item.driver_name = ride.driver.name
        # La referencia y el comprobante se consultan en el detalle del viaje.
        item.payment_reference = None
        item.has_receipt = bool(ride.receipt_file)
        results.append(item)
    return results


@app.get("/api/users/me/summary")
def get_my_summary(
    role: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Números de la pantalla de cuenta: viajes completados, calificación y agendados."""
    completed = db.query(Ride.id).filter(
        participant_filter(current_user.id, role),
        Ride.status == "completado",
    ).count()
    scheduled = db.query(Ride.id).filter(
        participant_filter(current_user.id, role),
        Ride.is_scheduled.is_(True),
        Ride.status.in_(ACTIVE_RIDE_STATUSES),
    ).count()
    profile = current_user.driver_profile
    completed_at = [
        created_at
        for (created_at,) in db.query(Ride.created_at).filter(
            participant_filter(current_user.id, role),
            Ride.status == "completado",
        )
    ]
    return {
        "streak": retention.streak_payload(db, current_user, completed_at),
        "retention_push_enabled": current_user.retention_push_enabled,
        "trips_completed": completed,
        "scheduled_count": scheduled,
        "points": current_user.points,
        "diamonds": wallet_service.as_diamonds(current_user.diamonds_cents or 0),
        "friend_code": current_user.friend_code,
        "level": level_for(current_user.fe_lifetime or 0),
        "rating_avg": profile.rating_avg if profile else None,
        "is_available": profile.is_available if profile else None,
        "has_driver_profile": profile is not None,
        "verification_status": profile.verification_status if profile else None,
        "is_admin": is_admin(current_user),
    }



def push_ride_status(db: Session, ride: Ride, status: str, actor: User, fe_awarded: int) -> None:
    """Notificación push a la otra persona del viaje cuando cambia su estado."""
    driver, passenger = ride.driver.name, ride.passenger.name
    data = {"type": "RIDE_STATUS_UPDATED", "ride_id": ride.id, "status": status}
    to_passenger = {
        "aceptado": ("Tu viaje fue aceptado", f"{driver} va por ti. Prepárate en {ride.origin}."),
        "rechazado": ("Tu solicitud no fue aceptada", f"{driver} no puede tomarla. Elige otro conductor."),
        "en_camino": ("Tu conductor va en camino", f"{driver} se dirige a {ride.origin}."),
        "en_curso": ("Viaje iniciado", f"Rumbo a {ride.destination}. ¡Buen viaje!"),
        "completado": (
            "Llegaste a tu destino",
            f"Ganaste +{fe_awarded} Fe. Califica a {driver}." if fe_awarded else f"Califica a {driver}.",
        ),
    }
    if status == "cancelado":
        other_id = ride.driver_id if actor.id == ride.passenger_id else ride.passenger_id
        who = passenger if actor.id == ride.passenger_id else driver
        push_service.notify(db, other_id, "Viaje cancelado", f"{who} canceló el viaje a {ride.destination}.", data)
    elif status in to_passenger:
        title, body = to_passenger[status]
        push_service.notify(db, ride.passenger_id, title, body, data)


def log_status(ride: Ride, status: str) -> None:
    """Agrega el cambio de estado a la línea de tiempo del viaje."""
    entries = json.loads(ride.status_log) if ride.status_log else []
    entries.append({"status": status, "at": utcnow().isoformat()})
    ride.status_log = json.dumps(entries)

# Una solicitud que el conductor no responde vence sola: se devuelven los iones,
# el pase o el cupón retenidos y el pasajero puede pedir otra moto.
REQUEST_TIMEOUT = timedelta(minutes=3)
# Los programados vencen si pasa la hora pedida (más este margen) sin respuesta.
SCHEDULED_GRACE = timedelta(minutes=10)
EXPIRY_CHECK_SECONDS = 15


def _request_is_stale(ride: Ride, now_utc: datetime, now_venezuela: datetime) -> bool:
    if ride.is_scheduled:
        try:
            scheduled_at = datetime.strptime(ride.scheduled_time or "", "%Y-%m-%d %H:%M")
        except ValueError:
            return False
        return scheduled_at + SCHEDULED_GRACE < now_venezuela
    return ride.created_at is not None and now_utc - ride.created_at > REQUEST_TIMEOUT


def expire_stale_requests() -> list[tuple[int, dict]]:
    """Cancela las solicitudes vencidas. Devuelve los avisos de WebSocket por enviar."""
    db = SessionLocal()
    notices: list[tuple[int, dict]] = []
    try:
        now_utc = utcnow()
        now_venezuela = datetime.now(VENEZUELA_TZ).replace(tzinfo=None)
        candidates = db.query(Ride).filter(Ride.status == "solicitado").all()
        for candidate in candidates:
            if candidate.is_urgent:
                # Urgente: a los 60 s sin respuesta pasa al siguiente conductor.
                offered = candidate.offered_at or candidate.created_at
                if offered is not None and now_utc - offered > URGENT_OFFER_TIMEOUT:
                    notices.extend(pass_urgent_ride(db, candidate.id, "sin_respuesta"))
                continue
            if not _request_is_stale(candidate, now_utc, now_venezuela):
                continue
            ride = db.query(Ride).filter(Ride.id == candidate.id).with_for_update().first()
            claimed = (
                db.query(Ride)
                .filter(Ride.id == candidate.id, Ride.status == "solicitado")
                .update({Ride.status: "cancelado"}, synchronize_session=False)
            )
            if not ride or not claimed:
                db.rollback()
                continue
            ride.status = "cancelado"
            log_status(ride, "cancelado")
            wallet_service.refund_ride_payment(db, ride)
            db.query(Coupon).filter(Coupon.ride_id == ride.id).update({"status": "activo", "ride_id": None})
            db.commit()
            db.refresh(ride)
            driver_name = ride.driver.name if ride.driver else "El conductor"
            push_service.notify(
                db, ride.passenger_id, "Tu solicitud venció",
                f"{driver_name} no respondió a tiempo. Pide otra moto; no se te cobró nada.",
                {"type": "RIDE_STATUS_UPDATED", "ride_id": ride.id},
            )
            message = {
                "type": "RIDE_STATUS_UPDATED",
                "ride_id": ride.id,
                "new_status": "cancelado",
                "previous_status": "solicitado",
                "reason": "vencido",
                "fe_awarded": 0,
                "ride": serialize_ride_for_socket(ride),
            }
            notices.extend((user_id, message) for user_id in {ride.passenger_id, ride.driver_id})
    finally:
        db.close()
    return notices


async def ride_expiry_loop() -> None:
    while True:
        await asyncio.sleep(EXPIRY_CHECK_SECONDS)
        try:
            notices = await asyncio.to_thread(expire_stale_requests)
            for user_id, message in notices:
                await manager.send_personal_message(message, user_id=user_id)
        except Exception:
            logger.exception("Falló la revisión de solicitudes vencidas")


@app.put("/api/rides/{ride_id}/status")
async def update_ride_status(
    ride_id: int, 
    update: RideStatusUpdate, 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Actualiza el estado del viaje:
    'aceptado' -> 'en_camino' -> 'en_curso' -> 'completado' o 'cancelado'
    """
    def _sync():
        # Bloquea la fila (PostgreSQL): dos peticiones simultáneas no pueden completar
        # el mismo viaje y pagar el Fe o los iones dos veces.
        ride = db.query(Ride).filter(Ride.id == ride_id).with_for_update().first()
        if not ride:
            raise HTTPException(status_code=404, detail="Viaje no encontrado")

        driver_actions = {"aceptado", "rechazado", "en_camino", "en_curso", "completado"}
        if update.status not in driver_actions | {"cancelado"}:
            raise HTTPException(status_code=400, detail="El estado solicitado no es válido.")
        if update.status in driver_actions and current_user.id != ride.driver_id:
            raise HTTPException(status_code=403, detail="Solo el conductor asignado puede actualizar este estado.")
        if update.status == "cancelado" and current_user.id not in {ride.passenger_id, ride.driver_id}:
            raise HTTPException(status_code=403, detail="Solo los participantes pueden cancelar este viaje.")
        # Con el pasajero a bordo, solo el conductor puede cancelar: así nadie viaja y
        # luego cancela para recuperar los iones retenidos.
        if update.status == "cancelado" and ride.status == "en_curso" and current_user.id != ride.driver_id:
            raise HTTPException(
                status_code=400,
                detail="El viaje ya empezó. Si hay un problema, pídele al conductor que lo cancele.",
            )

        transitions = {
            "solicitado": {"aceptado", "rechazado", "cancelado"},
            "aceptado": {"en_camino", "en_curso", "cancelado"},
            "en_camino": {"en_curso", "cancelado"},
            "en_curso": {"completado", "cancelado"},
        }
        if update.status not in transitions.get(ride.status, set()):
            raise HTTPException(status_code=400, detail="La transición de estado no está permitida.")

        driver_profile = db.query(DriverProfile).filter(DriverProfile.user_id == ride.driver_id).first()
        if update.status == "aceptado" and not is_approved(driver_profile):
            raise HTTPException(status_code=403, detail="Tu postulación de conductor debe estar aprobada.")
        if update.status == "aceptado" and driver_is_busy(db, ride.driver_id, exclude_ride_id=ride.id):
            raise HTTPException(status_code=409, detail="Ya tienes un viaje aceptado. Finalízalo antes de aceptar otro.")

        if update.status == "rechazado" and ride.is_urgent:
            # Un pedido urgente rechazado no muere: pasa de inmediato al siguiente conductor.
            return {"urgent_notices": pass_urgent_ride(db, ride.id, "rechazado")}

        old_status = ride.status
        claimed = (
            db.query(Ride)
            .filter(Ride.id == ride.id, Ride.status == old_status)
            .update({Ride.status: update.status}, synchronize_session=False)
        )
        if not claimed:
            raise HTTPException(status_code=400, detail="La transición de estado no está permitida.")
        ride.status = update.status
        log_status(ride, update.status)
        fe_awarded = 0
        availability_changed = False

        # Mientras atiende un viaje, el conductor sale del directorio de disponibles.
        if update.status == "aceptado" and driver_profile and driver_profile.is_available:
            driver_profile.is_available = False
            availability_changed = True
        if update.status == "cancelado" and old_status in BUSY_RIDE_STATUSES and driver_profile:
            driver_profile.is_available = True
            availability_changed = True
        if update.status in {"cancelado", "rechazado"}:
            wallet_service.refund_ride_payment(db, ride)
            # El cupón vuelve a estar disponible si el viaje no se hizo.
            db.query(Coupon).filter(Coupon.ride_id == ride.id).update({"status": "activo", "ride_id": None})

        # Si se completa el viaje, pasajero y conductor ganan el Fe del viaje
        if update.status == "completado" and old_status != "completado":
            # El día cuenta desde la medianoche de Venezuela (UTC-4); la base guarda UTC sin zona.
            local_midnight = datetime.now(VENEZUELA_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
            start_of_day = local_midnight.astimezone(timezone.utc).replace(tzinfo=None)
            rewarded_today = db.query(Ride.id).filter(
                Ride.id != ride.id,
                Ride.passenger_id == ride.passenger_id,
                Ride.driver_id == ride.driver_id,
                Ride.status == "completado",
                Ride.points_rewarded > 0,
                Ride.created_at >= start_of_day,
            ).count()
            if rewarded_today >= MAX_REWARDED_RIDES_PER_PAIR_PER_DAY:
                ride.points_rewarded = 0
            passenger = db.query(User).filter(User.id == ride.passenger_id).first()
            if passenger:
                award_fe(passenger, ride.points_rewarded)
                fe_awarded = ride.points_rewarded
            driver = db.query(User).filter(User.id == ride.driver_id).first()
            if driver and not ride.driver_fe_awarded:
                award_fe(driver, ride.points_rewarded)
                ride.driver_fe_awarded = True
            wallet_service.settle_ride_payment(db, ride)

            if driver_profile:
                driver_profile.trips_count += 1
                driver_profile.is_available = True  # Vuelve a quedar disponible
                availability_changed = True

        db.commit()
        db.refresh(ride)
        push_ride_status(db, ride, update.status, current_user, fe_awarded)
        return {
            "urgent_notices": None,
            "ride": ride,
            "old_status": old_status,
            "fe_awarded": fe_awarded,
            "availability_changed": availability_changed,
            "driver_is_available": driver_profile.is_available if driver_profile else None,
            "snapshot": serialize_ride_for_socket(ride),
        }

    result = await run_in_threadpool(_sync)
    if result["urgent_notices"] is not None:
        for user_id, message in result["urgent_notices"]:
            await manager.send_personal_message(message, user_id=user_id)
        return {"message": "Pedido pasado a otro conductor", "status": "rechazado", "fe_awarded": 0}

    ride = result["ride"]
    fe_awarded = result["fe_awarded"]
    # Avisar a ambos participantes (el conductor puede tener varios dispositivos)
    status_message = {
        "type": "RIDE_STATUS_UPDATED",
        "ride_id": ride.id,
        "new_status": update.status,
        "previous_status": result["old_status"],
        "fe_awarded": fe_awarded,
        "ride": result["snapshot"],
    }
    for participant_id in {ride.passenger_id, ride.driver_id}:
        await manager.send_personal_message(status_message, user_id=participant_id)

    if result["availability_changed"] and result["driver_is_available"] is not None:
        await manager.broadcast({
            "type": "DRIVER_AVAILABILITY_CHANGED",
            "driver_id": ride.driver_id,
            "is_available": result["driver_is_available"],
        })

    return {"message": "Estado del viaje actualizado", "status": ride.status, "fe_awarded": fe_awarded}


# -------------------------------------------------------------
# CALIFICACIÓN Y GAMIFICACIÓN (RESEÑAS & FE)
# -------------------------------------------------------------
@app.post("/api/reviews", response_model=ReviewResponse)
async def create_review(
    rev_data: ReviewCreate,
    passenger_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """El pasajero califica al conductor con estrellas y, si quiere, un comentario libre.

    El comentario puede tratar de cualquier cosa y tener el largo que quiera; el
    conductor lo ve en "Mis reseñas" y el administrador en el panel.
    """
    def _sync():
        ride = db.query(Ride).filter(Ride.id == rev_data.ride_id).first()
        if not ride:
            raise HTTPException(status_code=404, detail="Viaje no encontrado")

        if passenger_id != current_user.id or ride.passenger_id != current_user.id:
            raise HTTPException(status_code=403, detail="Este viaje no pertenece a este pasajero")
        if ride.status != "completado":
            raise HTTPException(status_code=400, detail="Solo puedes calificar un viaje completado")

        existing = db.query(Review).filter(Review.ride_id == rev_data.ride_id).first()
        if existing:
            raise HTTPException(status_code=400, detail="Este viaje ya fue calificado")

        comment = (rev_data.comment or "").strip() or None
        # El Fe de la reseña sigue al del viaje: si el viaje no sumó (tope diario de
        # viajes premiados entre las mismas dos personas), la reseña tampoco.
        fe = REVIEW_FE if (ride.points_rewarded or 0) > 0 else 0
        new_review = Review(
            ride_id=rev_data.ride_id,
            passenger_id=passenger_id,
            driver_id=ride.driver_id,
            rating=rev_data.rating,
            badges=(rev_data.badges or "").strip(),
            comment=comment,
            points_earned=fe,
        )
        db.add(new_review)
        if fe:
            award_fe(current_user, fe)

        driver_profile = db.query(DriverProfile).filter(DriverProfile.user_id == ride.driver_id).first()
        try:
            if driver_profile:
                db.flush()  # La sesión no hace autoflush: así el promedio incluye esta reseña.
                average = db.query(func.avg(Review.rating)).filter(Review.driver_id == ride.driver_id).scalar()
                driver_profile.rating_avg = round(float(average), 2)
            db.commit()
        except IntegrityError:
            # Dos calificaciones simultáneas del mismo viaje (ride_id es único).
            db.rollback()
            raise HTTPException(status_code=400, detail="Este viaje ya fue calificado") from None
        db.refresh(new_review)

        stars = "★" * new_review.rating
        preview = f": «{comment[:80]}{'…' if len(comment) > 80 else ''}»" if comment else ""
        push_service.notify(
            db, ride.driver_id, f"Nueva reseña {stars}",
            f"{current_user.name} calificó tu viaje {ride.origin} → {ride.destination}{preview}",
            {"type": "REVIEW_RECEIVED", "ride_id": ride.id},
        )
        return ride, new_review, comment

    ride, new_review, comment = await run_in_threadpool(_sync)
    await manager.send_personal_message(
        {"type": "REVIEW_RECEIVED", "ride_id": ride.id, "rating": new_review.rating, "comment": comment},
        user_id=ride.driver_id,
    )
    return new_review


def serialize_review(review: Review, viewer_is_admin: bool = False) -> dict:
    ride = review.ride
    passenger = db_user_name(ride.passenger) if ride else None
    data = {
        "id": review.id,
        "ride_id": review.ride_id,
        "rating": review.rating,
        "comment": review.comment,
        "badges": [b.strip() for b in (review.badges or "").split(",") if b.strip()],
        "created_at": review.created_at.isoformat() if review.created_at else None,
        "origin": ride.origin if ride else None,
        "destination": ride.destination if ride else None,
        "passenger_name": passenger,
    }
    if viewer_is_admin:
        data["driver_id"] = review.driver_id
        data["driver_name"] = db_user_name(ride.driver) if ride else None
    return data


def db_user_name(user: User | None) -> str | None:
    if not user:
        return None
    return " ".join(part for part in (user.name, user.last_name) if part) or user.name


@app.get("/api/drivers/me/reviews")
def my_driver_reviews(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reseñas que recibió el conductor, de la más reciente a la más antigua."""
    reviews = (
        db.query(Review)
        .filter(Review.driver_id == current_user.id)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(200)
        .all()
    )
    ratings = [r.rating for r in reviews]
    return {
        "average": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "count": len(reviews),
        "reviews": [serialize_review(r) for r in reviews],
    }


@app.get("/api/admin/reviews", dependencies=[Depends(require_admin)])
def admin_reviews(driver_id: int | None = None, limit: int = 100, db: Session = Depends(get_db)):
    """Historial de reseñas para el panel; se puede filtrar por conductor."""
    query = db.query(Review)
    if driver_id is not None:
        query = query.filter(Review.driver_id == driver_id)
    reviews = query.order_by(Review.created_at.desc(), Review.id.desc()).limit(min(max(limit, 1), 500)).all()
    return [serialize_review(r, viewer_is_admin=True) for r in reviews]


@app.get("/api/gamification/rewards")
def legacy_rewards():
    """El catálogo viejo se reemplazó por la tienda de Fe; las apps sin actualizar
    todavía lo piden al abrir. Borrar cuando todas tengan la versión de oct. 2026."""
    return []
