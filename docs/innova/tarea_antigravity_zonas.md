# Tarea para Antigravity: zonas del campus en el panel (Bloque C)

El backend ya está hecho y probado. **Solo puedes editar estos 3 archivos:**
- `lithio_dashboard/app.js`
- `lithio_dashboard/index.html`
- `lithio_dashboard/style.css`

**Reglas**
- No toques ningún otro archivo: Claude edita `lithio_mobile/` y `lithio_backend/`.
- No hagas commit ni cambies de rama.
- Todos los textos en español. Respeta el estilo actual del panel.
- Los botones de cada fila tienen el mismo tamaño y están centrados.

## Qué es una zona

Las zonas son las paradas del campus que la app muestra en «Estoy en: Parque Tecnológico ▾». Solo sirven para contar qué conductores están cerca y para que el botón **Urgente** prefiera a un conductor de la misma zona. **Las tarifas siguen saliendo de las rutas.** El servidor ya sembró 18 zonas (UNC, Canchas de la UNC, Biblioteca Marcel Roche, Comedor del IVIC, Parque Tecnológico, Biomateriales, Canchas del IVIC, Entrada del IVIC y los centros del IVIC). Jairo desactiva las que no use y agrega las que falten.

## Contrato de la API (ya existe, todo con el token de administrador)

Usa `requestAdmin(...)`, igual que en la sección de rutas (`renderRoutes`, cerca de la línea 592 de `app.js`).

- `GET /api/admin/zones` → `[{ id, name, active, sort_order }]`: todas, también las inactivas, ordenadas.
- `POST /api/admin/zones` con `{ name, active?, sort_order? }` → 201. Si el nombre ya existe (sin importar mayúsculas), responde 409.
- `PUT /api/admin/zones/{id}` con cualquiera de `{ name, active, sort_order }` → la zona actualizada.
- `DELETE /api/admin/zones/{id}` → `{ message }`.
- La app pública usa `GET /api/zones`, que solo devuelve las activas.

## Qué hacer

Agrega una sección **«Zonas del campus»** junto a la de rutas:

1. Una lista con una fila por zona: el nombre, un interruptor **Activa/Inactiva** (PUT `active`), las flechas **↑ ↓** para cambiar el orden (PUT `sort_order`, intercambiando con la vecina) y los botones **Editar** y **Eliminar**.
2. Un formulario corto **«Nueva zona»** con el nombre (de 2 a 80 caracteres).
3. Las zonas inactivas se ven atenuadas y llevan la etiqueta «Oculta en la app».
4. Antes de eliminar, pide confirmación y sugiere desactivar la zona en su lugar, porque los conductores pueden tenerla guardada.
5. Muestra el error del servidor (`detail`) si responde 409 o 400.

Al terminar, avísale a Jairo para que Claude lo revise, haga commit y publique.
