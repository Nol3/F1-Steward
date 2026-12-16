# Evaluación del Steward forense: el número, con sus límites

> **Qué responde este documento:** ¿sirve el sistema? No "¿funciona?" — eso ya se sabía. Aquí está
> lo que se midió, contra qué, y **dónde falla**.
>
> Medido el 2026-10-11 · Reproducible con `uv run python scripts/evaluar_steward.py` (0,7 s con caché)

---

## El titular honesto

> **De 3 incidentes reales, el sistema detectó 2 (67 %). Acertó la categoría en el único caso en que
> la FIA la había definido (1/1). Identificó el 42 % de los coches que la FIA nombró. Y en el clip
> de control —donde no hubo incidente— dijo que había indicios.**

Con `n = 3`, cada caso vale el 33 %. **No se puede afirmar una tasa de acierto**: se puede afirmar
qué pasó en estos tres casos, y eso es lo que hay abajo.

---

## Contra qué se mide

El ground truth son los **mensajes de dirección de carrera de la FIA**, que no los genera ningún
modelo:

| Caso | Clip | Ground truth (FIA, GP Azerbaiyán 2026) |
|---|---|---|
| **A** | Colapinto (43) | Turn 1, coches **1 (NOR), 10 (GAS) y 43 (COL)** · "**CAUSING A COLLISION**" · "10 SECOND TIME PENALTY FOR CAR 43" |
| **B** | Lindblad (41) | Turn 1, coches **41 (LIN) y 30 (LAW)** · "**NO FURTHER ACTION**" |
| **C** | Antonelli (12) | **El coche 12 no aparece en ningún mensaje de incidente de toda la carrera** |

**Por qué la FIA y no otro modelo.** Se midió que los modelos de visión se inventan incidentes
(`docs/hallazgos_fiabilidad_vision.md`) y que la verificación por un segundo modelo **también fabricó**
("Gran Premio de Mónaco 2023, Williams de Sargeant" sobre un fotograma de Bakú). Un LLM no puede ser
la referencia de otro LLM.

**Y una corrección sobre el caso B.** El resultado oficial fue **NO FURTHER ACTION**, no "bajo
investigación" como se había dado por supuesto. Eso cambia la lectura: el sistema dijo *"hay indicios
pero no veo el contacto"* y la FIA decidió que no había sanción. **En ese caso el sistema llegó al
mismo sitio por otro camino**, y contarlo como fallo habría sido medir mal.

---

## El resultado, por dimensiones

| Dimensión | Resultado | n | Qué mide |
|---|---|---|---|
| **1. Detección** | **2/3 (67 %)** | 3 | ¿Hay algo que revisar? Incluye los indicios |
| **1-bis. Detección estricta** | **1/3 (33 %)** | 3 | Solo si el sistema **afirma contacto** |
| **2. Categoría** | **1/1 (100 %)** | 1 | Acierto de la taxonomía |
| **3. Coches implicados** | **42 % de cobertura** | 2 | Proporción de coches de la FIA identificados |
| **4. "No concluyente" bien usado** | 0 casos | 3 | Declarar que no se ve, cuando no se ve |

**La sanción no se evalúa.** El sistema devuelve el **reparto de precedentes**, no una cifra, porque la
decisión real depende de factores que no están en el vídeo (daños, si el piloto pudo continuar,
reincidencia). Medir un acierto ahí sería medir algo que el sistema deliberadamente no afirma.

### Por qué hay DOS cifras de detección

No es indecisión: son dos preguntas distintas y **la diferencia entre ellas es un hallazgo**.

- La primera cuenta los `indicios` como detección. Responde a *"¿tiene un humano que mirar esto?"*.
- La segunda solo cuenta el contacto afirmado. Responde a *"¿el sistema afirma que se tocaron?"*.

El campo `indicios` existe por una razón medida (BUG-008): **"no pasó nada" ≠ "pasó algo y no veo el
golpe"**. Sin él, el sistema descartaba incidentes reales por no ver el golpe. Pero tiene un coste, y
la distancia entre 67 % y 33 % **es exactamente ese coste**.

---

## El caso que hay que leer: C

El control negativo salió **"incidente"**. La FIA no registró ningún incidente con el coche 12.

Lo que dijo el modelo, literalmente:

> *"contacto: **False** … En t=0.05 se aprecian coches en posiciones poco habituales y **polvo en la
> zona derecha, compatible con un incidente previo o en curso, pero sin ver el golpe**."*

**El sistema no afirmó que hubiera contacto** — dijo `False`. Lo que hizo fue **señalar indicios**, y
el "indicio" era polvo. Y el polvo puede venir de un coche que se sale, de una salida de pista
anterior, o de la propia acción de carrera.

**No es un fallo de la lógica de evaluación: es un fallo real del sistema, y de un tipo concreto.**
El campo `indicios` compra sensibilidad a cambio de especificidad, y este caso **mide el precio de
ese cambio**. Un revisor humano tendría que abrir un caso que no existe.

**Qué se puede hacer con esto** (y qué no):
- ❌ **No** conviene quitar `indicios`: sin él vuelven los falsos negativos, que son peores (se
  descarta un incidente real).
- ✅ **Sí** conviene que los indicios **citen el fotograma** que los sustenta, para que el revisor
  pueda descartarlos en dos segundos en vez de revisar el clip entero. Es el hito 3.12
  (`verify_frame_claims`), y este caso es su justificación medida.

---

## Los otros dos casos

**Caso A — el sistema acertó.** Veredicto "incidente", categoría **"Provocar una colisión"**,
`contacto: True` en t=14,9 s. La FIA: *CAUSING A COLLISION*, 10 s al 43. Identificó el coche **43**
(dorsal que leyó del rótulo) pero no el 1 ni el 10 — de ahí el 42 % de cobertura de coches, no el
100 %. **Es un límite del ángulo onboard: desde dentro del coche 43 no se ven los otros dos.**

**Caso B — el sistema llegó al mismo sitio por otro camino.** Dijo "incidente, con indicios, sin ver
el contacto". La FIA: *NO FURTHER ACTION*. El sistema no propuso sanción. **Coincidió en el
resultado**, no en el razonamiento.

---

## Lo que este número NO dice

1. **No es una tasa de acierto.** `n = 3`. Es una descripción de lo que pasó en tres casos reales,
   con su ground truth. Cualquier porcentaje sobre tres casos es una anécdota con formato de
   estadística.
2. **No cubre la sanción.** Ver arriba: el sistema no la afirma.
3. **Los tres clips son del mismo Gran Premio.** Un solo circuito, una sola sesión, un solo tipo de
   incidente (Turn 1, salida). No dice nada sobre otros tipos.
4. **El caso C no es "un clip sin nada":** es un clip donde la FIA no registró incidente con ese
   coche. Que el modelo viera polvo es correcto; que lo contara como indicio, discutible.

---

## Qué haría falta para tener un número de verdad

**El cuello de botella no es el script, es el conjunto etiquetado.** Hace falta pasar de 3 a 10–15
casos, y la fuente ya está identificada: **los mensajes de dirección de carrera de FastF1** traen, por
carrera, el incidente, los coches implicados y la decisión final — y no los genera ningún LLM.

En una sola carrera (Azerbaiyán 2026) hay **cuatro** incidentes con coches y resultado registrados:
Turn 1 (1/10/43 → sanción), Turn 1 (41/30 → no further action), Turn 7 (coche 5, bandera amarilla) y
Turn 15 (coche 77). **De los cuatro solo hay clip de dos**, y conseguir metraje publicable es el
bloqueo real (hito 3.11).

**La vía que no depende de conseguir clips:** medir la **dimensión de clasificación y precedentes**
sobre las 45 decisiones reales que ya están en el corpus, alimentando el sistema con el `fact` de la
FIA. Con una advertencia que hay que decir en voz alta: **la taxonomía se construyó con ese mismo
vocabulario**, así que medirla contra él daría cerca del 100 % y no probaría nada. Solo tendría valor
si la entrada fuera una **paráfrasis** del `fact` —que es lo que produce un modelo de visión— y no el
texto oficial.

---

---

## D-1: de `n = 3` a `n = 45` — la dimensión de CLASIFICACIÓN (2026-10-12)

Con `n = 3` cada caso vale el 33 %: no se puede afirmar una tasa, solo describir tres casos. Las **45
decisiones reales** del corpus son una muestra 15 veces mayor, y ya estaban descargadas.

**De dónde sale la etiqueta.** Del **nombre del fichero de la FIA** (`..._car_10_-_alleged_causing_a_
collision_`): es la clasificación con la que la propia FIA archivó el asunto. **No** del campo `fact`,
que es justo el texto que se va a clasificar — sacar la etiqueta de la entrada sería escribir la
respuesta en la pregunta. Y **no** del campo `infringement`, que trae la cita legal (*"Alleged breach of
Appendix L, Chapter IV, Art 2 (d)"*), no el tipo de incidente.

### Los dos brazos, y por qué hacen falta los dos

| Brazo | Entrada | Acierto |
|---|---|---|
| **A** | el `fact` oficial | **33/45 = 73 %** |
| **B** | una observación **estilo visión, en español** | **4/45 = 9 %** *(antes del arreglo)* |

**El brazo A es CIRCULAR y así se declara.** El `fact` contiene literalmente los términos de la
taxonomía (*"Car 10 allegedly causing a collision"*), así que ese 73 % mide que las palabras coinciden,
no que el sistema reconozca un incidente. Está ahí para que la distancia con B se vea — y esa distancia
**es** el hallazgo.

**El brazo B es el número honesto**: la entrada es lo que el sistema recibe de verdad, y el vocabulario
que la taxonomía dice cubrir en su propio comentario (*"el modelo de visión responde en español y
escribió 'golpea lateralmente', no 'colisión'"*).

### Lo que apareció: el vocabulario español no existía (BUG-042)

**4 de 45 (9 %).** Solo `causing_a_collision` tenía alias en español; las **ocho** categorías restantes
solo reconocían el inglés de los documentos oficiales. Los fallos son concretos y visibles:

| La descripción decía | El alias esperaba |
|---|---|
| "se **tocaron** las ruedas" | `toc[oó] (las )?rueda` — solo singular |
| "entran en **contacto**" | *(excluido a propósito)* |
| "**banderas azules**" | `blue flag` |
| "**carril de boxes** a 85,9 km/h" | `pit lane speeding` |
| "se **salió de la pista** con ventaja" | `off track.*advantage` |
| "se **interpuso**… le **dificultó** el avance" | `impedir`, `obstruir` |

### Y aquí está la parte que hay que contar bien

Se completó el vocabulario español y el conjunto A pasó a **42/43 = 98 %**. **Ese número es optimista y
se etiqueta como tal**: los alias se dedujeron *de ese mismo conjunto*.

Para comprobarlo se generó un **segundo conjunto independiente** (`--conjunto b`, otro encargo al
modelo) y se midió **sin tocar nada después**:

| Conjunto | Acierto |
|---|---|
| **A** — el que se usó para deducir los alias | 42/43 = **98 %** |
| **B** — validación independiente | 31/41 = **76 %** |

**La diferencia es la medida del sobreajuste, y sin el conjunto B no se habría visto.** El arreglo
generaliza en parte, no del todo: siguen faltando formas verbales que nadie había escrito antes
(*"ralentizó innecesariamente al coche 18"* → `impeding`), y 2 de los 10 fallos son **fragmentos de
generación** (*"En la curva 1"*), que no son fallos de clasificación.

**No se ajustó nada más después de mirar el conjunto B**, a propósito: hacerlo lo convertiría en un
conjunto de entrenamiento y la validación dejaría de valer. Cerrar los huecos que quedan exige un
**tercer** conjunto que nadie haya visto.

### Lo que este número dice y no dice

- **Dice:** sobre 45 decisiones reales, con una descripción física en español como entrada, la
  clasificación acierta **76 %** en un conjunto que el arreglo no vio.
- **No dice** nada del camino visual: la entrada de B la generó un modelo de texto a partir del `fact`,
  no de píxeles. Es un sustituto de la observación real, y hay que decirlo.
- **No dice** nada de la detección (¿hubo incidente?): aquí se da por hecho que lo hubo, porque la
  decisión existe.

### D-1 (bis): la DETECCIÓN medida con n = 9, no con n = 3 (2026-10-13)

Se añadieron al conjunto los **6 incidentes de la sprint de Singapur** que caen dentro del vídeo
(`S1`–`S6`), con el ground truth leído de `race_control_messages` — la hora, los coches y lo que la FIA
dijo de cada uno. Con eso el conjunto pasa de 3 a **9 casos**.

| Dimensión | Resultado | n |
|---|---|---|
| **Detección** (¿hay algo que revisar?) | **8/9 = 89 %** | 9 |
| **Detección estricta** (¿afirma contacto?) | **1/9 = 11 %** | 9 |
| Categoría | 1/4 = 25 % | 4 |
| **Coches implicados** | **10 % de cobertura** | 8 |

**Y aquí está el valor de ampliar la muestra, en la comparación con lo que se publicaba con `n = 3`:**

| Dimensión | `n = 3` | `n = 9` | |
|---|---|---|---|
| Detección | 2/3 = 67 % | **8/9 = 89 %** | sube |
| Detección estricta | 1/3 = 33 % | **1/9 = 11 %** | **baja a un tercio** |
| Categoría | 1/1 = **100 %** | **1/4 = 25 %** | **el 100 % era un caso** |
| Coches | 42 % | **10 %** | **baja a un cuarto** |

**Tres de las cuatro dimensiones estaban sobrevaloradas con `n = 3`.** La de categoría es la más clara:
un `1/1` publicado como "100 %" era **un solo caso**, y con cuatro se queda en el 25 %. No es que el
sistema empeorara: es que **la muestra anterior no sostenía el número**.

**La distancia 89 % ↔ 11 % es el hallazgo, y es enorme.** El sistema señala que hay algo que revisar en
8 de 9, pero solo **afirma contacto** en 1. Es el precio —y el valor— del campo `indicios`: "no pasó
nada" y "pasó algo y no veo el golpe" son hallazgos distintos, y el segundo **no es un fallo**.

**Los coches caen a 10 %, y en los 6 casos de Singapur a 0 %.** No es ruido: en los clips de Singapur el
overlay no trae números de coche (solo `LAP n/20`), y son cámaras a bordo — la información **no está en
la imagen**. Un sistema que inventara los números daría un porcentaje mejor y sería peor.

### Una precisión a mi propio número anterior

En la sección 10 se midió que **los fotogramas cubren el incidente 6/6** con el dato. Hay que precisarlo:
cubren **la hora que la FIA reportó**, que es la del mensaje **`NOTED`** — y los `NOTED` se escriben
**después** del hecho. En el caso de los McLaren el clip de 30 s muestra a Piastri **fuera del coche**
("PIA Out"), o sea las consecuencias, no el contacto.

Así que el número correcto es: *los fotogramas cubren el instante que la FIA publica*. Que ese instante
sea el del contacto es otra cosa, y **el margen de 15 s hacia atrás del corte es lo que absorbe la
diferencia**. Queda dicho, no escondido.

### Y un fallo del instrumento, otra vez

El informe decía `sin_veredicto: 1` **sin decir cuál ni por qué**. Ese caso era **S6 (los McLaren)**, y
el fallo fue **transitorio**: al repetir el análisis funciona. Un informe que cuenta los fallos y no los
identifica obliga a buscarlos a mano — y el que se pierde es justo el que importa.

---

### Cómo se reproduce

```bash
uv run python scripts/evaluar_clasificacion.py                # conjunto A
uv run python scripts/evaluar_clasificacion.py --conjunto b   # validación independiente
```

Las observaciones se cachean (`data/outputs/eval_clasificacion_observaciones{,_b}.json`): la segunda
ejecución es instantánea y no vuelve a pagar 45 llamadas.

---

## Cómo se reproduce

```bash
# 0,7 s con la caché poblada; la primera vez, ~2 min (una llamada al modelo por clip)
uv run python scripts/evaluar_steward.py

# Ignorando la caché (vuelve a llamar al modelo)
uv run python scripts/evaluar_steward.py --forzar
```

El detalle por caso queda en `data/outputs/evaluacion_steward.json`.

**Que el número se pueda volver a producir es parte del número.** Un porcentaje que solo se puede
citar no es una medición: es una captura de pantalla.
