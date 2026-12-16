# El detector de incidentes, medido contra la FIA: sprint de Singapur 2026

**Qué se ha hecho.** Medir el detector de incidentes del proyecto (`incidents.py`, hito 3.1) contra el
**ground truth de la FIA** en una sesión real con muchos incidentes, y arreglar lo que aparezca.

**Por qué esta sesión.** El sprint de Singapur 2026 (ronda 17) tiene **7 incidentes anotados por la
FIA** — salidas, toques y toques importantes — frente a los **3 clips** con los que se medía hasta
ahora. Es la muestra que faltaba para decir algo sobre el detector.

---

## 1. El ground truth: 7 incidentes, gratis y firmados por la FIA

Los mensajes de dirección de carrera (`race_control_messages`) traen el incidente, los coches y la
decisión final. Agrupados por su hora local entre paréntesis (que se repite en todos los mensajes del
mismo incidente):

| t (sesión) | Vuelta | Coches | Qué dijo la FIA |
|---|---|---|---|
| 5376.9 s | 5 | **11 (PER), 18 (STR)** | TURN 16 — causing a collision |
| 5568.9 s | 6 | 41 (LIN) | TURN 5 — notado |
| 5800.9 s | 8 | **5 (BOR), 23 (ALB)** | TURN 16 — causing a collision |
| 5864.9 s | 9 | 44 (HAM) | yellow flag infringement |
| 6109.9 s | 11 | **10 (GAS), 27 (HUL)** | TURN 1 — revisado, sin más acción |
| **7188.9 s** | **20** | **1 (NOR), 81 (PIA)** | **TURN 5 — causing a collision** ← los McLaren |
| 1317.9 / 1553.9 s | previa | 87 (BEA) | no seguir instrucciones |

> **La columna `Lap` no es la vuelta del incidente, es la vuelta en que se emitió el mensaje.** Los
> `NOTED` se escriben minutos después. Se usa la hora local del paréntesis para agrupar, y el tiempo de
> sesión sale de `Time - t0_date` (comprobado: el desfase con `SessionTime` es **0,0 s**, medido por
> vuelta).

---

## 2. El resultado: el detector no sirve para esto

| | |
|---|---|
| **Recall** | **2/6 = 33 %** |
| **Precision** | **2 aciertos / 402 candidatos = 0,5 %** |
| Candidatos por vuelta | 15–25 (la vuelta 20: **50**) |
| Coches 43, 6 y 63 | concentran **254 de 402** candidatos (63 %) |

Y los 2 "aciertos" **no lo eran**: el emparejamiento laxo (basta un coche en común) hacía que el
incidente de los McLaren `[1, 81]` casara con un candidato de los coches `['1', '6']` — una
coincidencia, no el incidente. Con emparejamiento **estricto** (el candidato debe contener **todos** los
coches del aviso), el detector **no produce ni un solo candidato con el par [1, 81]**.

> **El fallo estaba en mi propia medición.** El primer número (3/8) era un artefacto del
> emparejamiento. Se ve leyendo los pares, no el total: un recall del 33 % que "acierta" con los coches
> equivocados es peor que un 0 %, porque parece un resultado.

---

## 3. La causa: los datos de posición están congelados

El detector calcula distancias entre posiciones de FastF1. **Esas posiciones están repetidas**: cuando
al canal le falta el dato, repite la última conocida.

| Sesión | Muestras congeladas (min / **mediana** / max) |
|---|---|
| **Singapur sprint** | 58,3 % / **59,5 %** / 92,2 % |
| Azerbaiyán carrera | 28,4 % / **30,8 %** / 85,6 % |

**La distancia que reporta el detector no dice dónde están los coches: dice dónde ESTABAN.** Y explica
el resto de los síntomas — los 402 candidatos, la concentración en tres coches, y que se le escapen
incidentes que **sí están en los datos**: en el incidente de los McLaren, los coches 1 y 81 pasan de
26,6 m a **0,4 m** (se tocaron) y de ahí a 221,7 m en cinco segundos.

---

## 4. El arreglo: medir solo donde el dato es real

`incidents.py` ahora calcula la **frescura** de cada muestra (¿cambió la posición respecto a la
anterior?) y **recalcula la distancia del episodio usando solo los instantes en que los DOS coches
tienen dato fresco**, descartando el episodio si no llega a **1 s** de datos frescos.

**El primer intento estaba mal y se midió.** Se exigía "el 50 % del episodio con dato fresco de los dos
coches". Con un 59,5 % de muestras congeladas por coche, la probabilidad de que ambos tengan dato fresco
a la vez es ~**16 %**: ese umbral no lo cumple casi ningún episodio y **borra los incidentes verdaderos
junto con el ruido**. Medido: recall 2/6 → **0/6**. Se cambió a "segundos frescos" en vez de "fracción
del episodio", que es lo que de verdad hace falta para poder afirmar una distancia.

**Resultado tras el arreglo:**

| | Antes | Después |
|---|---|---|
| Candidatos (proximidad) | 438 | **107** |
| En la ventana de carrera | 402 | **90** |
| Recall estricto | 0/6 | **0/6** |
| Artefactos descartados | 415 | **2340** |

**El recall sigue en cero, y eso es el resultado, no un fallo del arreglo.** Los 2 "aciertos" que había
**se calcularon con posiciones repetidas**: al exigir datos frescos, desaparecen. Es decir, el detector
**nunca tuvo un acierto real** en esta sesión — tenía coincidencias construidas sobre datos viejos.

---

## 5. Lo que esto cambia en el diseño

**El detector de proximidad por telemetría no puede resolver contactos con este dato.** A 11,8 m entre
muestras y con el 60 % de ellas repetidas, un toque no es observable: cae entre dos muestras, y las que
hay alrededor dicen dónde estaban los coches hace un segundo. El propio detector ya lo declaraba en sus
avisos ("no se puede confirmar ni descartar un contacto"), pero **aun así emitía 402 candidatos**: una
herramienta que dice que no puede y luego publica 402 hallazgos es peor que una que se calla.

Lo que **sí** se ve en el dato es la consecuencia — el par que se abre de golpe. Medido en los McLaren:
separación de 91,4 m en 10 s cuando su distancia habitual es 31,7 m. Ese episodio aparece en el puesto
**12 de 4822** con esa firma, pero con 4822 episodios no es un triaje utilizable.

**Y lo que de verdad muestra el incidente es el vídeo.** Es lo que el usuario ha aportado, y es lo que
el proyecto ya usa en la Fase 2: el fotograma y el modelo de visión. La telemetría sirve para *acotar
cuándo*, no para *afirmar qué pasó*.

---

## 6. Defecto encontrado por el camino

**BUG-043** — `detectar_incidentes.py` **revienta al final con `--salida` relativa**:
`destino.relative_to(RAIZ)` compara una ruta relativa con una absoluta y lanza `ValueError`. El
traceback aparece **después** de escribir el informe, así que quien lo lee cree que no produjo nada —
y el fichero está en disco. Arreglado resolviendo la ruta y usando `relative_to` solo cuando de verdad
está dentro del repo.

---

---

## 7. El vídeo: sincronizado, y el incidente está dentro

**Sincronización automática** (`sincronizar_automatico.py`, leyendo el contador de vueltas de la
pantalla):

| | |
|---|---|
| Desfase (mediana) | **4155,8 s** |
| Incertidumbre (MAD) | **3,2 s** |
| Veredicto | **FIABLE** |
| Pendiente | no medible con 443 s de línea base — se asume 1 y se declara, en vez de inventar un número |

Con eso, el incidente de los McLaren (sesión t=7188,9 s) cae en **vídeo t≈3033 s**. Se extrajo el clip
(`data/incidentes/caso_D_singapur_mclaren_v20.mp4`, 150 s) y **el incidente está dentro**: en t≈69–73 s
se ven dos coches juntos desde una cámara a bordo.

---

## 8. Dos defectos del camino visual, medidos

### El sistema elige una ventana SIN COCHES

El clip tiene el incidente en **t≈70 s**, y el sistema elige la ventana **t=83,9–184,3 s**, con pico en
**t=127,7 s**. Lo que hay ahí, según el modelo de visión:

| Momento | Lo que se ve |
|---|---|
| t=66–73 s | dos coches juntos, uno al lado del otro (cámara a bordo) |
| **t=126 s** (lo que elige el sistema) | **"Se ven 0 coches"** |

**La ventana además se sale del clip**: pide hasta t=184,3 s en un vídeo de 150 s.

**Por qué pasa.** La ventana se elige por el **pico de movimiento** (diferencia media de píxeles), y un
corte de cámara o un rótulo dan tanta diferencia como una acción real. El pico no es el incidente.

### La hipótesis que se probó para arreglarlo, y que NO funciona

Se pensó que un corte se distingue del movimiento por su **extensión**: un corte cambia TODA la imagen,
la acción solo una parte. **Medido, es falso:** la correlación entre "diferencia media" y "fracción de
píxeles cambiados" es **0,90**, y la mediana de píxeles cambiados es **50,6 %** (máx 88,4 %) — en un
plano de retransmisión que barre, media imagen cambia siempre. Las dos medidas son la misma.

**Queda como resultado negativo escrito**, para que la próxima sesión no lo vuelva a intentar: el
discriminador tiene que ser otro (probablemente temporal — un corte es un pico de UN fotograma y la
acción dura varios — no espacial).

---

## 9. La tubería completa sobre el incidente real: qué dijo

Ejecutado `analizar_incidente.py` sobre los 12 s del contacto (ground truth: colisión de los McLaren):

| | |
|---|---|
| Coche identificado por el rótulo | ✅ **"un McLaren (Lando Norris según rótulo)"** |
| Lógica de negación | ✅ descartó `causing_a_collision` porque la observación decía que **no** hubo contacto |
| **Conclusión** | ❌ **"no se observa contacto ni incidente directo entre ellos"** |
| Categoría propuesta | ❌ "Adelantar bajo banderas amarillas" (la FIA: *causing a collision*) |
| Expediente | ✅ markdown + JSON + tira de fotogramas + PDF |
| Coste | $0,0029 · 149 s |

**El fallo no es del modelo: es del material.** El clip es la **cámara a bordo de uno de los dos coches
implicados**, y desde ahí el contacto no se ve — el coche golpeado va al lado o fuera de encuadre. Es
exactamente la limitación que ya estaba documentada en `references/race-recording-sync.md`, y se
confirma aquí con un caso nuevo.

> **Y el sistema lo declara él mismo.** En su salida escribe: *"clip de 12.0s pero los finos solo cubren
> 2.1s: se anaden 3 fotogramas repartidos por todo el clip. El incidente puede caer fuera de la ventana
> (medido: dos incidentes reales de la FIA se perdieron asi)"*. El límite está en el producto, no solo
> en la documentación.

**Lo que haría falta**: la cámara del coche **golpeado** o la de un coche que los siga. En esta
retransmisión existe (hubo repeticiones), pero hay que **encontrarla por movimiento en la imagen**, no
por el rótulo `REPLAY`.

---

## 10. El arreglo que sí funciona: usar el dato que ya se tenía

**El sistema tiraba el dato más fuerte que tenía.** El clip se corta **alrededor de la hora que da la
FIA**, así que el incidente está a una distancia conocida del inicio del clip. Y el análisis buscaba el
pico de movimiento **en todo el clip**, con lo que ganaba un corte de cámara o un plano sin coches.

**Y la medida correcta no es la ventana: son los FOTOGRAMAS.** Lo que decide si el análisis sirve es
si los fotogramas que van al modelo cubren el incidente. Medir la ventana es medir otra cosa — la
ventana puede contenerlo y los fotogramas estar en otro sitio.

**Medido sobre los 6 incidentes de la sprint que caen dentro del vídeo** (clips de 30 s, incidente
esperado en t=15 s, `scripts/medir_ventana_sprint.py`):

| | Fotogramas del modelo cubren el incidente |
|---|---|
| Sin el dato | **2/6 = 33 %** |
| Con el dato | **6/6 = 100 %** |

**Y en el clip largo de los McLaren (150 s), el error del racimo denso:** t=130,1–135,0 s *(un plano sin
coches)* → **62,5 s** de error sin el dato, frente a t=64,9–69,8 s → **2,7 s** con él.

**El dato vale más cuanto más largo es el clip.** En un clip de 30 s ya centrado, el pico cae cerca y la
ventana lo contiene casi siempre (5/6): lo que fallaba ahí era **dónde caen los fotogramas**, no la
ventana. En uno de 150 s, además, el pico se va a un corte de cámara. Las dos cosas las arregla el mismo
dato.

**Antes de esto se probaron dos discriminadores locales para arreglarlo SIN el dato, y los dos son
falsos. Quedan escritos para que nadie los repita:**

| Hipótesis | Cómo se midió | Resultado |
|---|---|---|
| **La extensión**: un corte cambia toda la imagen, la acción solo una parte | Correlación entre "diferencia media" y "fracción de píxeles cambiados" | **0,90** — son la misma medida. La mediana de píxeles cambiados es **50,6 %** (máx 88,4 %): en un plano que barre, media imagen cambia siempre |
| **La forma temporal**: un corte es un pico **aislado**, la acción dura varios fotogramas | Perfil a **1 fps** (una sola llamada de ffmpeg) y comparar cada pico con sus vecinas | **No separa**: de los 8 picos mayores, **3 salen aislados y 5 acompañados, mezclados sin orden**. El pico mayor (t=127) está *acompañado* y no tiene coches |

> **Y la lección de método:** la primera versión del arreglo se aplicó solo a `ventana_incidente`, y el
> test la dio por buena **midiendo `min..max` de los fotogramas** — que es idéntico con y sin el dato,
> porque los fotogramas de cobertura van de 0 a 150 s. Lo que cambia es **dónde cae el racimo denso**.
> Se midió mal y pareció que funcionaba; al medir el racimo, el fallo apareció: el pico que coloca los
> fotogramas lo elige **otra** función (`_pico_de_movimiento`), que seguía buscando en todo el clip.

**Y hay un segundo fallo, que solo se ve midiendo los fotogramas.** Los fotogramas se colocaban
"desde el pico **hacia delante**", porque sin dato el pico es la *aproximación* y el contacto va después.
Con el dato esa suposición solo puede estropearlo: medido en un clip de 30 s, el pico cayó en **t=19 s** y
el incidente estaba en **t=15 s** — **4 s DETRÁS del pico** — así que los fotogramas salieron de 19 hacia
delante y el incidente quedó fuera. Con el dato, los fotogramas se **anclan al instante conocido** y la
ventana se estira para contenerlo: una ventana que no incluye el incidente que sabemos que está ahí no
es una ventana.

**Cómo se usa ahora, y por qué no hay que acordarse de nada.** `cortar_incidentes.py` **escribe al lado
del clip** dónde está el incidente (`<clip>.json`, con `t_esperado`), y `analizar_incidente.py` lo lee
solo. Un dato que hay que pasar a mano acaba sin pasarse.

**Y la caché lleva el dato en la clave.** Analizar el mismo clip con y sin el prior da ventanas
distintas: si compartieran entrada, la segunda ejecución devolvería el resultado de la primera y una de
las dos sería falsa — con el mismo aspecto de dato verificado que las demás.

---

## 11. ¿Sincronizar con el reloj de pantalla? La idea es buena; en este vídeo no hay reloj

**La pregunta** (idea del usuario, 2026-10-12): sincronizar la telemetría con el **reloj** de la esquina
superior izquierda en vez de con el contador de vueltas. El razonamiento es correcto: el contador cambia
**una vez por vuelta**, mientras que un reloj da **un ancla por segundo** y además es tiempo **absoluto**
— no hay que emparejar "este tramo es la vuelta 17" por monotonía.

### Lo que la idea destapó, que era un problema real

Al ir a comprobarla apareció una debilidad del ajuste actual que no estaba escrita en ningún sitio. El
artefacto de la sincronización dice:

```
n: 5 | offset: 4155.822 | dispersion: 3.155 | pendiente: 1.0 | pendiente_medida: False
linea_base_s: 443.0
lecturas: t_video 2409 → 3000   (las 10 lecturas, TODAS en ese tramo)
```

**El ajuste se calibró con 5 anclas, todas entre t_video 2409 y 3000 s** — los últimos 10 minutos de un
vídeo de 100 — y **la pendiente se asume 1 en vez de medirse**. Los incidentes de la FIA analizados están
en t_video 1221–3033 s: varios caen **más de 1000 s antes** de donde se calibró. Si el vídeo no corriera
exactamente a tiempo real, esos incidentes se estarían cortando mal **sin que nada lo dijera**.

### ¿Hay deriva? Medido, y no

`scripts/medir_deriva_sync.py` lee el contador de vueltas de pantalla en instantes repartidos por TODO el
vídeo y lo compara con la vuelta que predicen los datos con el desfase actual:

| t vídeo | t sesión | Vuelta predicha | Vuelta leída | |
|---|---|---|---|---|
| 900 | 5056 | 3 | 3 | ✅ |
| 1300 | 5456 | 5 | 5 | ✅ |
| 1700 | 5856 | 9 | 8 | ±1 |
| 2100 | 6256 | 12 | 12 | ✅ |
| 2500 | 6656 | 16 | 16 | ✅ |
| 2900 | 7056 | 20 | 20 | ✅ |

**5 de 6 coinciden, y la única diferencia es de ±1 vuelta.** Y eso **no es deriva**: el contador cambia
cuando el líder cruza la línea y la predicción cambia en `LapStartTime`, así que una muestra que cae justo
en el cambio da ±1. **La deriva se vería como un desfase que CRECE**, no como un salto suelto de uno.

> **Dos veces estuvo mal mi propia medida, y las dos veces el fallo tenía el mismo aspecto que un
> resultado.** La primera versión comparaba la vuelta del **líder** (lo que muestra la pantalla) contra
> "la última vuelta iniciada por cualquiera" (la de un doblado): dos cosas distintas. La segunda contaba
> cualquier diferencia como deriva, incluidas las de ±1 vuelta. Un veredicto que se dispara con el borde
> de una medida es peor que no tener veredicto.

### Y el reloj, en este vídeo, no existe

`scripts/sonda_reloj_pantalla.py` recorta la esquina superior izquierda y le pide al modelo que
transcriba lo que ve:

| t vídeo | Lo que hay |
|---|---|
| 1200 / 1800 / 2400 | logo **F1**, la palabra **SPRINT**, y nada más |
| 3000 | logo F1, **SPRINT**, **LAP 20 / 20** |

**El overlay de esta captura trae el contador de vueltas, pero no un reloj de carrera.** Así que la vía
del reloj no se puede construir sobre este vídeo: no hay nada que leer. (En una retransmisión con el
overlay completo de F1 TV sí estaría, y entonces sería la mejor de las dos.)

**Lo que sí queda claro:**

1. **La idea es la correcta en principio** — un reloj daría la precisión que el contador no da. Esta
   prueba **no puede ver un desfase menor que una vuelta**; un reloj sí.
2. **En este vídeo no hay reloj**, así que no se construye. No se construye sobre una suposición.
3. **El problema real que destapó** (calibrar solo con los últimos 10 minutos) **está medido y no hay
   deriva** en ese vídeo. Queda como **riesgo latente**, no como avería: la práctica correcta es repartir
   las anclas por todo el vídeo, y el contador de vueltas basta para eso.

---

## Cómo se reproduce

```bash
# Ground truth + medicion del detector (recall, precision, reparto por vuelta)
uv run python scripts/diagnostico_candidatos.py

# Que candidatos salen alrededor de cada aviso de la FIA
uv run python scripts/diagnostico_detector_sprint.py

# La firma de separacion subita
uv run python scripts/medir_separacion_subita.py
```
