# LITHIO: auditoría científica antes de Innova (1/12/2026)

Objetivo: que ningún químico, físico, ingeniero o programador encuentre un dato falso en la app, la presentación o la Reacción del día.
Se revisó cada afirmación científica y se contrastó con fuentes reconocidas (NASA, NOAA, NIST, IUPAC, OMS, Departamento de Energía de EE. UU., UNC e IVIC).

## 1. Errores corregidos

| # | Dónde | Qué decía | Por qué estaba mal | Ahora |
|---|---|---|---|---|
| 1 | Nivel en la app (`utils/elements.ts`, `shells`) | Repartía los electrones por capa 2, 8, 8, 18. El **hierro (Fe)** salía como 2-8-8-8. | Desde el escandio, los electrones 3d pertenecen a la capa 3. El hierro es **2-8-14-2**. | Las capas se calculan desde los orbitales: Fe 2-8-14-2, Zn 2-8-18-2, Kr 2-8-18-8. |
| 2 | Configuración electrónica | El cromo salía como 4s² 3d⁴ y el **cobre** (nivel del viaje gratis) como 4s² 3d⁹. | Son excepciones conocidas a la regla de Madelung. | Cr: 4s¹ 3d⁵. Cu: 4s¹ 3d¹⁰. |
| 3 | Oceanología: mareas | «La Luna pesa más que el Sol en las mareas». | El Sol atrae más a la Tierra. Lo que importa es la diferencia de atracción, que decrece con el cubo de la distancia. | El efecto de marea de la Luna es cerca del doble que el del Sol (NASA, NOAA). |
| 4 | Oceanología: salinidad | «35 gramos de sal por litro». | La salinidad se mide por masa de agua. | 35 g de sales por kilogramo. |
| 5 | Ciencia: tercera ley de Newton | «Por eso el casco y la postura importan al frenar». | Salir despedido al frenar se debe a la inercia (primera ley), no a la tercera. | Ejemplo correcto: al caminar empujas el suelo y el suelo te empuja. |
| 6 | Matemáticas: 2¹⁰ | «Un kilobyte se cuenta como 1.024 bytes». | En el SI, 1 kB = 1.000 B. 1.024 B es un kibibyte (KiB), según IEC. | Se explican ambas unidades. |
| 7 | Energía: energía solar | «En una hora llega más de lo que la humanidad usa en un año». | Está al límite con el consumo actual. El DOE usa «hora y media». | «Cerca de hora y media» (DOE). |
| 8 | Filosofía: maestro de Bolívar | Daba Andrés Bello como respuesta incorrecta. | **Bello también le dio clases a Bolívar**, así que la pregunta tenía dos respuestas válidas. | La opción incorrecta ahora es José Antonio Páez. |
| 9 | UNC: duración de las carreras | «4 años, 180 a 191 unidades de crédito». | No se encontró una fuente pública que lo confirme. | Pregunta verificable: la sede está dentro del IVIC, en Altos de Pipe (Gaceta de la UNC). |
| 10 | Ciencia: hidrógeno | «74 % de la materia normal». | Es el 74 % de la **masa**. Por número de átomos es cerca del 92 %. | «74 % de la masa». |
| 11 | IA: LLM | «Predice la siguiente palabra». | Los LLM predicen tokens, que son fragmentos de texto. | «El siguiente fragmento de texto (token)». |
| 12 | Salud: ejercicio | «Caminar 30 minutos libera endorfinas». | La evidencia sobre las endorfinas es débil. | Recomendación de la OMS: 150 minutos semanales. |
| 13 | Ciencia de datos: mediana | «No la afectan los valores extremos». | Es robusta, pero no inmune a ellos. | «Casi no la mueven». |
| 14 | Ciencia: luz del Sol | «8 minutos». | Es aproximado. | «8 minutos y 20 segundos». |

## 2. Verificado y correcto

- **Átomo del logo:** 3 protones, 4 neutrones (⁷Li, el isótopo más abundante, ~92 %) y configuración 1s² 2s¹. El electrón de valencia es el que el litio cede para formar Li⁺, así que la metáfora del «electrón que sale de viaje» es químicamente correcta.
- **Li⁺:** un ion litio es el átomo sin su electrón de valencia y tiene 2 electrones.
- **Tabla de niveles H → Kr (Z 1–36):** los nombres en español y los símbolos son correctos. La insignia de gas noble está en Ne (Z 10).
- **Casillas nuevas:**
  - Li: Z 3, masa 6,94.
  - Fe: Z 26, masa 55,845.
  - Son las masas atómicas estándar abreviadas de la IUPAC.
- **Espectro del litio en la billetera:** líneas de 670,8, 610,4, 460,3 y 413,3 nm (NIST Handbook of Basic Atomic Spectroscopic Data). La de 670,8 nm es el rojo carmesí del ensayo a la llama.
- **«El metal más ligero»:** correcto. El litio es el metal de menor densidad (0,534 g/cm³).
- **Batería de ion litio:** al cargarse, los iones Li⁺ pasan del cátodo al ánodo. Correcto.
- **Venezuela:**
  - Salto Ángel: ~979 m.
  - Pico Bolívar: ~4.978 m.
  - Orinoco: ~2.140 km.
  - Relámpago del Catatumbo: la NASA lo ubica entre las zonas con más rayos del planeta.
  - IVNIC fundado en 1954 por Fernández-Morán, convertido en IVIC en 1959.
  - Convit: vacuna contra la lepra.
  - Benacerraf: Nobel de Medicina en 1980.
  - Ciudad Universitaria: patrimonio de la UNESCO desde el año 2000.
- **Seguridad vial:** el casco reduce hasta un 74 % el riesgo de lesión cerebral grave (OMS).
- **Tecnología que se menciona en la presentación:**
  - La cédula y el teléfono se cifran con Fernet (AES-128-CBC + HMAC-SHA256).
  - Una sesión a la vez: el servidor cierra la anterior.
  - La app no usa GPS.
  - Las tres afirmaciones son verdaderas en el código.

## 3. Cuidado al hablar en el stand

- **Los Li⁺ no son una criptomoneda ni un depósito.** Son saldo prepagado: 1 Li⁺ = 1 USD a la tasa del BCV. No digan «invertir» ni «rendimiento».
- **No digan que la app «usa IA».** Hoy no tiene modelos de IA. Si preguntan, la tecnología es: React Native y Expo (app), FastAPI y PostgreSQL (servidor), Firebase (inicio de sesión), WebSocket (tiempo real) y cifrado de datos personales.
- **El litio de la marca es una metáfora.** LITHIO no tiene relación con la minería ni con baterías.
- **Cifras de la presentación:** las tarifas, los combos y los límites de envío salen del servidor de producción (1/12/2026). Si los cambian, actualicen las láminas.

## 4. Fuentes

- NASA Science, *Tides*: https://science.nasa.gov/moon/tides
- NOAA, *What causes tides*: https://oceanservice.noaa.gov/education/tutorial_tides/tides02_cause.html
- NIST, *Handbook of Basic Atomic Spectroscopic Data*, litio: https://physics.nist.gov/PhysRefData/Handbook/Tables/lithiumtable2.htm
- NREL, *Solar Energy Basics*: https://nrel.gov/research/re-solar.html
- U.S. DOE, *How does solar work*: https://www.energy.gov/eere/solar/how-does-solar-work
- UNC, Gaceta (sede en Altos de Pipe, km 11 Panamericana): https://unc.edu.ve/wp-content/uploads/2026/02/Gaceta_2_.pdf
- IUPAC, masas atómicas estándar (CIAAW): https://www.ciaaw.org/atomic-weights.htm
- OMS, cascos y seguridad vial: https://www.who.int/publications/i/item/helmets-a-road-safety-manual-for-decision-makers-and-practitioners
- OMS, actividad física: https://www.who.int/news-room/fact-sheets/detail/physical-activity
