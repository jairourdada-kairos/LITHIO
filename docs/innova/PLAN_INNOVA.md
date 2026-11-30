# LITHIO en Innova Venezuela: plan

El evento empieza el 3 de diciembre de 2026 y dura dos días. Hay stand y se esperan alrededor de 10.000 visitantes.
Este documento resume la auditoría del 30 de noviembre y propone los cambios por prioridad. Está pendiente del OK de Jairo y todavía no se ha programado nada.

**Prioridades**
- **P0:** se hace antes del evento.
- **P1:** se hace antes del evento si da tiempo; si no, justo después.
- **P2:** después del evento.

**Reglas que siguen todos los cambios**
- Todo se publica por OTA: nada de módulos nativos nuevos y la versión sigue en 1.0.0.
- Los colores salen de `themed()`.
- No se renombran rutas ni el valor `diamantes` de la base de datos.
- No se suben réplicas sin preguntar.

---

## 0. Hallazgos de la auditoría

### 0.1 Escala e infraestructura

| # | Hallazgo | Evidencia | Prioridad |
|---|---|---|---|
| E1 | El backend corre con **un solo proceso**: un worker de uvicorn y una réplica. Los WebSockets (`realtime.py`) y los límites de tasa (`rate_limit.py`) viven en memoria, así que no se puede subir de réplicas sin Redis. | `Dockerfile` (CMD), `realtime.py` | Información: se mantiene |
| E2 | El pool de Postgres usa los valores de SQLAlchemy (5 conexiones más 10 de desborde) y no tiene `pool_timeout` propio. FastAPI atiende hasta 40 peticiones síncronas a la vez, así que con carga algunas esperan conexión. | `database.py` | P1 |
| E3 | Hay **endpoints `async def` que consultan la base de forma síncrona**: `request_ride`, `update_ride_status`, `create_review`, recargas, envíos, retiros y la revisión del administrador, entre otros (unos 20 en total). Mientras consultan, frenan el event loop y con él todos los WebSockets. | `main.py:1068`, `routers/wallet.py` | P1 |
| E4 | La tasa BCV se guarda una vez por día en la base. Si la fuente se cae, **cada petición vuelve a intentarlo y espera hasta 6 s**, porque los fallos no se guardan en caché. | `routers/rates.py:50` | P1 |
| E5 | El **APK pesa 89 MB** (88.975.919 bytes) y lo sirve Railway desde el volumen `/data`. Con 1.000 descargas son unos 89 GB de salida que factura Railway; hay que confirmar la tarifa del plan. En la Wi-Fi del stand, 89 MB por teléfono es lento. | `curl -I /descargar/LITHIO.apk` | P0 (decisión) |
| E6 | Los volúmenes son de **500 MB**: la API usa 139 MB y Postgres 112 MB. Eso sugiere un plan con recursos limitados. Jairo debe confirmar qué plan de Railway tiene. | `railway volume list` | P0 (pregunta) |
| E7 | **Los respaldos de la base son manuales.** El último en la nube es del 26/11 (`backups/nube/lithio_20261126_0701.sql`). | `scripts/respaldar_nube.ps1` | P0 |
| E8 | Tiempos medidos desde aquí: `/health`, `/api/routes`, `/api/rates/bcv` y `/app/` responden en unos 0,45 s. Railway entrega el bundle web de 2,6 MB comprimido con gzip. | `curl` | Bien |
| E9 | **Firebase Auth:** el registro exige Gmail y correo verificado. Firebase limita cuántas cuentas nuevas se crean por IP y cuántos correos de verificación se envían al día. En el stand todos comparten la IP de la Wi-Fi. Hay que revisar las cuotas reales en la consola de Firebase y empujar el registro con Google, que no necesita correo de verificación. | `auth.py:51`, `auth.py:170` | P0 (revisar) y P1 |
| E10 | La recuperación de cuenta limita por IP: 5 intentos cada 10 min. En la Wi-Fi del stand, ese cupo se comparte entre todos. | `rate_limit_by_ip("recuperacion", 5, 600)` | P1 |
| E11 | FCM sale en un hilo aparte (`push_service.py:101`), así que no frena las peticiones. Uno de los 2 conductores aprobados **no tiene token de notificaciones**. | Datos del contexto | P0 (operativo) |
| E12 | `/app` responde con `no-cache` incluso en los archivos con hash. Cada visita revalida unos 5 MB de archivos (respuestas 304). | `_FreshWebApp` | P2 |

### 0.2 Flujo y lógica

| # | Hallazgo | Prioridad |
|---|---|---|
| F1 | **Un conductor que cierra la app sigue «disponible».** No se tiene en cuenta si está conectado. Con «Urgente», el pedido caería en alguien que no está. | P0 |
| F2 | **Las solicitudes sin respuesta nunca vencen.** El pasajero queda en «solicitado» hasta que cancela, y los iones quedan retenidos todo ese tiempo. | P0 |
| F3 | **La app no tiene GPS** (`expo-location` no está en el APK) y agregarlo exige un APK nuevo. Para decir «cerca de ti» hay que usar zonas: Parque Tecnológico, la cancha, la entrada de la UNC… El campo `current_location_tag` ya existe, pero solo lo edita el administrador y la app no lo muestra. | P0 (dentro de la sección 2) |
| F4 | Un pasajero **no puede postularse como conductor con su misma cuenta**: `/api/drivers/register` responde 409 «Esta cuenta ya tiene un perfil». Tampoco hay forma de subir fotos de la moto. | P0 (dentro de la sección 1) |
| F5 | El rol queda fijo al iniciar sesión. Una cuenta de conductor no puede pedir viajes como pasajero (`roleAccessError`). | P0 (dentro de la sección 1) |
| F6 | `restoreSession` falla sin red y devuelve al usuario a la bienvenida, aunque la sesión de Firebase siga viva. | P0 (dentro de la sección 1) |
| F7 | En el pedido, si el saldo no alcanza, la app cambia sola a **efectivo**. Debería ofrecer recargar. | P0 (dentro de la sección 3) |

### 0.3 Coherencia

| # | Hallazgo | Prioridad |
|---|---|---|
| C1 | El panel de administración muestra los iones como **«◆»**, el símbolo viejo de los diamantes (`app.js:333, 420, 554, 693` e `index.html:141`). Debe decir `Li⁺`. | P0 |
| C2 | La tarjeta de recarga del panel **no muestra el monto en Bs**, que es lo que el administrador compara contra el Pago Móvil. | P0 |
| C3 | Hay unos **39 `toFixed(2)` sueltos**, con formatos mezclados: `$1.50`, `$1.50 USD` y `Li⁺ 1.50`. Conviene usar `formatLi()` y `formatUsd()` en un solo archivo, al lado del `formatBs()` que ya existe. | P1 |
| C4 | `RequestRideModal` usa `TouchableOpacity` y el resto de la app usa `PressableScale`, así que la respuesta al toque no es igual en todas partes. | P1 |
| C5 | Quedan docstrings internos que dicen «diamantes» (`wallet.py:1`, `fe_store.py:133`). El usuario no los ve. | P2 |
| C6 | Los estados del viaje (`solicitado → aceptado → en_camino → en_curso → completado/cancelado`) coinciden entre `drivers.py` y `types/index.ts`. | Bien |

### 0.4 Seguridad básica

- No hay secretos en git: no aparecen `.env`, keystores ni cuentas de servicio en el repositorio.
- CORS está cerrado en producción.
- `require_admin` protege todas las rutas `/admin`, y al arrancar se comprueba que ninguna quedó sin él (`lifespan`).
- Al pedir un viaje, la tarifa sale del catálogo de rutas, nunca de lo que envía el teléfono.
- Los límites de tasa cuentan por uid, así que la IP compartida del stand no bloquea a todos. La excepción es E10.
- Resultado: **sin hallazgos P0 de seguridad.** El pendiente es que los endpoints nuevos de este plan sigan el mismo patrón: `get_current_user`, `require_current_terms` en los pagos y `rate_limit`.

### 0.5 Toques por flujo, contados en el código

| Flujo | Hoy | Meta |
|---|---|---|
| Registro (pasajero) | Bienvenida → «Soy pasajero» → «Registrarse» → 6 campos + carrera/semestre + Términos → enviar → verificar el correo fuera de la app. Son unos 14 toques más lo que se escribe. | «Registrarse» → **Continuar con Google** → completar cédula y teléfono → Términos → listo: unos 6 toques. |
| Pedir viaje (botón principal) | Iniciar trayecto → tipo → ruta → continuar → conductor → (método) → confirmar: **6 o 7 toques.** | **Urgente → Confirmar: 2 toques.** Con un favorito, «Pedir a Ana» → Confirmar. |
| Pedir viaje (ruta sugerida) | Ruta → conductor → confirmar: 3 toques. | Igual o menos. |
| Conductor | Aceptar → En camino → Recogido → Completar: 4 toques. | Igual. |
| Reseña | Estrellas → enviar: 2 toques. | Igual, más «Hacer favorito». |
| Recarga por Pago Móvil | Billetera → Recargar → monto → Pago Móvil → referencia → captura → enviar: unos 7 toques. | Desde un viaje sin saldo: «Recargar lo que falta», con el monto ya puesto. |
| Postulación de conductor | Hoy exige una cuenta nueva. | Desde la cuenta: «Postularme» → datos de la moto → fotos → cita. |

---

## 1. Entrada como Instagram (P0)

**Qué cambia**
- La bienvenida ofrece solo dos botones simétricos y centrados: **«Iniciar sesión»** y **«Registrarse»**. Se quitan «Soy pasajero» y «Soy conductor».
- Hay **una sola pantalla para iniciar sesión**, que une `PassengerSignIn` y `DriverSignIn`, con Google y con correo.
- **El rol se resuelve después de entrar:**
  - Si la cuenta es `conductor` o `ambos` y la postulación está `aprobado`, entra como conductor.
  - Si no, entra como pasajero.
  - El rol elegido se guarda.
- **Cambiar de modo:**
  - El conductor tiene «Cambiar a pasajero» en Cuenta y un acceso en la barra superior.
  - El pasajero que es conductor aprobado tiene «Cambiar a conductor».
  - El cambio es local: solo se guarda el rol de la sesión.
- **El registro siempre crea una cuenta de pasajero** con `PassengerSignUp`. `DriverSignUp` sale de la entrada.
- **«Quiero ser conductor»** queda dentro de la app (Cuenta y Explora) y funciona **en dos etapas**, como pidió Jairo:
  1. **Solicitud corta.** El pasajero responde si tiene moto propia, si tiene licencia vigente, la marca y el modelo, y deja una nota. Acepta los Términos y la solicitud queda en estado `solicitud`.
  2. **El administrador la revisa** en el panel: «Habilitar formulario» la pasa a `formulario` y le llega una notificación, o la rechaza.
  3. **Formulario completo.** Se abre un panel en la app con:
     - los datos de la moto (marca, modelo, año, color y placa) y la licencia;
     - los datos de cobro (Pago Móvil, Binance y banco), reutilizando los campos de `DriverSignUp`;
     - 3 fotos de la moto (frente, lado y placa), con `expo-image-picker`, que ya está en el APK;
     - **una fecha y hora tentativas para la revisión mecánica**, que el conductor propone.
     Al enviarlo, el estado pasa a `pendiente` y sigue el flujo de siempre: `en_revision` → `inspeccion`, donde el administrador confirma o cambia la cita, → `aprobado`, que cambia el rol a `ambos`.
  4. Todo el tiempo, el conductor ve en qué etapa va y el mensaje «la aprobación tarda alrededor de una semana».
- **La sesión queda abierta.** `restoreSession` deja de exigir red: usa el perfil guardado y lo refresca cuando hay conexión. La sesión única por dispositivo se mantiene.

**Backend**
- `POST /api/drivers/apply`: crea el `DriverProfile` con estado `pendiente` para el usuario actual. Exige Términos y tiene `rate_limit`. Al aprobar, el rol pasa a `ambos`; ya no hace falta una cuenta nueva.
- `POST /api/drivers/me/application/photos`: guarda las fotos en `EVIDENCE_DIR` (privado, no en `/media`) y las ve solo el administrador.
- `POST /api/drivers/apply` crea la solicitud corta. `PUT /api/drivers/me/application` envía el formulario completo y solo se acepta cuando el estado es `formulario`.
- Columnas nuevas, agregadas con el `ALTER TABLE` de `seed.py`: `driver_profiles.moto_photos` (JSON), `request_answers` (JSON) e `inspection_proposed` (texto). Los estados `solicitud` y `formulario` se agregan a `VERIFICATION_STEPS`.
- `/api/drivers/register` sigue funcionando para no romper versiones viejas.

**Archivos afectados**
- Frontend: `App.tsx`, `AuthScreen.tsx`, un `SignInScreen.tsx` nuevo que reemplaza a los dos actuales, `services/session.ts`, `DriverApplicationScreen.tsx`, `AccountScreen.tsx`, `PassengerApp.tsx` y `DriverApp.tsx` (el selector de modo).
- Backend: `main.py`, `routers/driver_applications.py`, `models.py`, `seed.py` y `schemas.py`.
- Panel: las tarjetas de postulación muestran las fotos y la cita.

**Riesgos**
- Si las cuentas ya registradas como conductor (`role="conductor"`) no se tratan bien, se pueden quedar fuera. Se resuelve permitiendo que toda cuenta entre como pasajero.
- La verificación de correo debe seguir funcionando sin elegir un rol.

**Verificación**
- Pruebas `pytest` nuevas: postularse con una cuenta de pasajero, aprobar y que el rol quede en `ambos`, fotos privadas, una cuenta de conductor entrando como pasajero.
- `tsc`.
- En `/app`: entrar como pasajero, como conductor y cambiar de modo, con Jairo iniciando la sesión.

---

## 2. Pedir una moto en 1 o 2 toques (P0)

**Qué cambia en el inicio del pasajero**
- **Chip «Estoy en: Parque Tecnológico ▾»**: es la zona del pasajero, se recuerda y se cambia de un toque.
- **Contador por zona:** «3 conductores cerca de ti · 5 en total». Solo cuenta a los conductores disponibles **y conectados** (F1).
- **Cuando hay 0:** «Ahora no hay conductores cerca. Te avisamos cuando se conecte uno», con un botón para «Programar». El aviso a los conductores ya existe (`demanda`).
- **Botón «Urgente»:** abre una hoja compacta con la ruta más frecuente del pasajero, o la última, desde su zona, y Li⁺ como pago. Se confirma y queda pedido: 2 toques.
- **Conductor favorito:** una tarjeta con su foto y su estado, con «Pedir a Ana» (2 toques). Se marca desde la reseña («Hacer favorito») o con una estrella en la tarjeta del conductor. Si el favorito no está disponible, la tarjeta lo dice y ofrece «Urgente».

**Backend**
- `DriverCardItem` agrega `zone` (que sale de `current_location_tag`) y calcula `is_available` como disponible **y** conectado por WebSocket (`manager.is_connected`) **o** visto hace menos de 3 minutos. Para eso hay una columna nueva, `last_seen_at`, que se actualiza con el ping del socket.
- `PUT /api/drivers/{id}/availability` acepta una `zone` opcional. El conductor elige su zona al ponerse disponible.
- `POST /api/rides/urgent` recibe la ruta y el método de pago y elige al conductor en este orden:
  1. el favorito, si está libre;
  2. uno de la misma zona;
  3. cualquiera disponible.
  Dentro de cada grupo, gana el que lleva más tiempo sin viaje.
- **Vencimiento de solicitudes (F2):** si el conductor no acepta en **60 s**, el pedido urgente pasa al siguiente conductor. Un pedido normal vence a los 3 minutos, se libera la retención y se avisa al pasajero. Se implementa con una tarea `asyncio` periódica, que funciona porque hay una sola instancia, y con un barrido al arrancar.
- `users.favorite_driver_id` y `PUT /api/users/me/favorite-driver`.
- **Lista de zonas:** Jairo debe confirmarla. Hoy las rutas usan UNC, Biblioteca, Parque Tecnológico, entre otras.

**Archivos afectados**
- Frontend: `PassengerHome.tsx`, `PassengerApp.tsx`, una hoja nueva `UrgentRideSheet.tsx`, `DriverHome.tsx` (el selector de zona), `ReviewModal.tsx` (favorito), `services/api.ts` y `types/index.ts`.
- Backend: `main.py` (rides y drivers), `drivers.py`, `models.py`, `seed.py`, `realtime.py` (`last_seen`) y `schemas.py`.

**Riesgos**
- La reasignación automática toca el corazón de los viajes. Se cubre con pruebas de que no haya doble aceptación (bloqueo de fila), de que se devuelva la retención y de que el estado del conductor sea correcto.
- Si el servidor se reinicia, las tareas en memoria se pierden; el barrido al arrancar lo compensa.

**Verificación**
- `pytest`: urgente sin conductores, con favorito, vencimiento y reasignación, y conductor desconectado que no aparece.
- Prueba en `/app` con 2 conductores reales: Urgente → acepta → completa.

---

## 3. Los iones (Li⁺) como pago principal (P0)

**Qué cambia**
- **Al pedir un viaje** (`RequestRideModal`), Li⁺ viene seleccionado y se muestra el saldo. Pago Móvil, Binance Pay, efectivo y pases pasan a un desplegable **«Más métodos de pago»**. Si el pasajero tiene pases y la ruta es interna, aparece una nota: «Tienes 3 pases · usar uno».
- **Si el saldo no alcanza:**
  - Ya no cambia solo a efectivo.
  - Muestra «Te faltan Li⁺ 0,75 · **Recargar lo que falta**», que abre la recarga con el monto ya puesto y el método preferido.
  - La recarga necesita la aprobación del administrador, así que el viaje no se paga al instante. Mientras tanto la app ofrece «Pagar este viaje en efectivo» dentro de «Más métodos».
- **Tienda Fe, donaciones y taller:** Li⁺ por defecto y Pago Móvil dentro de «Más métodos».
- **Billetera:** «Recargar» es la acción principal. Pago Móvil y Binance Pay se eligen dentro de la recarga, sin cambios.
- Se agregan los formatos `formatLi()` y `formatUsd()` (C3) y se aplican en estas pantallas.

**Archivos afectados**
- Frontend: `RequestRideModal.tsx`, `WalletActionSheet.tsx`, `FeStoreModal.tsx`, `WalletScreen.tsx`, `services/rates.ts` (los formatos) y `PassengerApp.tsx`, que ya conecta `onRecharge`.
- Backend: sin cambios de contrato. `payment_method` sigue usando `diamantes`.

**Riesgos**
- Un pasajero que antes pagaba en efectivo ahora encuentra efectivo un toque más lejos. Se aceptan este toque extra y este cambio.

**Verificación**
- `tsc`.
- En `/app`: una cuenta sin saldo pide un viaje → «Recargar lo que falta» abre con el monto correcto → la recarga queda pendiente.

---

## 4. Preparación del stand

### 4.1 Modo demo fiable (P0)

- **Cuentas:** una cuenta de pasajero demo y 2 conductores demo. Jairo las crea e inicia sesión; yo nunca escribo contraseñas.
- **Marca `is_demo`:** una columna nueva. Los conductores demo **solo los ven las cuentas demo**, para que los visitantes no les pidan viajes a los teléfonos del stand, y quedan fuera de las métricas.
- **Ruta y saldo:** la ruta demo es «Stand Innova → Parque Tecnológico» con tarifa normal. La cuenta demo recibe Li⁺ con «Acreditar iones» desde el panel.
- **Sin vencimiento:** los conductores demo no vencen por inactividad durante la demo y se mantienen conectados mientras la app esté abierta.
- **Archivos afectados:** `models.py`, `seed.py`, `main.py` (`list_drivers` y `urgent`) y el panel (marcar una cuenta como demo).

### 4.2 Plan B sin internet (P0, operativo)

1. **Primero, datos móviles:** un teléfono con datos comparte su conexión a los teléfonos del stand. No se depende de la Wi-Fi del evento.
2. **Sin internet en absoluto:**
   - Se pasa el video promocional y la presentación offline, que ya existen en `docs/ponencia/`.
   - En una laptop quedan capturas o una grabación de pantalla del flujo de 60 s.
3. **Para instalar:** el APK va en USB y en 2 teléfonos para pasarlo con Compartir con Nearby y no gastar datos. En iPhone se usa el QR a `/app`.
4. **Si se cae Railway:** se revisa `/health`, se redespliega con `railway up` y, mientras tanto, se muestra el video.

### 4.3 QR (P0)

- Se generan con `qrcode` de Python, que ya está instalado, en PNG y SVG listos para imprimir:
  - `docs/innova/qr_descargar.png`, que apunta a https://lithio-api-production.up.railway.app/descargar/
  - `docs/innova/qr_app.png`, que apunta a https://lithio-api-production.up.railway.app/app/
- Opcional: una hoja A4 con los dos QR y el logo.

### 4.4 Atender registros y recargas a escala (P0 y P1)

- **P0, en el panel:**
  - «◆» pasa a «Li⁺» (C1).
  - El monto se muestra **en Bs**, con la tasa del día de la recarga, junto a la referencia (C2).
  - Filtro por tipo: recargas, retiros y donaciones.
  - **Búsqueda por referencia o por los últimos 4 dígitos.**
  - Botón «Aprobar» que pasa a la siguiente tarjeta.
- **P1:** aprobar varias recargas a la vez (casillas y «Aprobar seleccionadas»), con un endpoint nuevo `POST /api/admin/wallet/bulk` que revisa cada movimiento por separado y devuelve los resultados.
- **Operativo:** una persona del equipo con el panel abierto en una laptop durante todo el evento. Las alertas del navegador ya existen (`startAlertPolling`).
- **Archivos afectados:** `lithio_dashboard/app.js`, `index.html`, `style.css` y `routers/wallet.py` (agregar `amount_bs` a `/admin/wallet/pending`).

### 4.5 Guion de demo de 60 segundos (borrador para que Jairo lo ajuste)

| Segundo | Qué se muestra | Qué se dice |
|---|---|---|
| 0–10 | El teléfono con el inicio del pasajero: contador de conductores y botón Urgente. | «LITHIO es el mototaxi de la UNC y el IVIC. Abres la app y ya ves cuántas motos hay cerca de ti.» |
| 10–25 | Toque en **Urgente** → Confirmar. Suena el teléfono del conductor demo. | «Dos toques y la moto más cercana ya recibió tu pedido.» |
| 25–40 | El conductor acepta → En camino. El pasajero ve el estado en vivo. | «El conductor está verificado: revisamos su moto en persona. Ves quién viene y en qué moto.» |
| 40–50 | Se completa el viaje → pago con Li⁺ → reseña y favorito. | «Pagas con Iones Li⁺, tu saldo en la app: 1 Li⁺ vale 1 USD a la tasa BCV. Y sumas Fe, que son puntos para premios.» |
| 50–60 | Se muestra el QR. | «Escanea, regístrate con Google y tu primer viaje ya está a dos toques.» |

> El guion no promete cifras de usuarios ni de viajes. Si se agrega alguna, debe venir de Jairo.

### 4.6 Lista de chequeo para cada día

**La noche anterior**
- [ ] Respaldo: `scripts/respaldar_nube.ps1`. Confirmar que el archivo `.sql` exista y diga «dump complete».
- [ ] `/health` responde 200 y `/api/rates/bcv` muestra `is_current: true`.
- [ ] Probar el último OTA en los teléfonos del stand.
- [ ] Teléfonos del stand: batería al 100 %, power bank y cables.
- [ ] Cuentas demo con sesión abierta y saldo de Li⁺ suficiente.
- [ ] Los 2 conductores demo tienen token de notificaciones: ver el panel y la prueba E11.

**Al abrir el stand**
- [ ] Hotspot con datos encendido y teléfonos conectados.
- [ ] Prueba completa del guion una vez.
- [ ] Panel de administración abierto en la laptop con las alertas encendidas.
- [ ] QR impresos y visibles; USB con el APK; video offline listo.

**Cada 2 horas**
- [ ] Revisar las recargas pendientes en el panel. Meta: aprobarlas en menos de 10 min.
- [ ] Revisar `railway logs` por errores 5xx.

**Al cerrar**
- [ ] Respaldo.
- [ ] Anotar cuántos se registraron (lo dice el panel) y qué preguntó la gente.

---

## 5. Otros hallazgos

| # | Cambio | Archivos | Riesgo | Verificación | Prioridad |
|---|---|---|---|---|---|
| O1 | **Respaldos:** uno antes del evento y otro al cierre de cada día (con el script actual). Evaluar respaldos automáticos según el plan de Railway. | `scripts/respaldar_nube.ps1` | Bajo | Que exista el `.sql` | P0 |
| O2 | **APK fuera de Railway (decisión de Jairo):** a) un repositorio público `lithio-descarga` en GitHub Releases, que es gratis y usa CDN; b) Cloudflare R2. `/descargar` y `apk.json` apuntarían allí, y Railway quedaría como respaldo. **En el stand se promueve `/app`**, que pesa unos 5 MB. | `lithio_descarga/index.html`, `scripts/actualizar_descarga.ps1`, `main.py` (`APK_NAME`) | Que el enlace cambie. Se mitiga con una redirección. | Descargar desde un teléfono | P0 |
| O3 | **Pool y event loop:** `pool_size=10`, `max_overflow=20` y `pool_timeout=10`. Pasar el trabajo de base de los endpoints `async` a `run_in_threadpool`, empezando por rides y wallet. | `database.py`, `main.py`, `routers/wallet.py` | Medio: toca muchos endpoints | `pytest` y una prueba de carga local con 200 pedidos concurrentes | P1 |
| O4 | **Caché negativa de la tasa BCV:** si la fuente falla, no reintentar por 5 minutos y servir la última tasa con `is_current: false`. | `routers/rates.py` | Bajo | Prueba con la fuente simulada caída | P1 |
| O5 | **Recuperación de cuenta:** limitar por correo además de por IP, para que el stand no agote el cupo. | `routers/recovery.py` | Bajo | `pytest` | P1 |
| O6 | **Firebase:** revisar en la consola la cuota de correos de verificación y el límite de creación de cuentas por IP. En la app, poner **«Continuar con Google»** primero en el registro. | `PassengerSignUp.tsx` y la consola de Firebase (Jairo) | Bajo | Revisión visual | P0 (revisar) |
| O7 | **Formatos de moneda únicos** (C3) y `PressableScale` en el modal de pedido (C4). | Unos 10 archivos de la app | Bajo | `tsc` y revisión visual | P1 |
| O8 | **Panel:** una insignia «sin notificaciones» en los conductores sin token. | `app.js` y `/admin/drivers` | Bajo | Revisión visual | P1 |
| O9 | Caché `immutable` para los archivos con hash de `/app/_expo/static`. | `main.py` (`_FreshWebApp`) | Bajo | `curl -I` | P2 |
| O10 | Limpiar los docstrings con «diamantes» (C5). | `wallet.py`, `fe_store.py` | Ninguno | — | P2 |

---

## 6. Orden de implementación propuesto

Después de cada bloque se corren `tsc` y `pytest`, se hace commit y se publica: OTA → web → Railway.

1. **Bloque A (P0, infraestructura y operación):** respaldo (O1), F1 (conductores conectados), F2 (vencimiento), panel con Li⁺, Bs y búsqueda (C1, C2, 4.4) y QR (4.3).
2. **Bloque B (P0, entrada estilo Instagram):** sección 1.
3. **Bloque C (P0, pedido en 2 toques):** sección 2, con zonas, Urgente y favorito.
4. **Bloque D (P0, iones primero):** sección 3.
5. **Bloque E (P0, demo):** `is_demo` y la ruta demo (4.1).
6. **Bloque F (P1):** O3, O4, O5, O7, O8 y la aprobación de varias recargas a la vez.

Quedan 2 días y medio antes del 3 de diciembre. Si no da tiempo para todo, el orden ya marca qué se corta: primero se recortan el Bloque F y las fotos de la postulación; la cita se puede agendar por el panel.

---

## 7. Decisiones de Jairo (30/11)

1. **Railway:** Jairo pasa al plan Hobby (USD 5 al mes, que incluyen USD 5 de consumo). **El APK se queda en Railway.** La salida cuesta USD 0,05/GB según la página de precios de Railway: cada descarga de 89 MB cuesta unos USD 0,0045, así que 1.000 descargas son unos USD 4,50. Hay que poner una alerta de consumo en Railway (Usage → límite) y en el stand promover `/app`. GitHub Releases queda como plan P2 si las descargas crecen mucho.
2. **Vencimientos aprobados:** 60 s por conductor en Urgente y 3 minutos en un pedido normal.
3. **Zonas:** una tabla `zones` que se edita desde el panel. Se inicia con esta lista:
   - **Lista de Jairo:** UNC, Canchas de la UNC, Biblioteca Marcel Roche, Comedor del IVIC, Parque Tecnológico, Biomateriales y Canchas del IVIC.
   - **Centros que nombra ivic.gob.ve** (por confirmar si sirven como parada): Centro de Química, Centro de Ecología, Centro de Medicina Experimental, Centro de Medicina Regenerativa, Centro de Ingeniería de Materiales y Nanotecnología, Centro de Estudio de la Ciencia, Centro de Biotecnología Agrícola, Centro de Estudios Especializados en Química Medicinal, Departamento de Matemática, Centro Tecnológico y Postgrado (CEA).
   - **Sin fuente oficial** (Jairo confirma): Entrada del IVIC (Panamericana, km 11).
   - Jairo desactiva desde el panel las que no use y agrega las que falten. Las zonas solo sirven para contar quién está cerca; las tarifas siguen saliendo de las rutas.
4. **Postulación en dos etapas** (ver sección 1).
5. **Cuentas demo:** se explican en el punto 4.1.
