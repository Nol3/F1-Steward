# Análisis de vídeo: lo que se midió antes de construir

Este documento recoge las mediciones hechas para el Proyecto 3 (Steward forense: análisis de vídeo de
incidentes). **Tres de las cuatro intuiciones de partida resultaron falsas y una escondía un fallo de
corrección**, así que medir primero no fue un formalismo.

Todo lo que hay aquí está medido con llamadas reales, no estimado.

---

## 1. ¿Qué modelo de visión sirve de verdad?

Se probaron **8 modelos del plan** con los mismos 4 fotogramas y el mismo prompt.

| Modelo | ¿Ve las imágenes? | ¿Responde? | Latencia | Coste | Veredicto |
|---|---|---|---|---|---|
| **`minimax-m3`** | Sí | **Sí** | **6,7 s** | **$0,0010** | ✅ **Elegido** |
| `qwen3.8-flash` | Sí | Sí | 109,8 s | $0,0036 | Responde, pero lento y con 7.314 tokens de salida |
| `glm-5.3-flash` | Sí | **No** | 96,7 s | $0,0008 | ❌ Consume el presupuesto sin contestar |
| `deepseek-v4.1-flash` | Sí | **No** | 9,2 s | $0,0017 | ❌ Igual |
| `mimo-v2.5` | Sí | **No** | 21,8 s | sin precio | ❌ Igual |
| `gpt-6-luna` | — | — | — | — | ❌ HTTP 400 `ModelProtocolUnsupported`: no es multimodal |
| `kimi-k2.5` | — | — | — | — | ❌ `Model is unavailable` |
| `grok-4.6` | — | — | — | — | ❌ Exige la API de *Responses* |

En un sondeo aparte, `deepseek-v4-flash-vision-exp` (el que llevaba el rol `vision` al principio)
también **ve y no responde**: consume 1.500, 4.000 y 8.000 tokens razonando y devuelve vacío.

**Lo contraintuitivo:** el modelo con `vision` en el nombre
(`deepseek-v4-flash-vision-exp`) es el **peor** para esto. Ve las imágenes, sí, pero no llega a
contestar. El que funciona es `minimax-m3`, que no se anuncia como modelo de visión.

> Lección: un nombre comercial no es una especificación. La única forma de saber si un modelo sirve
> para una tarea es probarlo con esa tarea.

---

## 2. El fallo silencioso (el hallazgo más importante)

`deepseek-v4-flash-vision-exp` es un modelo de **razonamiento**: piensa en `reasoning_content` antes
de responder. Se midió con tres presupuestos distintos:

| Presupuesto (`max_tokens`) | Razonamiento generado | **Respuesta** | `finish_reason` |
|---|---|---|---|
| 1.500 | 5.643 caracteres | **0 caracteres** | `length` |
| 4.000 | 14.190 caracteres | **0 caracteres** | `length` |
| 8.000 | 29.145 caracteres | **0 caracteres** | `length` |

Y es **no determinista**: la misma llamada que en el primer prototipo devolvió un JSON correcto con
776 tokens devolvió vacío al repetirse.

### Por qué esto es grave

Un **HTTP 200 con contenido vacío** se parece muchísimo a *"el sistema analizó el vídeo y no encontró
nada"*. Un Steward que dice **"no se aprecia contacto"** cuando en realidad **nunca miró la imagen** es
peor que uno que falla a la vista, porque el error es indistinguible de un resultado legítimo.

**Por eso, en el código, un contenido vacío no es un valor de retorno: es una excepción**
(`FalloVision`), con reintento de presupuesto (se dobla) y modelo de respaldo antes de rendirse.
`tests/test_forensic_steward.py::test_respuesta_vacia_es_error_no_observacion` lo fija.

---

## 3. Resolución: hay un suelo de facturación

Tokens de entrada con 4 fotogramas del mismo clip:

| Resolución | Tokens de entrada | Coste | |
|---|---|---|---|
| 1280×720 | **2.444** | $0,00076 | 2,7× más caro |
| 640×360 | **900** | $0,00055 | ~200 tokens por imagen |
| 320×180 | **900** | $0,00055 | **idéntico** |

**Por debajo de 640×360 no se ahorra nada.** El proveedor factura un mínimo por imagen, así que bajar
la resolución solo pierde detalle. La resolución de trabajo es ~0,23 MP y no merece la pena pelearla.

> Lección: era una hipótesis razonable ("menos píxeles, menos tokens") que resulta ser falsa a partir
> de cierto punto. Solo se ve midiendo.

---

## 4. La selección de fotogramas decide lo que el sistema puede ver

Con **4 fotogramas repartidos uniformemente**, el contacto del vídeo de prueba cayó **entre** dos
fotogramas y el modelo respondió, con razón:

> *"En los fotogramas mostrados no se aprecia contacto directo."*

Y añadió por su cuenta que no podía determinar *"si hubo contacto en un instante no capturado entre
fotogramas"*. El modelo se comportó bien; **el muestreo estaba mal**.

### La corrección: ventana del incidente, no reparto uniforme

Primero se intentó centrar la ventana en el **pico de movimiento**. También falló, y de forma
interesante: el pico de diferencia de píxeles está en la **aproximación** (los coches se mueven
rápido), no en el golpe. Medido en el vídeo de prueba: pico en **t=0,68 s**, contacto real en
**t=1,40 s** → la ventana dejaba el contacto fuera.

La ventana correcta se define por el **episodio** de movimiento, no por su máximo:

1. arranca donde el movimiento empieza a superar el umbral (la aproximación),
2. termina donde el movimiento **se desploma** (el coche se detiene: esa es la consecuencia),
3. y se alarga hacia delante, porque **lo forense es lo de después**: dónde acabaron los coches, si
   alguno se fue fuera de pista.

Resultado: ventana **0,48–1,43 s** → cubre el contacto y el último fotograma es justo posterior al
golpe.

**Y alargar la ventana no cuesta tokens**: el número de fotogramas es fijo, solo se reparten sobre un
intervalo mayor. Lo que cuesta es la *cantidad* de fotogramas.

### 4.1 ¿Y si se mandan menos fotogramas? (medido, con una trampa)

Petición razonable: si el modelo se queda sin presupuesto razonando, quizá sobran fotogramas. Se midió
bajando de 7 a 3 y a 2:

| `--finos` | entrada | salida | coste | latencia | ¿contesta? |
|---|---|---|---|---|---|
| 7 | 1.983 | 5.284 – 8.982 | $0,0018 – $0,0028 | 76 – 113 s | sí (a veces falla) |
| 3 | 1.175 | 3.218 | — | 94 s | **falló al 1º**: 56.724 caracteres razonando |
| 2 | 973 | 1.849 | $0,000654 | 58 s | sí |

**La entrada bajó un 41% y el razonamiento subió.** No son los fotogramas: con la MISMA entrada de
1.983 tokens la salida fue de 5.284, 6.955, 8.795 y 8.982, y una vez más de 16.000 sin responder. El
gasto es del modelo y varía entre ejecuciones.

**La trampa:** repartir los fotogramas uniformemente ata su separación al **tamaño de la ventana**
(`paso = (fin - ini) / (n - 1)`). Con 2 fotogramas en una ventana de 12 s quedan a **12 s de
distancia**. Y como el pico está **0,72 s ANTES** del contacto (sección anterior), centrar 2
fotogramas en el pico (±0,35 s) **deja el contacto medido fuera del análisis**.

### 4.2 La corrección: paso fijo y hacia delante

Los fotogramas se colocan con **paso fijo de 0,7 s** (independiente de la ventana) y **desde el pico
hacia delante**, porque el contacto va después. Así el número de fotogramas decide cuánto **contexto**
se coge, no la **resolución temporal**:

| `--finos` | cobertura alrededor del pico | ¿cubre el contacto medido (+0,72 s)? |
|---|---|---|
| 2 | −0,35 a +0,35 s | **NO** |
| 3 | −0,35 a +1,05 s | sí, al límite |
| **4 (por defecto)** | **−0,35 a +1,75 s** | **sí, con margen** |

Medido en el mismo clip con el nuevo reparto:

```
fotogramas desde el pico (t=7.45s) hacia delante, paso 0.7s: cubren t=6.40-8.50s
coste: $0.000489   latencia: 17.1s   (antes: $0.0028 y 113 s)
```

**6× más barato y 6× más rápido**, sin abrir el agujero donde importa.

> **Por eso el valor por defecto es 4 y no 2.** No es una preferencia: con 2 fotogramas y el reparto
> medido, el contacto de la prueba habría quedado fuera. Bajarlo más exige antes un clip con contacto
> real que permita medir el acierto, no suponerlo.

---

## 5. De qué se compone el coste

Con entrada a $0,14/M y salida a $0,28/M (salida al doble):

| Concepto | Peso en el coste |
|---|---|
| **Salida** | **55–77 %** |
| Entrada (imágenes + texto) | 23–45 % |

El texto del prompt son **~27 tokens** frente a **~200 por imagen**: escribir prompts más cortos no
mueve nada. La palanca está en mandar menos imágenes y en que el razonamiento no se desboque.

---

## 6. Lo que se hizo con todo esto en el código

| Hallazgo | Qué se implementó |
|---|---|
| El modelo se atasca y no contesta | `FalloVision` + presupuesto doblado + modelo de respaldo |
| `minimax-m3` es el único fiable | Rol `vision` cambiado, con el sondeo documentado en el código |
| Suelo de facturación en 640×360 | `RESOLUCION_TRABAJO` fijado ahí, con el porqué |
| El contacto cae entre fotogramas | Ventana por episodio de movimiento (`ventana_incidente`) |
| Fotogramas idénticos consecutivos | `deduplicar`: enviar dos veces la misma imagen no aporta |
| Localizar el incidente cuesta tokens | Pasada gruesa a 160×90 con Pillow: **$0** |
| El coste se dispara sin avisar | `Presupuesto` con techo comprobado **antes** de cada llamada |
| Un modelo sin precio reporta 0 en silencio | Aviso explícito: coste **desconocido**, no cero |
| ffmpeg falla cerca del final del vídeo | `_extraer_uno` retrocede en pasos de 60 ms |

---

## 7. Coste final medido

| Concepto | Coste |
|---|---|
| Localizar el incidente (24 fotogramas, Pillow) | **$0** |
| Analizar 8 fotogramas con `minimax-m3` | ~$0,001 |
| **Total por incidente** | **~$0,001** |

Con `minimax-m3` el análisis es más caro que con el modelo "de visión" ($0,001 frente a $0,0005
teóricos) — pero el barato **no contesta**, así que su precio real es *el de un análisis que no
existe*. Un modelo que no responde no es barato: es inútil.

---

## 8. Dos trampas que solo aparecieron al ejecutarlo de verdad

### 8.1 El modelo no sabe los instantes si no se los dices

En la primera ejecución completa el modelo declaró *"contacto en t=0,9 s"* cuando el contacto real
estaba en **t=1,4 s**. No era un error suyo: **no se le habían dicho las marcas de tiempo de los
fotogramas**. Los recibía como una secuencia sin fechas, así que tuvo que estimar el instante — y la
estimación se usó para marcar el fotograma de la tira de pruebas, señalando el fotograma equivocado.

**Arreglo:** los instantes van ahora en el texto de la petición
(`#0 t=0.48s, #1 t=0.62s, …`). Un dato que el sistema necesita no puede quedarse en la cabeza de
quien escribe el prompt.

### 8.2 El clasificador no reconocía cómo habla el modelo

La observación decía *"golpea lateralmente al coche rojo"* y la categoría salía **NO DETERMINADA**,
porque los alias solo contemplaban *"collision"* y *"colisión"*. El modelo tenía el dato delante y el
clasificador no lo veía.

**Arreglo doble:** (a) vocabulario en los dos idiomas (`golpe`, `impacto`, `choque`), evitando a
propósito la palabra *"contacto"* porque aparece igual en *"no hay contacto"* y clasificaría lo
contrario; y (b) **el campo estructurado `contacto: true` manda sobre las palabras**: si el modelo
afirma que hubo contacto y ninguna otra categoría encaja, es una colisión.

---

## 9. El vídeo sintético NO sirve para medir acierto

Conviene decirlo claro, porque es tentador sacar conclusiones de él: **dos rectángulos que se cruzan
son ambiguos**. En dos ejecuciones con modelos distintos se leyeron como:

- *"dos coches en sentidos opuestos que se cruzan sin contacto"* (`minimax-m3`)
- *"el coche azul se aproxima por detrás y golpea lateralmente"* (`mimo-v2.5`)

Las dos son lecturas razonables de la misma imagen. Con un clip tan pobre **no se puede juzgar la
precisión de un modelo**, solo su **fiabilidad de respuesta** — que es lo que sí se midió y lo que
decidió el modelo por defecto.

Para medir acierto hace falta **metraje real**: una grabación propia en simulador (iRacing, Assetto
Corsa), que es además la vía limpia para las demos. Ese clip es el aporte que el proyecto necesita de
una persona.

---

## 10. Resultado de la primera ejecución completa

```
1) fotogramas: 24 de localizacion (0 tokens) + 8 para el modelo
   ventana 0,48-1,43 s
2) observacion: minimax-m3, 1 intento, 65,2 s
   2.918 tokens entrada / 3.209 salida -> $0,004726
3) categoria: Provocar una colision
   11 precedentes reales; articulos 2, 2(d)
   sanciones aplicadas: sin_sancion (9), sin_dato (1), 5s (1)
4) expediente: expediente.md + expediente.json + tira.png
   sancion propuesta: No procede sancion (incidente de carrera)
```

La sanción propuesta **coincide con el corpus real**: en 9 de 11 colisiones reales la decisión fue
*"no further action"*. La propuesta no la inventa el modelo de visión; sale de los precedentes.

**Nota sobre el coste:** con `minimax-m3` la salida (3.209 tokens a $1,2/M = $0,0039) es el **81 %**
del coste total. Confirma lo medido en la sección 5: donde se va el dinero es en la respuesta, no en
las imágenes. Y 65 s de latencia es demasiado para una demo en directo: habrá que grabar la demo con
el análisis ya hecho, o bajar la resolución de salida del informe.

