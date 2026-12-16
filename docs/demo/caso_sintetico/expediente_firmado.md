# Expediente de incidente — demo_sintetico_incidente.mp4

- **Vídeo:** `data\incidentes\demo_sintetico_incidente.mp4` (hash `e2898f97cb87c6ad`)
- **Duración:** 4.00 s
- **Ventana analizada:** 0.00–4.41 s
- **Fotogramas enviados al modelo:** 4
- **Generado:** 2026-12-16 21:52


## 1. Qué ha pasado

Dos coches circulan en sentidos opuestos por carriles paralelos, se aproximan y se cruzan sin tocarse; después continúan su marcha. No se observa ningún incidente.

**Maniobra observada:** cruce en sentidos opuestos por carriles paralelos, sin cambio de carril ni contacto aparente

**Contacto:** no

**Coches implicados:** coche azul rotulado AZUL 27, en el carril superior; coche naranja rotulado NAR 14, en el carril inferior


## 2. Categoría

**Categoría no determinada.** La observación no encaja con ninguna de las categorías del corpus, y no se le asigna una por defecto.


## 3. Pruebas

![Tira de 4 fotogramas del clip, de t=0.01s a t=2.11s, con sus instantes rotulados. La imagen es la prueba del informe; los hechos estan descritos en el texto.](tira.png)

**Prueba por afirmacion:** 0 de 1 afirmaciones tienen detras un fotograma de los que vio el modelo.

| Afirmacion | Origen | Veredicto |
|---|---|---|
| cruce en sentidos opuestos por carriles paralelos, sin cambio de carril ni contacto aparente | maniobra | **sin instante citado** |

_Una afirmacion no sustentada no es necesariamente falsa: puede citar un instante entre dos fotogramas. Lo que dice el informe es que **no se puede comprobar con lo que se envio**, y eso el revisor tiene que saberlo._

Los 4 fotogramas de la tira son **exactamente los que vio el modelo**, en orden. El instante del contacto declarado va marcado.

| # | Instante | Movimiento |
|---|---|---|
| 0 | 0.01 s | 0.000 |
| 1 | 0.71 s | 3.683 |
| 2 | 1.41 s | 3.578 |
| 3 | 2.11 s | 3.495 |


## 4. Indicios sin contacto visible

- cruzado en pista
- impacto o contacto

_El sistema NO ha visto el golpe, pero sí sus consecuencias. Esto no es un descarte: es un incidente con el contacto no visible, y se marca como tal para que lo revise una persona._


## 5. Rótulos leídos en pantalla (dato, no deducción)

- `AZUL 27`
- `NAR 14`

_El texto en pantalla es la única identidad legítima en metraje de retransmisión: se lee, no se adivina. El modelo tiene prohibido deducir pilotos por la imagen._


## 6. Sanción propuesta

**No concluyente: hay indicios de incidente pero el contacto no es visible. Requiere revisión humana con otra cámara**


## 7. Lo que NO se ha podido determinar

No se puede determinar la identidad real de pilotos o equipos a partir de los rótulos sintéticos, ni el instante exacto del cruce entre los fotogramas de t=1.41 s y t=2.11 s; no hay indicios visuales de golpe ni de pérdida de control.

_Un informe forense que no declara sus límites no es forense: esta sección es obligatoria._


## 8. Firma humana
**Decisión:** edit — el comisario **corrigió la propuesta del sistema**

**Aprobado por:** Comisario Demo | 2026-12-16T20:53:47+00:00

**Comentario del comisario:** El modelo no vio el contacto en los fotogramas enviados (t=2.4 s queda fuera); revisado el clip completo, procede sancion.

**Qué cambió respecto a la propuesta automática:**

- sancion corregida por el humano

- Nueva sanción: **Penalizacion de 10 segundos (contacto en t=2.4 s)**

_Un humano que corrige al sistema es la mejor prueba de que el sistema es una herramienta y no un oráculo._
## 9. Trazabilidad y coste

- Modelo de visión: `deepseek-v4.1-flash` (endpoint resuelto por el registro de roles)
- Tokens: 1861 entrada / 1951 salida
- Coste del análisis: $0.002900
- Localización del incidente: **$0** (24 fotogramas, sin LLM)
- Latencia: 59.6 s | intentos: 1
- **Segunda opinión** (`deepseek-v4.1-flash`): coincide con la observación principal.

**Avisos:**

- se descarto la categoria 'causing_a_collision': la observacion dice que NO hubo contacto y la palabra aparecia en una negacion
- HAY INDICIOS de incidente sin contacto visible (cruzado en pista; impacto o contacto). No es lo mismo que 'no paso nada': el informe no puede descartarlo.
- fotogramas desde el pico (t=0.36s) hacia delante, paso 0.7s: cubren t=0.01-2.11s (el contacto suele ir DESPUES del pico: medido +0,72 s)
- incidente localizado en t=0.00-4.41s (pico de movimiento 1.53); localizarlo no gasto tokens
- preparacion reutilizada de cache (0 s, sin ffmpeg)
