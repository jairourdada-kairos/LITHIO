# LITHIO: auditoría antes de Innova (1/12/2026)

Revisión de producto, diseño, código, seguridad, operación y presentación, a dos días del stand.
Rama `fase-1/backend-seguridad`, commits `8147293` y `06e14b9`.

## 1. Qué cambió en estas dos rondas

**Errores que se veían en la demo**
- «Mi viaje» no se desplazaba: en teléfonos pequeños, los botones de cancelar y calificar quedaban fuera de la pantalla.
- Al cancelar un viaje pagado con Li⁺, el aviso decía «diamantes».
- El conductor veía el pago con pase como `pase`, sin traducir.
- El aviso de nueva solicitud mostraba los nombres crudos de los lugares (`BIBLIOTECA`).

**Diseño (sin cambiar la estructura)**
- Viaje activo:
  - Encabezado con ícono en vez de emoji.
  - La barra de progreso nombra cada paso (Pedido, Aceptado, En camino, A bordo, Llegada) y resalta el actual.
  - Ruta en línea de tiempo con la tarifa en grande.
  - Iniciales del conductor (o del pasajero) en un círculo junto a su nombre.
  - Todos los botones con el mismo alto y textos cortos.
- Inicio del pasajero: rutas sugeridas en tarjetas con la tarifa en una píldora, y saldos como casillas de la tabla periódica (Li 3 y Fe 26).
- Solicitud del conductor: «Aceptar» y «Rechazar» del mismo ancho, y la barra de 25 s baja de forma continua.

**Movimiento y tacto** (Reanimated y expo-haptics, que ya estaban instalados; sin módulos nativos nuevos)
- Fundido al cambiar el estado del viaje, la ruta o el pago.
- Entradas escalonadas en el inicio del conductor.
- Los botones se encogen un poco al tocarlos.
- Vibración al elegir, al pedir la moto (distinta si falla) y al cambiar el estado del viaje.

**Pendientes del plan**
- O6: «Continuar con Google» aparece primero en el registro.
- O9: la web guarda sus archivos con hash un año (`immutable`); la página se revisa siempre.

**Verificación:** `tsc` sin errores, 288 pruebas de pytest y revisión visual en el navegador. Publicado por OTA (preview), en la web y en Railway.

## 2. Auditoría

Prioridad: **P0** antes del 3/12 · **P1** durante la feria · **P2** después.

### Producto y demo
| # | Hallazgo | Prioridad |
|---|---|---|
| A1 | La demo depende de que haya **un conductor real conectado**. Sin él, Urgente no tiene a quién pedir. Dejen un segundo teléfono con una cuenta de conductor en línea durante todo el stand. | P0 |
| A2 | La cuenta de la demo necesita **saldo Li⁺** para mostrar el pago en 2 toques; con saldo 0 aparece la tarjeta de recarga. | P0 |
| A3 | Hay que probar «Cambiar a modo pasajero» en la web después del arreglo de sesión (`af9c518`). El 30/11 mostraba «No se pudieron cargar los datos». | P0 |
| A4 | Hace falta un plan B sin red: la presentación sin conexión (`LITHIO_Presentacion_sin_conexion.zip`) y los videos descargados en la laptop. | P0 |
| A5 | Los avisos de WhatsApp siguen en modo prueba hasta que Meta apruebe la plantilla `nueva_solicitud`. Solo llegan a números registrados. | P1 |
| A6 | Facebook Login está en modo desarrollo: solo entran cuentas con rol. En el stand, ofrezcan Google o correo. | P1 |

### Registro y cuentas
| # | Hallazgo | Prioridad |
|---|---|---|
| B1 | Firebase limita la creación de cuentas por IP, y en el stand todos comparten la Wi-Fi. Revisen las cuotas en la consola de Firebase (Authentication → Settings) y pidan a los visitantes registrarse con Google. | P0 |
| B2 | El registro pide muchos campos (cédula, carrera, teléfono). Para la feria se podría pedir solo lo mínimo y completar el perfil después. | P2 |

### Diseño
| # | Hallazgo | Prioridad |
|---|---|---|
| C1 | Quedan emojis en algunos textos (avisos de Pago Móvil, alertas). Conviene cambiarlos por íconos de la app para que se vean iguales en todos los teléfonos. | P2 |
| C2 | La reseña (`ReviewModal`), los datos de identidad del registro y el paso de Pago Móvil aún usan botones `TouchableOpacity`, sin la respuesta al toque del resto. | P2 |
| C3 | Hay que probar el modo claro en las pantallas nuevas: los tintes y brillos se pensaron primero para el oscuro. | P1 |
| C4 | Hay que probar las animaciones en el Android más modesto que tengan, con la versión instalada y no en Expo Go. | P1 |

### Código y rendimiento
| # | Hallazgo | Prioridad |
|---|---|---|
| D1 | `PassengerApp.tsx` (791 líneas), `PassengerHome.tsx` y `TripRequestScreen.tsx` (1008 cada una) son muy grandes. Dividirlas reduce errores al cambiar cosas. | P2 |
| D2 | `CountUp` vuelve a dibujar el texto unas 30 veces por segundo durante casi 1 s. Es aceptable, pero podría animarse en el hilo de la interfaz. | P2 |
| D3 | Expo avisa de 12 paquetes con versiones más nuevas (`expo 58.1`). No actualicen antes de la feria, porque obliga a un APK nuevo. | P2 |
| D4 | La app no tiene pruebas automáticas; el servidor sí (288). Agreguen al menos una prueba de la elección de ruta urgente (`urgentRouteOptions`). | P2 |

### Seguridad y legal
| # | Hallazgo | Prioridad |
|---|---|---|
| E1 | La política de privacidad sigue fechada el 29/10 aunque el texto cambió el 11 y el 16/11. Actualizar la fecha obliga a que todos vuelvan a aceptarla; lo decide Jairo. | P1 |
| E2 | La dirección del servidor solo se acepta por https y en dominios de confianza, y los mapas de código fuente no se publican. Está bien. | — |
| E3 | No se publicó ningún secreto en estas rondas. Sigan dejando las claves en EAS y Railway, nunca en el repositorio. | — |

### Operación
| # | Hallazgo | Prioridad |
|---|---|---|
| F1 | Hay un solo servicio en Railway y no hay alertas si se cae. Tengan abierto `/health` (de tipo GET) en una pestaña durante el stand. | P1 |
| F2 | El enlace de Expo para el APK vence a los 14 días; el APK se sirve desde el disco de Railway. Confirmen que `/descargar/LITHIO.apk` sigue bajando el 3/12. | P0 |

## 3. Visión: qué haría LITHIO más grande después de Innova
1. **Seguimiento en vivo sin mapas:** usar las zonas para mostrar «Ana está en Biblioteca → llega en 3 min».
2. **Convenios con la UNC y el IVIC:** viajes pagados por el instituto para su personal, con factura mensual.
3. **Combos para grupos:** un saldo compartido por laboratorio o curso.
4. **Panel de impacto:** viajes hechos, horas ahorradas y donaciones del Fondo Solidario, públicos en `/descargar`. Sirve para conseguir patrocinadores.
5. **Calificación del conductor visible en la solicitud urgente**, para dar más confianza en el primer viaje.
