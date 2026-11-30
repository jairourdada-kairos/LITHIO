# Tarea Antigravity · Combos de viajes: precio nuevo y vigencia de 1 mes

Rama `fase-1/backend-seguridad`. NO cambies de rama, NO hagas commit, NO toques nada fuera de los archivos listados.
NO toques `docs/ponencia/`, `lithio_descarga/`, `.claude/`, `lithio_dashboard/`. No renombres rutas ni el valor `diamantes`. Nada de módulos nativos nuevos.

## 1. Backend (`lithio_backend/app`)

### 1.1 `routers/fe_store.py`
- `COMBOS`: el `combo-30` pasa a `"price": 25.0`. Los demás quedan igual. No cambies ids.
- Nueva constante `PASS_VALID_DAYS = 30` (comentario: «AQUÍ se cambia cuántos días dura un combo»).
- `GET /api/fe-store`: `"combos"` devuelve cada combo con la clave extra `"valid_days": PASS_VALID_DAYS`
  (`[{**c, "valid_days": PASS_VALID_DAYS} for c in COMBOS]`).
  `"ride_passes"` = `wallet_service.active_passes(db, user.id)`.
  Agrega `"passes_expire_at"` = `wallet_service.next_pass_expiry(db, user.id)` (ISO con sufijo `Z` o `None`)
  y `"pass_packs"` = `wallet_service.pass_packs_payload(db, user.id)`.
- `POST /api/fe-store/combos`: en vez de sumar a `User.ride_passes`, crea un paquete con
  `wallet_service.grant_pass_pack(db, buyer, combo["id"], combo["passes"])`. Responde
  `{"ride_passes": ..., "passes_expire_at": ..., "diamonds": ...}` (los dos primeros con las funciones de abajo).

### 1.2 `models.py`
- Nueva tabla `PassPack` (`__tablename__ = "pass_packs"`):
  `id` PK, `user_id` Integer FK `users.id` index, `combo_id` String, `total` Integer, `remaining` Integer,
  `purchased_at` DateTime default `utcnow`, `expires_at` DateTime index.
- `Ride`: nueva columna `pass_pack_id = Column(Integer, nullable=True)` (de qué paquete salió el pase).
- Deja `User.ride_passes` en el modelo (columna heredada; ya no se usa para contar).

### 1.3 `wallet_service.py`
Funciones nuevas (usa `utcnow()` de `timeutil`, fechas naive UTC):
- `active_passes(db, user_id) -> int`: suma de `remaining` de paquetes del usuario con `remaining > 0` y `expires_at > utcnow()`.
- `next_pass_expiry(db, user_id) -> str | None`: el `expires_at` más próximo de esos paquetes, como `dt.isoformat() + "Z"`.
- `pass_packs_payload(db, user_id) -> list`: paquetes vigentes ordenados por `expires_at` asc:
  `[{"id", "combo_id", "total", "remaining", "expires_at" (ISO+Z)}]`.
- `grant_pass_pack(db, user, combo_id, passes, days=30) -> PassPack`: crea el paquete con
  `purchased_at=utcnow()`, `expires_at=utcnow()+timedelta(days=days)`, `total=remaining=passes`; hace `db.flush()`.
- `hold_ride_pass(db, passenger, ride)`: descuenta 1 del paquete vigente que vence PRIMERO.
  Recorre los candidatos (`remaining > 0`, `expires_at > ahora`, orden `expires_at` asc, `id` asc) y para cada uno
  hace un UPDATE condicional `remaining = remaining - 1 WHERE id = :id AND remaining >= 1` (igual que hoy, para que
  dos pedidos a la vez no gasten el mismo pase). Al primero que actualice, pone `ride.pass_pack_id = pack.id` y sigue
  como hoy (registro `pase_viaje` pendiente). Si ninguno actualiza: el mismo HTTPException 400 de hoy.
- `refund_ride_payment`: si había pase retenido, en vez de sumar a `User.ride_passes` suma 1 a `remaining` del paquete
  `ride.pass_pack_id`. Si `pass_pack_id` es None (pase apartado antes de esta versión) o el paquete no existe, crea un
  paquete `combo_id="devolucion"` de 1 pase con vencimiento de 30 días.

### 1.4 `main.py` (~línea 1173)
- Cambia `(passenger.ride_passes or 0) < 1` por `wallet_service.active_passes(db, passenger.id) < 1`. Nada más en main.py.

### 1.5 `routers/wallet.py` (~línea 178)
- `"ride_passes": wallet.active_passes(db, user.id)` y agrega `"passes_expire_at": wallet.next_pass_expiry(db, user.id)`
  (revisa el nombre con que se importa wallet_service en ese archivo).

### 1.6 `seed.py`
- `ADDED_COLUMNS["rides"]`: agrega `"pass_pack_id": "INTEGER"`.
- Nueva función `migrate_legacy_ride_passes(db)` (idempotente): para cada usuario con `ride_passes > 0` crea un `PassPack`
  `combo_id="anterior"`, `total=remaining=ride_passes`, `purchased_at=ahora`, `expires_at=ahora+30 días`,
  y pone `ride_passes = 0`. Commit. Llámala en `seed_database()` justo después de `ensure_columns(db)`.
  `create_all` ya crea la tabla nueva.

## 2. Pruebas (`lithio_backend/tests`)
- Ajusta lo que rompa por el cambio de contrato, sin borrar pruebas:
  - `test_combos_binance.py`: la aserción del combo-10 debe incluir `"valid_days": 30`; la respuesta de compra
    ahora trae `passes_expire_at` (comprueba `ride_passes == 10` y `diamonds == 2.0` y que `passes_expire_at` no sea None).
  - `test_audit_phase1.py::test_atomic_ride_pass_prevents_double_hold_on_sqlite`: en vez de `ride_passes = 1`,
    crea el paquete con `wallet_service.grant_pass_pack(db_a, user, "combo-5", 1)` y al final comprueba
    `wallet_service.active_passes(session(), 4) == 0`.
- Archivo NUEVO `tests/test_combo_expiry.py` con:
  1. `combo-30` cuesta 25.0 y viene con `valid_days == 30` en `/api/fe-store`.
  2. Comprar un combo da `passes_expire_at` ≈ ahora + 30 días (tolerancia de 1 minuto).
  3. Un paquete vencido (ponle `expires_at` en el pasado en la base) no cuenta en `ride_passes` y no deja pedir un viaje con `pase` (400).
  4. Con dos paquetes (uno vence en 5 días y otro en 25), pedir un viaje con pase descuenta del que vence en 5 días
     (y `ride.pass_pack_id` es ese paquete).
  5. Al rechazar/cancelar ese viaje, el pase vuelve al MISMO paquete.
  6. `migrate_legacy_ride_passes`: un usuario con `ride_passes = 7` queda con un paquete de 7 que vence en 30 días y `ride_passes = 0`; correrla dos veces no duplica.
  Reutiliza los helpers de `test_combos_binance.py` (`make_internal`, `buy`, `INTERNAL`, `give_diamonds`, `client`).

## 3. App (`lithio_mobile/src`)
- `services/api.ts`: en el tipo de la tienda agrega `passes_expire_at: string | null`, `pass_packs: { id: number; combo_id: string; total: number; remaining: number; expires_at: string }[]`
  y en `FeCombo` `valid_days: number`. En el tipo de la billetera (línea ~262) agrega `passes_expire_at?: string | null`.
  `buyCombo` devuelve también `passes_expire_at: string | null`.
- `components/FeStoreModal.tsx`:
  - Bajo el saldo de pases (tile «Pases») o justo debajo de la fila de saldos, una línea por paquete vigente:
    «Vence el 30/12 · quedan N» (fecha `dd/mm` en hora local con `padStart`, N = `remaining`). Si no hay paquetes, nada.
    Estilo rico, no plano: chip con fondo `themed()` suave, icono `clock-outline` de MaterialCommunityIcons, texto en color primario.
  - Texto del encabezado de combos: «Paga con iones y recibe tus pases al instante. Cada combo dura 1 mes: úsalo en rutas internas (dentro del IVIC).»
  - En cada tarjeta de combo agrega una línea pequeña «Vigencia: 1 mes» (usa `combo.valid_days`: 30 → «1 mes»; otro valor → «N días»).
  - Confirmación de compra: «Pagarás {formatLi(price)} de tu billetera y recibirás {passes} pases al instante. Vencen en 1 mes; los que no uses se pierden. Cada pase es un viaje en rutas internas (dentro del IVIC).»
  - Alerta de éxito: «Ya tienes N pases. Vencen el dd/mm.»
- `components/RequestRideModal.tsx` y `components/UrgentRideSheet.tsx`: donde se muestra cuántos pases hay, agrega «· vence dd/mm» con `passes_expire_at` (guárdalo en un estado junto a `passes`). Sin cambiar el diseño, solo el texto.
- Pon el helper de fecha en un solo lugar (por ejemplo `src/utils/format.ts` si ahí está `formatLi`, como `formatShortDate(iso)`), y úsalo en los tres archivos.
- Usa `formatLi()` para montos y `themed()` para colores. Botones simétricos. No cambies el layout existente: solo agrega.

## 4. Verificación (córrela tú)
- `lithio_backend/venv/Scripts/python -m pytest -q` en verde.
- `npx tsc --noEmit` en `lithio_mobile` en verde.
- Al terminar, escribe en el chat «LISTO» y la lista de archivos que tocaste.
