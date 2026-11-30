# Tarea para Antigravity: panel de administración, postulación de conductores en 2 etapas

El backend ya está hecho y probado. **Solo puedes editar estos 3 archivos:**
- `lithio_dashboard/app.js`
- `lithio_dashboard/index.html`
- `lithio_dashboard/style.css`

**Reglas**
- No toques ningún otro archivo, porque Claude está editando `lithio_mobile/` y `lithio_backend/` al mismo tiempo.
- No hagas commit ni cambies de rama.
- Todos los textos van en español; los iones se escriben «Li⁺».
- Los botones de cada tarjeta deben tener el mismo tamaño y estar centrados. Respeta el estilo visual actual.

## El nuevo flujo

```
solicitud → formulario → pendiente → en_revision → inspeccion → aprobado   (o rechazado)
```

1. `solicitud`: un pasajero pidió ser conductor con su misma cuenta. El admin la revisa y la pasa a `formulario`, o la rechaza.
2. `formulario`: el conductor está llenando el formulario completo en la app. El admin espera.
3. `pendiente`: el conductor ya envió el formulario, con 3 fotos de la moto y una **cita tentativa**. Desde aquí sigue el flujo que ya existe.

## Contrato de la API (ya existe)

- `GET /api/admin/driver-applications` devuelve cada postulación con estos campos nuevos:
  - `status`: puede ser también `"solicitud"` o `"formulario"`.
  - `request`: `{ has_own_moto: bool, has_license: bool, moto_brand_model: string, note: string|null }`, o `null` en los registros viejos.
  - `photos`: una lista con los lados que tienen foto, de entre `"frente"`, `"lado"` y `"placa"`.
  - `inspection_proposed`: la cita tentativa que propuso el conductor (string o null).
  - `inspection_date`: la cita confirmada (ya existía).
  - `steps`: ahora son 6 pasos.
- `GET /api/admin/driver-applications/{user_id}/photos/{slot}` devuelve la foto privada. Necesita el token: usa el helper `loadPrivateImages(container, selector, pathFor)` que ya está en `app.js`, como hacen los comprobantes.
- `PUT /api/admin/driver-applications/{user_id}` recibe `{ status, notes?, inspection_date? }`.

## Qué hacer en `app.js`

1. **`STATUS_LABEL`** (línea ~20): agrega `solicitud: 'Quiere ser conductor'` y `formulario: 'Llenando formulario'`.
2. **`NEXT_STEP`** (línea ~29):
   - agrega `solicitud: { status: 'formulario', label: 'Habilitar formulario' }`;
   - no agregues ningún paso para `formulario`, porque ahí se espera al conductor.
   - Revisa cómo se usa `NEXT_STEP` en `app-advance` (línea ~774). Al pasar de `en_revision` a `inspeccion`, ya se pide la fecha con `prompt`: usa `app.inspection_proposed` como valor por defecto de ese `prompt`.
3. **Tarjeta de la postulación** (`renderApprovals`, línea ~420):
   - **Si es `solicitud`:** muestra las respuestas de `request`: «Moto propia: Sí/No», «Licencia vigente: Sí/No», la moto y la nota.
   - **Si es `formulario`:** muestra el texto «Esperando que complete su formulario en la app» y deja solo el botón «Rechazar».
   - **Desde `pendiente`:**
     - muestra las fotos en una fila de 3 miniaturas (`<img class="evidence-img moto-photo" data-user="..." data-slot="...">`) y cárgalas con `loadPrivateImages(applicationsList, '.moto-photo', img => `/admin/driver-applications/${img.dataset.user}/photos/${img.dataset.slot}`)` después de pintar la lista. Fíjate en el nombre real de la variable de la lista de postulaciones en `app.js`.
     - muestra «Cita propuesta: …» cuando haya `inspection_proposed`, y «Cita confirmada: …» cuando haya `inspection_date`.
4. **Notificaciones del panel** (`describeNew`, línea ~343): para `solicitud`, el título es «Quiere ser conductor» y no uses `app.moto.brand_model` si viene vacío.

## En `style.css`

- `.moto-photos`: una fila flexible de 3 miniaturas del mismo tamaño (unos 96 px, con `object-fit: cover` y bordes redondeados como `.evidence-img`).

## Cómo verificar

- `node --check lithio_dashboard/app.js` no da errores.
- Abre `lithio_dashboard/index.html` y revisa que no haya errores de sintaxis. El panel real necesita sesión de administrador; no inicies sesión.
- Al terminar, escribe un resumen de 5 líneas con lo que cambiaste.
