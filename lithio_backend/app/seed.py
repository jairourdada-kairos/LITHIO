from datetime import timedelta

from .database import SessionLocal, engine, Base
from .drivers import OPEN_RIDE_STATUSES
from .models import PassPack, User, DriverProfile, Ride, Review, Route, WorkshopReward, Zone, phone_fingerprint
from .links_service import RIDE_FE, assign_friend_code, award_fe
from sqlalchemy import inspect, text
from .crypto import encrypt, is_encrypted
from .timeutil import utcnow

# RUTAS INICIALES. AQUÍ se pueden EDITAR (origen, destino, precio en dólares y minutos),
# AÑADIR (copia un bloque de { hasta },) o ELIMINAR (borra el bloque).
# OJO: esta lista solo se carga cuando la base de datos no tiene rutas. Con la app ya en
# uso, las rutas y sus precios se cambian desde el panel web (/dashboard), sin tocar código.
ROUTE_CATALOG = [
    {
        "origin": "UNC",
        "destination": "BIBLIOTECA",
        "fare_usd": 1.50,
        "estimated_minutes": 8,
        "popular": True,
        "tag": "Ruta corta estudiantil",
        "scope": "interna"
    },
    {
        "origin": "UNC",
        "destination": "REDOMA DE SAN ANTONIO",
        "fare_usd": 2.50,
        "estimated_minutes": 12,
        "popular": True,
        "tag": "Ruta principal",
        "scope": "externa"
    },
    {
        "origin": "UNC",
        "destination": "RESTO DEL IVIC",
        "fare_usd": 2.00,
        "estimated_minutes": 10,
        "popular": True,
        "tag": "Conexión IVIC",
        "scope": "interna"
    },
    {
        "origin": "BIBLIOTECA",
        "destination": "REDOMA DE SAN ANTONIO",
        "fare_usd": 2.50,
        "estimated_minutes": 12,
        "popular": True,
        "tag": "Ruta bibliotecaria",
        "scope": "externa"
    },
    {
        "origin": "UNC",
        "destination": "CARACAS",
        "fare_usd": 6.00,
        "estimated_minutes": 35,
        "popular": True,
        "tag": "Bajada a Caracas",
        "scope": "externa"
    },
    {
        "origin": "BIBLIOTECA",
        "destination": "CARACAS",
        "fare_usd": 6.50,
        "estimated_minutes": 38,
        "popular": False,
        "tag": "Ruta referencia",
        "scope": "externa"
    }
]

# ZONAS INICIALES (decisión de Jairo, 30/11). Solo se cargan si la tabla está vacía;
# después se activan, desactivan o agregan desde el panel.
ZONE_CATALOG = [
    "UNC",
    "Canchas de la UNC",
    "Biblioteca Marcel Roche",
    "Comedor del IVIC",
    "Parque Tecnológico",
    "Biomateriales",
    "Canchas del IVIC",
    "Entrada del IVIC (Panamericana, km 11)",
    "Centro de Química",
    "Centro de Ecología",
    "Centro de Medicina Experimental",
    "Centro de Medicina Regenerativa",
    "Centro de Ingeniería de Materiales y Nanotecnología",
    "Centro de Estudio de la Ciencia",
    "Centro de Biotecnología Agrícola",
    "Centro de Estudios Especializados en Química Medicinal",
    "Departamento de Matemática",
    "Centro Tecnológico y Postgrado (CEA)",
]


def seed_zones(db):
    if db.query(Zone.id).first() is None:
        db.add_all(Zone(name=name, sort_order=index) for index, name in enumerate(ZONE_CATALOG))
        db.commit()


def sync_route_catalog(db):
    """Replace the original demo routes once with the requested UNC catalog."""
    existing_routes = db.query(Route).all()
    legacy_names = {
        "Campus UNC",
        "Biblioteca Central UNC",
        "Biblioteca UNC",
        "IVIC",
        "San Antonio de los Altos",
        "Caracas"
    }
    has_legacy_routes = any(
        route.origin in legacy_names or route.destination in legacy_names
        for route in existing_routes
    )

    if not existing_routes or has_legacy_routes:
        db.query(Route).delete(synchronize_session=False)
        for route_data in ROUTE_CATALOG:
            db.add(Route(**route_data))

# Columnas agregadas después de la primera versión; create_all() no altera tablas existentes.
ADDED_COLUMNS = {
    "users": {
        "cedula": "TEXT",
        "cedula_hash": "VARCHAR(64)",
        "phone_hash": "VARCHAR(64)",
        "career": "VARCHAR",
        "semester": "VARCHAR",
        "occupation": "VARCHAR",
        "institution": "VARCHAR",
        "work_area": "VARCHAR",
        "diamonds_cents": "INTEGER NOT NULL DEFAULT 0",
        "ride_passes": "INTEGER NOT NULL DEFAULT 0",
        "fe_lifetime": "INTEGER NOT NULL DEFAULT 0",
        "friend_code": "VARCHAR(12)",
        "active_session_id": "VARCHAR(64)",
        "active_web_session_id": "VARCHAR(64)",
        "profile_updated_at": "TIMESTAMP",
        "push_token": "VARCHAR",
        "terms_version": "VARCHAR(20)",
        "terms_accepted_at": "TIMESTAMP",
        "retention_push_enabled": "BOOLEAN NOT NULL DEFAULT TRUE",
        "last_retention_push_at": "TIMESTAMP",
        "favorite_driver_id": "INTEGER",
    },
    "rides": {
        "status_log": "TEXT",
        "receipt_file": "VARCHAR",
        "receipt_uploaded_at": "TIMESTAMP",
        "driver_fe_awarded": "BOOLEAN NOT NULL DEFAULT 0",
        "is_urgent": "BOOLEAN NOT NULL DEFAULT FALSE",
        "offered_at": "TIMESTAMP",
        "pickup_zone": "VARCHAR",
        "tried_driver_ids": "TEXT",
        "pass_pack_id": "INTEGER",
    },
    "wallet_transactions": {
        "receipt_file": "VARCHAR",
    },
    "routes": {
        "scope": "VARCHAR NOT NULL DEFAULT 'externa'",
    },
    "driver_profiles": {
        "last_demand_push_at": "TIMESTAMP",
        "last_seen_at": "TIMESTAMP",
        "mobile_payment_bank": "TEXT",
        "mobile_payment_id": "TEXT",
        # Los conductores que ya existían antes de la verificación quedan aprobados.
        "verification_status": "VARCHAR NOT NULL DEFAULT 'aprobado'",
        "verification_notes": "TEXT",
        "inspection_date": "VARCHAR",
        "request_answers": "TEXT",
        "moto_photos": "TEXT",
        "inspection_proposed": "VARCHAR",
        "license_number": "TEXT",
        "moto_year": "INTEGER",
        "submitted_at": "TIMESTAMP",
        "reviewed_at": "TIMESTAMP",
    },
}

# Columnas EncryptedString que pudieron guardarse en texto plano antes del cifrado.
ENCRYPTED_COLUMNS = {
    "users": ("phone", "cedula"),
    "driver_profiles": (
        "license_number",
        "binance_address",
        "mobile_payment_number",
        "mobile_payment_bank",
        "mobile_payment_id",
        "bank_account_number",
    ),
    "rides": ("payment_reference",),
}


def ensure_columns(db):
    inspector = inspect(db.get_bind())
    scope_added = False
    for table, columns in ADDED_COLUMNS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        for column, column_type in columns.items():
            if column not in existing:
                db.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}"))
                if (table, column) == ("routes", "scope"):
                    scope_added = True
    if scope_added:
        # Rutas existentes: solo estas dos quedan dentro del IVIC.
        db.commit()
        db.execute(text(
            "UPDATE routes SET scope = 'interna' WHERE origin = 'UNC' "
            "AND destination IN ('BIBLIOTECA', 'RESTO DEL IVIC')"
        ))
        db.commit()
    if "cedula_hash" not in {index["name"] for index in inspector.get_indexes("users")}:
        db.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_cedula_hash ON users (cedula_hash)"))
    db.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_friend_code ON users (friend_code)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS ix_users_phone_hash ON users (phone_hash)"))
    # Viajes: se consultan por pasajero, conductor y estado en casi cada pantalla.
    db.execute(text("CREATE INDEX IF NOT EXISTS ix_rides_passenger_status ON rides (passenger_id, status)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS ix_rides_driver_status ON rides (driver_id, status)"))
    db.commit()


def backfill_user_fields(db):
    """Código de enlace para todos y Fe histórico mínimo igual al saldo actual."""
    for user in db.query(User).filter(User.friend_code.is_(None)).all():
        assign_friend_code(db, user)
    for user in db.query(User).filter(User.phone_hash.is_(None)).all():
        user.phone_hash = phone_fingerprint(user.phone)
    db.execute(text("UPDATE users SET fe_lifetime = points WHERE fe_lifetime < points"))
    db.commit()


def backfill_driver_fe(db):
    """Paga a los conductores el Fe de los viajes que completaron antes de que lo ganaran."""
    for ride in db.query(Ride).filter(Ride.status == "completado", Ride.driver_fe_awarded.is_(False)).all():
        driver = db.get(User, ride.driver_id)
        if driver:
            award_fe(driver, ride.points_rewarded or 0)
        ride.driver_fe_awarded = True
    db.commit()


def recompute_driver_stats(db):
    """Viajes completados y calificación de cada conductor, contados desde la base."""
    for profile in db.query(DriverProfile).all():
        profile.trips_count = db.query(Ride).filter(
            Ride.driver_id == profile.user_id, Ride.status == "completado"
        ).count()
        ratings = [rating for (rating,) in db.query(Review.rating).filter(Review.driver_id == profile.user_id)]
        if ratings:
            profile.rating_avg = round(sum(ratings) / len(ratings), 2)
    db.commit()


def sync_open_ride_rewards(db):
    """Los viajes aún sin terminar pagan la recompensa vigente (RIDE_FE)."""
    db.query(Ride).filter(
        Ride.status.in_(OPEN_RIDE_STATUSES),
        Ride.points_rewarded != RIDE_FE,
    ).update({"points_rewarded": RIDE_FE}, synchronize_session=False)
    db.commit()


WORKSHOP_CATALOG = [
    {"title": "Cambio de aceite", "description": "Aceite y mano de obra en el taller aliado.", "cost_cents": 800, "icon": "oil"},
    {"title": "Ajuste de cadena", "description": "Tensado y lubricación de la cadena.", "cost_cents": 300, "icon": "link-variant"},
    {"title": "Lavado de moto", "description": "Lavado completo de la moto.", "cost_cents": 400, "icon": "water"},
    {"title": "Mantenimiento general", "description": "Revisión de frenos, luces y cauchos.", "cost_cents": 1500, "icon": "wrench"},
]

# Servicios añadidos después del primer catálogo: se agregan una vez si aún no existen.
WORKSHOP_EXTRAS = [
    {"title": "Pastillas de freno", "description": "Pastillas nuevas y ajuste de un freno.", "cost_cents": 1200, "icon": "brake"},
    {"title": "Revisión eléctrica", "description": "Luces, cruces, corneta y batería.", "cost_cents": 600, "icon": "lightbulb"},
    {"title": "Cauchos: calibración y parche", "description": "Presión correcta y reparación de un pinchazo.", "cost_cents": 250, "icon": "tire"},
    {"title": "Cambio de bujía", "description": "Arranque fácil y menos consumo de gasolina.", "cost_cents": 500, "icon": "spark-plug"},
]


def seed_workshop(db):
    if db.query(WorkshopReward).count() == 0:
        for item in WORKSHOP_CATALOG:
            db.add(WorkshopReward(**item))
    # Los servicios nuevos llegan también a las bases que ya tenían catálogo.
    # Para quitar uno, desactívalo en el panel (si se borra, vuelve al reiniciar).
    existing = {title for (title,) in db.query(WorkshopReward.title).all()}
    for item in WORKSHOP_EXTRAS:
        if item["title"] not in existing:
            db.add(WorkshopReward(**item))
    db.commit()


def migrate_plaintext_columns(db):
    """Cifra los datos sensibles heredados que siguen en texto plano. Es idempotente."""
    migrated = 0
    for table, columns in ENCRYPTED_COLUMNS.items():
        for column in columns:
            rows = db.execute(
                text(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL")
            ).all()
            for row_id, value in rows:
                if not is_encrypted(value):
                    db.execute(
                        text(f"UPDATE {table} SET {column} = :value WHERE id = :id"),
                        {"value": encrypt(value), "id": row_id},
                    )
                    migrated += 1
    db.commit()
    if migrated:
        print(f"Cifrado en reposo: {migrated} valores sensibles heredados fueron cifrados.")

def sync_legacy_copy(db):
    for user in db.query(User).all():
        if user.xp_level and "UNC" in user.xp_level:
            user.xp_level = user.xp_level.replace("UNC", "LITHIO")
    db.commit()

def migrate_legacy_ride_passes(db):
    """Convierte User.ride_passes heredados en paquetes con vigencia de 30 días (idempotente)."""
    now = utcnow()
    users = db.query(User).filter(User.ride_passes > 0).all()
    if not users:
        return
    for user in users:
        db.add(
            PassPack(
                user_id=user.id,
                combo_id="anterior",
                total=user.ride_passes,
                remaining=user.ride_passes,
                purchased_at=now,
                expires_at=now + timedelta(days=30),
            )
        )
        user.ride_passes = 0
    db.commit()


def seed_database():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    ensure_columns(db)
    migrate_legacy_ride_passes(db)
    migrate_plaintext_columns(db)
    backfill_user_fields(db)
    backfill_driver_fe(db)
    sync_open_ride_rewards(db)
    seed_workshop(db)
    sync_route_catalog(db)
    seed_zones(db)
    sync_legacy_copy(db)
    recompute_driver_stats(db)

    admin = db.query(User).filter(User.email == "jairourdada@gmail.com").first()
    if admin:
        # Solo completa lo que falte: nunca pisa lo que el administrador cambió
        # desde la app (foto, nombre, teléfono, moto, viajes ni calificación).
        admin.name = admin.name or "Jairo Eduardo Urdaneta González"
        admin.phone = admin.phone or "+58 412 4091527"
        admin.role = "ambos"
        db.flush()

        if not db.query(DriverProfile).filter(DriverProfile.user_id == admin.id).first():
            db.add(DriverProfile(
                user_id=admin.id,
                verification_status="aprobado",
                moto_brand_model="Bera SBR 2026",
                moto_color="Roja",
                plate="AA9X12Y",
                helmet_provided=True,
                is_available=True,
                rating_avg=0,
                trips_count=0,
                current_location_tag="Campus UNC - Edificio Central"
            ))
        db.commit()
        db.close()
        return

    # 1. Desarrollador del proyecto: Jairo (la idea y el nombre son de Jhonnyer Andrade)
    jairo = User(
        name="Jairo Eduardo Urdaneta González",
        email="jairourdada@gmail.com",
        phone="+58 412 4091527",
        role="ambos",
        avatar_url="https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=200&auto=format&fit=crop&q=80",
        points=0,
        xp_level="Administrador LITHIO 🏍️"
    )
    db.add(jairo)
    db.flush()

    jairo_driver = DriverProfile(
        user_id=jairo.id,
        verification_status="aprobado",
        moto_brand_model="Bera SBR 2026",
        moto_color="Roja",
        plate="AA9X12Y",
        helmet_provided=True,
        is_available=True,
        rating_avg=0,
        trips_count=0,
        current_location_tag="Campus UNC - Edificio Central"
    )
    db.add(jairo_driver)

    # 2. Pasajero demo mínimo para pruebas de flujo de viajes
    sofia = User(
        id=4,
        name="Sofía Valero",
        email="sofia.valero@unc.edu.ve",
        phone="+58 416 3332211",
        role="pasajero",
        avatar_url="https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=200&auto=format&fit=crop&q=80",
        points=220,
        xp_level="Viajera Frecuente LITHIO ⭐"
    )
    db.add(sofia)

    db.commit()
    db.close()
    print("Base de datos inicializada con datos semilla exitosamente.")

if __name__ == "__main__":
    seed_database()
