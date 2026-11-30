# Tarea para Antigravity: recordatorio de recarga y nuevo saludo (pasajero)

Idea de producto: el pasajero **siempre tiene saldo Li⁺** y pide la moto en 2 toques, sin tener que ir al banco ni a Binance en el momento del viaje. Eso es «ahorrarnos pasos».

**Solo puedes editar o crear estos archivos:**
- `lithio_mobile/src/components/RechargeReminderSheet.tsx` (nuevo)
- `lithio_mobile/src/screens/passenger/PassengerHome.tsx`
- `lithio_mobile/src/shells/PassengerApp.tsx`

**Reglas**
- No hagas commit, no cambies de rama, no instales paquetes ni módulos nativos.
- Estilos solo con `themed(() => ({...}))` y `theme.colors.*`. Mantén el estilo actual (cristal, órbitas del átomo, `Sheen`, `Reveal`/`enter()`, `PressableScale`) y hazlo **más rico, nunca más plano**.
- Botones del mismo tamaño, centrados y simétricos. Textos en español; los iones se escriben «Li⁺». Montos con `formatLi()`, y los bolívares con `formatBs()` y `useBcvRate()` de `services/rates.ts`.
- Al terminar, corre `npx tsc --noEmit` en `lithio_mobile` y deja 0 errores.

## 1. Nuevo saludo en `PassengerHome.tsx`
Hoy se muestra «Buenas tardes,» / «Jairo» y, dentro de la tarjeta, «¿A dónde vas hoy?». Cámbialo así:
- Arriba (donde hoy están `hello` y `name`): una línea pequeña y apagada con `greeting()` sin la coma final (por ejemplo «Buenas tardes») y, debajo, un título grande (unos 28 px, en negrita): **«¿A dónde vamos hoy, <Nombre>?»**, con el nombre en `theme.colors.primary`. Usa un `<Text>` anidado para el nombre. Puede ocupar 2 líneas.
- Dentro de la tarjeta, `heroTitle` deja de repetir la pregunta y pasa a ser una etiqueta corta: «Elige tu ruta».

## 2. Tarjeta fija de recarga en `PassengerHome.tsx`
- Nuevo prop `onRecharge?: (amount?: number) => void`.
- Cuando `summary` ya cargó y `diamonds < 1` (no alcanza para un viaje interno típico), muestra justo debajo del saludo y antes de la tarjeta de ruta una tarjeta de cristal teñida con `theme.colors.diamond` y un `Sheen`. Lleva:
  - a la izquierda, una insignia redonda «Li⁺»;
  - el título «Ten tu saldo listo»;
  - el subtítulo «Tu saldo: Li⁺ 0,00 · recarga una vez y pide tu moto en 2 toques»;
  - a la derecha, un botón `PressableScale variant="solid"` que dice **«Recargar»** y llama `onRecharge()`.
- Si hay un viaje activo, la tarjeta no se muestra.

## 3. Ventanilla de recordatorio: `components/RechargeReminderSheet.tsx` (nuevo)
Es una hoja inferior en un `Modal` transparente con `animationType="slide"`, como `ZonePickerSheet`. Props: `visible`, `balance: number`, `onClose()`, `onRecharge(amount: number)`.

Contenido:
- Arriba, una ilustración ligera con las órbitas del átomo en `theme.colors.diamond`, el título **«Viaja sin pasar por el banco»** y el texto: «Con saldo Li⁺ pides tu moto en 2 toques y pagas al instante. Recarga una vez por Pago Móvil o Binance Pay y olvídate de transferir en cada viaje.»
- Tres pasos cortos numerados, en fila y del mismo tamaño: «Recarga» → «Pide en 2 toques» → «Pagas solo».
- Tres montos rápidos del mismo tamaño en una fila: **Li⁺ 3**, **Li⁺ 5** (marcado como «Recomendado») y **Li⁺ 10**. Debajo de cada uno, su equivalente en Bs con `formatBs` si ya hay tasa. Elegir uno lo selecciona (5 viene elegido).
- Dos botones simétricos en la misma fila, mismo ancho: «Más tarde» (`variant="glass"`) y **«Recargar Li⁺ 5»** (`variant="solid"`, con el monto elegido). El botón principal llama `onRecharge(monto)`.
- Una línea pequeña al pie: «1 Li⁺ = 1 USD · La recarga la aprueba el administrador.»

## 4. Cuándo se muestra la ventanilla (`PassengerApp.tsx`)
- Solo a pasajeros, cuando `summary` ya cargó y `summary.diamonds < 1`.
- Como máximo **una vez al día** por usuario: clave de AsyncStorage `lithio.recordatorioRecarga.${user.id}`, guardando la fecha `YYYY-MM-DD`.
- No se muestra:
  - mientras `tutorialVisible` está abierto o `tutorialChecked` todavía es falso;
  - si hay un viaje activo;
  - si hay otra hoja abierta (`overlay`, `pending`, `urgent`, `zonePickerVisible`);
  - en la misma sesión en que se mostró el aviso de bono de bienvenida. Puedes usar un `useRef` que el aviso de bienvenida marque.
- Muéstrala unos 1,5 s después de que se cumplan las condiciones, para no aparecer encima de la carga.
- `onRecharge(monto)` cierra la hoja y llama `openRecharge('pago_movil', monto)`. Esa función ya acepta un monto desde el Bloque D.
- Pasa `onRecharge={(amount) => openRecharge('pago_movil', amount)}` a `PassengerHome`.
- Agrega la hoja al manejo del botón Atrás de Android, igual que las otras hojas.

## Al terminar
Escribe en el chat los archivos tocados y la salida de `tsc`. Claude revisa, hace commit y publica.
