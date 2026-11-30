# Tarea para Antigravity: Bloque F (P1)

Lee antes las filas O3, O4, O5, O7 y O8 de la sección 5 y el punto 4.4 de `docs/innova/PLAN_INNOVA.md`.
Empieza **solo cuando el Bloque D esté terminado** (`tarea_antigravity_bloque_d.md`).

**Reglas**
- No hagas commit, no cambies de rama, no instales paquetes.
- No renombres rutas ni el valor `'diamantes'`. No cambies contratos que ya existen; solo agrega campos o endpoints.
- Textos en español; los iones se escriben «Li⁺». Panel: botones del mismo tamaño y centrados, estilo actual.
- Pruebas del backend: `lithio_backend/venv/Scripts/python -m pytest -q` (desde `lithio_backend`). Tipos de la app: `npx tsc --noEmit` en `lithio_mobile`. Ambos deben quedar en verde.
- La tarea `tarea_antigravity_zonas.md` toca los mismos 3 archivos del panel: si aún no la hiciste, hazla en esta misma pasada, antes de la parte 6.

## 1. O3: pool y event loop (`lithio_backend/app/database.py`, `routers/wallet.py`, `main.py`)
- En `database.py`, solo cuando NO es SQLite, agrega a `engine_options`: `pool_size=10`, `max_overflow=20`, `pool_timeout=10` (deja `pool_pre_ping` y `pool_recycle`).
- En los endpoints `async def` de `routers/wallet.py` y en los de viajes de `main.py`: mueve el trabajo de base (consultas, `wallet.*`, `db.commit()`) a una función síncrona y llámala con `await run_in_threadpool(fn, ...)` (`from starlette.concurrency import run_in_threadpool`). Los `await manager.send_personal_message(...)` quedan en el endpoint async, después. No cambies respuestas, códigos ni mensajes.

## 2. O4: caché negativa de la tasa BCV (`routers/rates.py`)
- Si `fetch_official_rate()` falla, guarda en memoria del módulo la hora del fallo (`time.monotonic()`) y durante **5 minutos** no vuelvas a llamar a la fuente: sirve la última tasa guardada con `is_current: false`.
- Expón una función `reset_failure_cache()` para las pruebas.
- Prueba nueva en `lithio_backend/tests/test_bloque_f.py`: con la fuente simulada caída (monkeypatch de `fetch_official_rate` que lanza y cuenta llamadas), dos GET seguidos a `/api/rates/bcv` llaman a la fuente **una sola vez** y responden la última tasa con `is_current` falso.

## 3. O5: recuperación de cuenta limitada por correo (`routers/recovery.py`)
- Además del límite por IP, limita por destinatario: máximo **3 envíos por correo cada 30 minutos** (usa `rate_limit._hit(...)` o un helper nuevo en `rate_limit.py`, clave = correo en minúsculas). Si se pasa, responde igual que hoy cuando no se envía nada (no reveles si el correo existe), pero sin enviar el correo.
- Pruebas en `test_bloque_f.py`: el 4.º intento al mismo correo no llama a `send_password_reset` (monkeypatch que cuenta), y otro correo sí se envía. Llama a `rate_limit.reset()` al inicio de cada prueba.

## 4. O8: conductores sin notificaciones (`routers/driver_applications.py`)
- En `GET /api/admin/drivers` agrega `"has_push": bool(profile.user.push_token)` a cada conductor. Prueba en `test_bloque_f.py`.

## 5. Aprobar varias recargas a la vez (`routers/wallet.py`)
- Nuevo `POST /api/admin/wallet/bulk` (admin) con `{ "ids": [int, ...] (1 a 50), "action": "aprobar" | "rechazar", "note": str | null }`.
- Revisa **cada movimiento por separado** con la misma lógica de `review_transaction` (reutilízala: extrae la parte común a una función), en su propia transacción; si uno falla (no existe, ya revisado, error), sigue con los demás.
- Responde `{ "results": [{ "id", "ok": bool, "status"?: str, "detail"?: str }] }`.
- Prueba en `test_bloque_f.py`: 2 recargas pendientes + 1 id inexistente → 2 ok y 1 con `ok: false`; los saldos suben.

## 6. Panel (`lithio_dashboard/app.js`, `index.html`, `style.css`)
- Conductores: una insignia **«sin notificaciones»** (gris/ámbar, con ícono de campana tachada) cuando `has_push` es falso.
- Billetera pendiente: una casilla por tarjeta de recarga, una casilla «Seleccionar todas» y un botón **«Aprobar seleccionadas (N)»** que llama `POST /api/admin/wallet/bulk` con `requestAdmin(...)`, pide confirmación con el total en Li⁺ y luego muestra cuántas se aprobaron y cuáles fallaron (`detail`). Recarga la lista al terminar.

## 7. O7: formatos únicos y `PressableScale` (`lithio_mobile/`)
- Busca en `lithio_mobile/src` los montos escritos a mano (`` `Li⁺ ${...toFixed(2)}` ``, `` `$${...toFixed(2)}` ``, `◆`) y cámbialos por `formatLi()` / `formatUsd()` de `services/rates.ts`.
- `RequestRideModal` ya usa `PressableScale` desde el Bloque D: verifica que no quede ningún `TouchableOpacity` ahí.

## Al terminar
Escribe en el chat los archivos tocados y la salida final de `pytest -q` y de `tsc`. Claude revisa, hace commit y publica.
