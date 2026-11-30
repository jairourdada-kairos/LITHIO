# Tarea para Antigravity: Bloque D, iones (Li⁺) primero

Lee antes la sección 3 de `docs/innova/PLAN_INNOVA.md`. Proyecto Expo SDK 58 en `lithio_mobile/`.

**Solo puedes editar estos archivos:**
- `lithio_mobile/src/services/rates.ts`
- `lithio_mobile/src/components/RequestRideModal.tsx`
- `lithio_mobile/src/components/WalletActionSheet.tsx`
- `lithio_mobile/src/components/FeStoreModal.tsx`
- `lithio_mobile/src/screens/shared/WalletScreen.tsx`
- `lithio_mobile/src/shells/PassengerApp.tsx`

**Reglas**
- No hagas commit, no cambies de rama, no instales paquetes ni módulos nativos.
- No renombres rutas ni el valor `'diamantes'` (es el contrato del backend: `payment_method` sigue siendo `diamantes`).
- Estilos solo dentro de `themed(() => ({...}))` con `theme.colors.*`. Mantén el estilo visual actual y hazlo más rico, nunca más plano.
- Botones del mismo tamaño, centrados y simétricos.
- Textos en español; los iones se escriben «Li⁺».
- Al terminar corre `npx tsc --noEmit` dentro de `lithio_mobile` y deja 0 errores.

## Estado (Claude ya avanzó una parte)
- `services/rates.ts`: **hecho** (`formatLi` y `formatUsd` ya existen). No lo cambies.
- `RequestRideModal.tsx`: **la lógica está hecha** (estados `moreOpen`, `belowMin`, `shortfall`, `liSelected`, `needsRecharge`, `pick()`, `handleConfirm()` con recarga del faltante, `onRecharge(method, amount?)`, botón cerrar con `PressableScale`). Falta **solo el JSX** desde el comentario `{/* Métodos de pago` hasta el botón de confirmar: todavía usa `diamondBlock` (ya no existe) y `TouchableOpacity` (ya no se importa). Reescribe esa parte según la sección 2 de abajo, usando esas variables. Tampoco hay ya opción `'diamantes'` en `PAYMENT_OPTIONS`: la tarjeta Li⁺ va aparte.

## 1. `services/rates.ts`: formatos únicos
Agrega y exporta:
- `formatLi(amount: number): string` → `"Li⁺ 12,50"` (es-VE, 2 decimales, coma decimal, punto de miles). Reutiliza un `Intl.NumberFormat('es-VE', {min 2, max 2})`.
- `formatUsd(amount: number): string` → `"$12,50"`, mismo formato numérico.
Úsalos en todas las pantallas de esta tarea en lugar de `` `Li⁺ ${x.toFixed(2)}` `` y `` `$${x.toFixed(2)}` ``.

## 2. `RequestRideModal.tsx`
- Al abrir, **Li⁺ viene elegido** siempre (borra la propuesta automática que elegía pase o efectivo, y borra el `useEffect` que cambiaba solo a efectivo cuando `diamondBlock`).
- Arriba, una tarjeta grande de Li⁺ seleccionada que muestra el saldo con `formatLi(diamonds)` y el costo del viaje.
- Debajo, un botón desplegable **«Más métodos de pago ▾»** (cerrado por defecto) que muestra la rejilla actual con Efectivo, Pago Móvil, Binance Pay y, si `canUsePass`, el pase. Si el usuario elige uno de ellos, el desplegable queda abierto y la tarjeta Li⁺ se ve sin seleccionar.
- Si `canUsePass` (ruta interna y pases > 0), bajo la tarjeta Li⁺ aparece una nota tocable: **«Tienes N pases · usar uno»** que elige `'pase'`.
- **Saldo insuficiente** (`diamonds !== null && diamonds < finalFare` y `finalFare >= MIN_DIAMOND_PAYMENT`): ya no cambia a efectivo. En la tarjeta Li⁺ muestra **«Te faltan Li⁺ X · Recargar lo que falta»** (X = `finalFare - diamonds`, redondeado hacia arriba a 2 decimales, con `formatLi`). El botón principal pasa a decir **«Recargar lo que falta»** y llama `onRecharge?.('pago_movil', faltante)`. Bajo el aviso, un texto corto: «La recarga la aprueba el administrador. Mientras tanto puedes pagar en efectivo en Más métodos».
- Si la tarifa es menor que `MIN_DIAMOND_PAYMENT`, la tarjeta Li⁺ queda deshabilitada con el aviso y el desplegable se abre solo.
- Cambia la firma: `onRecharge?: (method: TopupMethod, amount?: number) => void`. Binance Pay sigue llamando `onRecharge('binance_pay')`.
- Usa `PressableScale` (`../components/brand/PressableScale`, `variant="glass"` para opciones y `variant="solid"` para el botón principal) en lugar de `TouchableOpacity` en todo el modal.
- Usa `formatLi`/`formatUsd` en totales, cupones y avisos.

## 3. Recarga con monto ya puesto
- `PassengerApp.tsx`: `openRecharge(method = 'pago_movil', amount?: number)` guarda `{ method, amount, nonce }` en el estado `recharge`. Los que hoy llaman `openRecharge` (incluido `UrgentRideSheet` con `onRecharge={openRecharge}`) siguen funcionando.
- `WalletScreen.tsx`: el prop `recharge` acepta `amount?: number`; guárdalo y pásalo a `WalletActionSheet` como `initialAmount`. Al cerrar la hoja, límpialo.
- `WalletActionSheet.tsx`: nuevo prop `initialAmount?: number`. En el `useEffect` que reinicia el formulario, si la acción es `'recargar'` y hay `initialAmount > 0`, pon `setAmount(initialAmount.toFixed(2))`.
- **Donaciones** en `WalletActionSheet`: Li⁺ viene elegido; «Por Pago Móvil» pasa a un desplegable «Más métodos de pago».
- **Taller** (canjes con costo en Li⁺): usa `formatLi`.

## 4. `FeStoreModal.tsx`
- Donde se elige cómo pagar (si hay elección entre iones y Pago Móvil): Li⁺ por defecto y Pago Móvil dentro de «Más métodos de pago». Montos con `formatLi`.

## 5. `WalletScreen.tsx`
- «Recargar» es la acción principal: sácalo de la fila de 3 acciones y ponlo como botón ancho `PressableScale variant="solid"` (color primario, ícono + «Recargar Li⁺») encima de las otras acciones, que quedan del mismo tamaño entre sí.
- Montos con `formatLi`.

## Al terminar
Escribe en el chat la lista de archivos tocados y el resultado de `npx tsc --noEmit`. Claude revisa, hace commit y publica.
