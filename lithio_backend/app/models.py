import re

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, CheckConstraint, Date, UniqueConstraint, event
from sqlalchemy.orm import relationship
from .crypto import EncryptedString, blind_index
from .validation import normalize_phone
from .database import Base
from .timeutil import utcnow

# Las columnas EncryptedString se guardan cifradas en la base de datos (ver crypto.py).

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    last_name = Column(String, nullable=True)
    age = Column(Integer, nullable=True)
    email = Column(String, unique=True, index=True, nullable=False)
    phone = Column(EncryptedString, nullable=False)
    cedula = Column(EncryptedString, nullable=True)
    cedula_hash = Column(String(64), nullable=True, unique=True, index=True)  # Índice ciego para evitar duplicados
    phone_hash = Column(String(64), nullable=True, index=True)  # Índice ciego: recuperar la cuenta con el teléfono
    career = Column(String, nullable=True)  # Carrera universitaria
    semester = Column(String, nullable=True)
    occupation = Column(String, nullable=True)  # 'estudiante' o 'trabajador' (cuentas viejas: vacío)
    institution = Column(String, nullable=True)  # UNC, IVIC...
    work_area = Column(String, nullable=True)  # Área del trabajador
    role = Column(String, default="pasajero")  # 'pasajero', 'conductor', 'ambos'
    avatar_url = Column(String, nullable=True)
    points = Column(Integer, default=100)  # Bono de bienvenida de 100 puntos
    # Sesión única: solo el dispositivo con este identificador puede usar la cuenta.
    active_session_id = Column(String(64), nullable=True)
    # La versión web (/app) tiene su propia ranura: abrirla no cierra el teléfono.
    active_web_session_id = Column(String(64), nullable=True)
    # Última edición de datos personales (límite de una cada 7 días; la foto no cuenta).
    profile_updated_at = Column(DateTime, nullable=True)
    # Token de notificaciones push del dispositivo con la sesión activa.
    push_token = Column(String, nullable=True)
    # Recordatorios para volver a viajar: se apagan desde el perfil. Los avisos de viajes y billetera no dependen de esto.
    retention_push_enabled = Column(Boolean, default=True, nullable=False)
    last_retention_push_at = Column(DateTime, nullable=True)
    # Última versión de los Términos y la Política de privacidad que aceptó, y cuándo.
    terms_version = Column(String(20), nullable=True)
    terms_accepted_at = Column(DateTime, nullable=True)
    xp_level = Column(String, default="Pasajero Novato")
    firebase_uid = Column(String, nullable=True, unique=True)  # UID de Firebase Auth
    # Billetera: 1 ion = 1 USD, guardado en centavos para no perder precisión.
    diamonds_cents = Column(Integer, default=0, nullable=False)
    # Pases de viaje comprados en COMBOS de la Tienda Fe (solo rutas internas).
    ride_passes = Column(Integer, default=0, nullable=False, server_default="0")
    # Fe ganado en total (no baja al canjear): define el nivel por elemento químico.
    fe_lifetime = Column(Integer, default=0, nullable=False)
    friend_code = Column(String(12), nullable=True, unique=True, index=True)  # Código de enlace, p. ej. Li-4F7Q
    # Conductor favorito: «Pedir a Ana» y primera opción del botón Urgente.
    favorite_driver_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    # Relaciones
    driver_profile = relationship("DriverProfile", back_populates="user", uselist=False)

    @property
    def driver_status(self) -> str | None:
        """Estado de la postulación de conductor (la app elige el modo al entrar)."""
        return self.driver_profile.verification_status if self.driver_profile else None

    passenger_rides = relationship("Ride", back_populates="passenger", foreign_keys="Ride.passenger_id")
    driver_rides = relationship("Ride", back_populates="driver", foreign_keys="Ride.driver_id")


class DriverProfile(Base):
    __tablename__ = "driver_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    moto_brand_model = Column(String, default="Bera SBR 150")  # Muy común en Venezuela
    moto_color = Column(String, default="Negro")
    plate = Column(String, default="AB1C23D")
    helmet_provided = Column(Boolean, default=True)  # Casco adicional para el pasajero
    is_available = Column(Boolean, default=True)
    rating_avg = Column(Float, default=5.0)
    trips_count = Column(Integer, default=0)
    current_location_tag = Column(String, default="Entrada UNC - Altos Mirandinos")
    # Postulación: pendiente -> en_revision -> inspeccion -> aprobado | rechazado
    verification_status = Column(String, default="pendiente", nullable=False)
    verification_notes = Column(Text, nullable=True)  # Mensaje del administrador al conductor
    inspection_date = Column(String, nullable=True)  # Cita para la inspección de la moto
    # Postulación desde una cuenta de pasajero (dos etapas): respuestas de la solicitud
    # corta, fotos de la moto (JSON {lado: archivo}) y la cita que propone el conductor.
    request_answers = Column(Text, nullable=True)
    moto_photos = Column(Text, nullable=True)
    inspection_proposed = Column(String, nullable=True)
    license_number = Column(EncryptedString, nullable=True)
    moto_year = Column(Integer, nullable=True)
    submitted_at = Column(DateTime, default=utcnow)
    reviewed_at = Column(DateTime, nullable=True)
    # Último aviso de "hay pasajeros buscando moto" (como máximo uno cada 30 minutos).
    last_demand_push_at = Column(DateTime, nullable=True)
    # Última vez que la app del conductor estuvo conectada (ver drivers.is_online).
    last_seen_at = Column(DateTime, nullable=True)
    # Campos de pago del conductor
    binance_address = Column(EncryptedString, nullable=True)
    mobile_payment_number = Column(EncryptedString, nullable=True)
    mobile_payment_bank = Column(EncryptedString, nullable=True)
    mobile_payment_id = Column(EncryptedString, nullable=True)
    bank_account_number = Column(EncryptedString, nullable=True)

    user = relationship("User", back_populates="driver_profile")


class Route(Base):
    __tablename__ = "routes"

    id = Column(Integer, primary_key=True, index=True)
    origin = Column(String, nullable=False)
    destination = Column(String, nullable=False)
    fare_usd = Column(Float, default=1.0)
    estimated_minutes = Column(Integer, default=10)
    popular = Column(Boolean, default=True)
    tag = Column(String, nullable=True)
    # 'interna' = dentro del IVIC; 'externa' = del IVIC hacia afuera.
    scope = Column(String, nullable=False, default="externa", server_default="externa")


class Ride(Base):
    __tablename__ = "rides"

    id = Column(Integer, primary_key=True, index=True)
    passenger_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    driver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    origin = Column(String, nullable=False)
    destination = Column(String, nullable=False)
    is_scheduled = Column(Boolean, default=False)
    scheduled_time = Column(String, nullable=True)  # Formato "YYYY-MM-DD HH:MM" si es programado
    status = Column(String, default="solicitado")  
    # Estados: 'solicitado', 'aceptado', 'en_camino', 'en_curso', 'completado', 'cancelado'
    payment_method = Column(String, default="efectivo")  # 'diamantes', 'efectivo', 'pago_movil', 'pase'
    payment_reference = Column(EncryptedString, nullable=True)
    fare_amount = Column(Float, default=3.0)  # Tarifa base en USD / equivalente
    points_rewarded = Column(Integer, default=15)
    # El conductor también gana el Fe del viaje; marca que ya se le pagó (una sola vez).
    driver_fe_awarded = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow)
    # Línea de tiempo: JSON [{"status": "...", "at": "ISO"}] con cada cambio de estado.
    status_log = Column(Text, nullable=True)
    # Comprobante de pago (captura): archivo privado en EVIDENCE_DIR/receipts.
    receipt_file = Column(String, nullable=True)
    receipt_uploaded_at = Column(DateTime, nullable=True)
    # Pedido Urgente: el servidor elige al conductor y, si no acepta en 60 s,
    # se lo ofrece al siguiente. offered_at marca la oferta al conductor actual.
    is_urgent = Column(Boolean, default=False, nullable=False, server_default="0")
    offered_at = Column(DateTime, nullable=True)
    pickup_zone = Column(String, nullable=True)
    tried_driver_ids = Column(Text, nullable=True)  # JSON [ids] a los que ya se ofreció
    pass_pack_id = Column(Integer, nullable=True)  # Paquete del que salió el pase de combo

    passenger = relationship("User", foreign_keys=[passenger_id], back_populates="passenger_rides")
    driver = relationship("User", foreign_keys=[driver_id], back_populates="driver_rides")
    review = relationship("Review", back_populates="ride", uselist=False)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating_range"),)

    id = Column(Integer, primary_key=True, index=True)
    ride_id = Column(Integer, ForeignKey("rides.id"), unique=True, nullable=False)
    passenger_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    driver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    rating = Column(Integer, nullable=False)  # 1 a 5 estrellas
    badges = Column(String, default="Manejo seguro,Casco limpio")  # Etiquetas seleccionadas
    comment = Column(Text, nullable=True)
    points_earned = Column(Integer, default=5)  # Fe ganado por dejar una reseña útil
    created_at = Column(DateTime, default=utcnow)

    ride = relationship("Ride", back_populates="review")


class WalletTransaction(Base):
    """Movimiento de la billetera de iones. El saldo del usuario se actualiza
    en la misma transacción de base de datos que crea este registro."""
    __tablename__ = "wallet_transactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # recarga, retiro, envio, recepcion, donacion (con iones), donacion_pm (por Pago Móvil),
    # pago_viaje, cobro_viaje, taller, reembolso, bono_bienvenida, combo, pase_viaje
    kind = Column(String, nullable=False)
    amount_cents = Column(Integer, nullable=False)  # Positivo entra, negativo sale
    # pendiente (en revisión o retenido), aprobado, rechazado
    status = Column(String, default="aprobado", nullable=False)
    counterpart_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    ride_id = Column(Integer, ForeignKey("rides.id"), nullable=True)
    reward_id = Column(Integer, ForeignKey("workshop_rewards.id"), nullable=True)
    reference = Column(EncryptedString, nullable=True)  # Referencia de Pago Móvil o datos de retiro
    note = Column(String, nullable=True)
    # Captura del Pago Móvil (recargas y donaciones): archivo privado en EVIDENCE_DIR/wallet.
    receipt_file = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    reviewed_at = Column(DateTime, nullable=True)


class WorkshopReward(Base):
    """Servicios del taller aliado que los conductores canjean con iones."""
    __tablename__ = "workshop_rewards"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    cost_cents = Column(Integer, nullable=False)
    icon = Column(String, default="wrench")
    is_active = Column(Boolean, default=True)


class Link(Base):
    """Enlace (amistad) entre dos usuarios."""
    __tablename__ = "links"
    __table_args__ = (UniqueConstraint("requester_id", "addressee_id", name="uq_links_pair"),)

    id = Column(Integer, primary_key=True, index=True)
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    addressee_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String, default="pendiente", nullable=False)  # pendiente, aceptado
    created_at = Column(DateTime, default=utcnow)


class QuizAnswer(Base):
    """Respuesta a la Reacción del día: una por usuario y día."""
    __tablename__ = "quiz_answers"
    __table_args__ = (UniqueConstraint("user_id", "quiz_date", name="uq_quiz_user_day"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    quiz_date = Column(Date, nullable=False)
    option_index = Column(Integer, nullable=False)
    correct = Column(Boolean, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class Coupon(Base):
    """Cupón de descuento comprado con Fe; se aplica a un viaje."""
    __tablename__ = "coupons"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    percent = Column(Integer, nullable=False)  # 25 o 50
    fe_cost = Column(Integer, nullable=False)
    status = Column(String, default="activo", nullable=False)  # activo, usado
    ride_id = Column(Integer, ForeignKey("rides.id"), nullable=True)
    created_at = Column(DateTime, default=utcnow)


class GradeVoucher(Base):
    """Vale «Pasar con 20»: el Fe queda retenido hasta que el administrador lo revisa."""
    __tablename__ = "grade_vouchers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    subject = Column(String, nullable=False)
    note = Column(String, nullable=True)
    evidence_file = Column(String, nullable=False)  # Nombre en EVIDENCE_DIR (privado)
    fe_cost = Column(Integer, nullable=False)
    status = Column(String, default="pendiente", nullable=False)  # pendiente, aprobado, rechazado
    review_note = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    reviewed_at = Column(DateTime, nullable=True)


class ExchangeRate(Base):
    """Tasa oficial BCV (Bs por USD) de un día en Venezuela."""
    __tablename__ = "exchange_rates"

    id = Column(Integer, primary_key=True, index=True)
    rate_date = Column(Date, nullable=False, unique=True)
    rate = Column(Float, nullable=False)
    source = Column(String, nullable=False)  # dolarapi o manual
    updated_at = Column(DateTime, default=utcnow)


class PerkGrant(Base):
    """Beneficio de nivel ya entregado (cupones de regalo): uno por usuario y nivel."""
    __tablename__ = "perk_grants"
    __table_args__ = (UniqueConstraint("user_id", "z", name="uq_perk_user_level"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    z = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class DemandEvent(Base):
    """Un pasajero buscó conductor y no había ninguno disponible."""
    __tablename__ = "demand_events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    drivers_notified = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=utcnow, index=True)


class Zone(Base):
    """Paradas del campus («Estoy en: …»). Solo sirven para contar quién está cerca;
    las tarifas siguen saliendo de las rutas. El administrador las edita en el panel."""
    __tablename__ = "zones"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), nullable=False, unique=True)
    active = Column(Boolean, default=True, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)


class StreakFreeze(Base):
    """Comodín comprado con Fe: esa semana sin viajes no rompe la racha."""
    __tablename__ = "streak_freezes"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_streak_freeze_week"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    week_start = Column(Date, nullable=False)  # Lunes de la semana protegida (hora de Venezuela)
    fe_cost = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class PassPack(Base):
    """Paquete de pases de viaje (combo) con vigencia de 1 mes."""
    __tablename__ = "pass_packs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    combo_id = Column(String, nullable=False)
    total = Column(Integer, nullable=False)
    remaining = Column(Integer, nullable=False)
    purchased_at = Column(DateTime, default=utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)


def phone_fingerprint(phone: str | None) -> str | None:
    """Índice ciego del teléfono normalizado (+58 412 1234567); sin descifrar nada se puede buscar."""
    if not phone:
        return None
    try:
        value = normalize_phone(phone)
    except ValueError:
        value = re.sub(r"\D", "", phone)  # Teléfonos viejos fuera de formato
    return blind_index(value)


@event.listens_for(User, "before_insert")
@event.listens_for(User, "before_update")
def _sync_phone_hash(mapper, connection, user: User) -> None:
    user.phone_hash = phone_fingerprint(user.phone)
