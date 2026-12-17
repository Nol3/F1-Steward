# 🏁 Roadmap de Aprendizaje: IA Aplicada a la Fórmula 1
### *De RAG con Reglamentos de la FIA a Agentes de Telemetría con FastF1 y LangGraph*

> **Qué es este documento.** Es el **plan del proyecto y su fuente de verdad**: qué se construye,
> en qué orden, por qué, y **qué queda pendiente** (ver la sección *TRABAJO PENDIENTE*, al final del
> índice). Vive versionado **aquí dentro**, con el código, para que no existan dos copias que puedan
> contradecirse.
>
> **Para retomar el trabajo, empieza por esa sección**: tiene el estado medido y la lista de lo que
> falta, marcando lo que está bloqueado en una decisión de una persona y lo que no.

> **Actualización 2026-12-17 — documento histórico de aprendizaje.** El estado operativo, el
> backlog priorizado y el handoff para nuevas sesiones viven en
> [`roadmap_f1_steward.md`](roadmap_f1_steward.md) (producto, calidad, benchmark y SEO de
> F1-Steward) y [`roadmap_portfolio.md`](roadmap_portfolio.md) (portfolio). Las cifras y los hitos
> de este documento se actualizaron el 16–17/12/2026; referencias antiguas (466 tests, estado a
> 2026-10-11) son históricas y no deben usarse como estado actual.



Este roadmap está diseñado para dominar el ecosistema de LLMs (**LangChain**, **LlamaIndex**, **LangGraph**) y herramientas de observabilidad/evaluación (**LangSmith**, **Langfuse**) aplicados directamente a datos reales de **Fórmula 1**.

---

## 📌 Índice del Roadmap

> **▶ [TRABAJO PENDIENTE — estado a 2026-10-11](#-trabajo-pendiente--estado-a-2026-10-11)** ←
> **empieza por aquí.** Es la fuente de verdad de lo que queda; los hitos de abajo son su detalle.

0. [Auditoría de la Idea: Riesgos y Decisiones Clave](#-auditoría-de-la-idea-riesgos-y-decisiones-clave)
1. [Fase 0: Preparación del Entorno y Fuentes de Datos F1](#-fase-0-preparación-del-entorno-y-fuentes-de-datos-f1)
2. [Proyecto 1: FIA Virtual Steward — RAG Híbrido & Observabilidad Dual](#-proyecto-1-fia-virtual-steward--rag-híbrido--observabilidad-dual)
3. [Proyecto 2: F1 Race Engineer — Agente Autónomo de Telemetría y Estrategia](#-proyecto-2-f1-race-engineer--agente-autónomo-de-telemetría-y-estrategia)
4. [Calendario de Trabajo Sugerido (7 Semanas)](#-calendario-de-trabajo-sugerido)
5. [Auditoría de Cierre: lo que el plan no preveía](#-auditoría-de-cierre-lo-que-el-plan-no-preveía)
6. [Fase 2: Proyecto 3 — Steward Forense (análisis visual de incidentes)](#-fase-2-proyecto-3--steward-forense-análisis-visual-de-incidentes)
7. [Fase 3: de "funciona" a "demuestra que funciona" (lo que falta para el post)](#-fase-3-de-funciona-a-demuestra-que-funciona-lo-que-falta-para-el-post)
8. [Fase 4: el pack de QA (de "proyecto que funciona" a "proyecto que se puede auditar")](#-fase-4-el-pack-de-qa-de-proyecto-que-funciona-a-proyecto-que-se-puede-auditar)
9. [Mejoras recomendadas (ordenadas por retorno)](#-mejoras-recomendadas-ordenadas-por-retorno)

> **Implementado:** el código, las mediciones y los hallazgos viven en [`F1/`](../) —
> ver [`README.md`](../README.md) para el resumen ejecutivo y los resultados medidos.

---

## 🎬 PLAN DE DEMO — qué enseñar para presentarse a F1 / FIA

> **Escrito el 2026-10-13, tras la auditoría (`docs/auditoria.md`).** Esta sección manda sobre las demás:
> si hay discrepancia sobre qué hacer primero, gana esto.

### La regla que lo ordena todo

**No hace falta más producto. Hace falta que lo que ya existe se pueda VER.** El proyecto tiene 466 tests,
43 defectos reales, un pack de QA completo y tres productos que funcionan; lo que no tiene es **un sitio
donde un desconocido lo vea funcionando en tres minutos sin instalar nada**. Todo lo de abajo se ordena
por eso.

### Lo que se enseña, y en qué orden

| # | Qué | Dónde vive | Estado |
|---|---|---|---|
| 1 | **El expediente de un incidente real, firmado** — clip → fotogramas anotados → afirmaciones con su fotograma → artículos verificados → sanción como reparto → firma | `data/outputs/expedientes/` | ✅ existe, falta publicarlo |
| 2 | **El GIF de la demo** (2–3 min): preguntar al reglamento y ver la cita; el agente de telemetría con su gráfico; el incidente → expediente | `docs/demo/` | ⚠️ **1 GIF viejo (30/09) y de solo telemetría** |
| 3 | **El pack de QA**, abierto en la entrevista: plan, 43 defectos, trazabilidad, **user journeys**, cobertura | `docs/qa/` | ✅ existe |
| 4 | **El badge verde del CI** | GitHub Actions | ❌ **no hay remoto: el CI nunca se ha ejecutado** |
| 5 | **Los números que se pueden comprobar** — el README dice 545 tests, y hay un script que lo comprueba | `scripts/qa/verificar_numeros.py` | ✅ hecho hoy |

### Lo que falta, y quién lo desbloquea

| | Qué falta | Quién | Por qué no lo puedo hacer yo |
|---|---|---|---|
| **B-1** | **Publicar el repositorio** (remoto + visibilidad) | 🔒 **tú** | Es una decisión de exposición, no técnica. Desbloquea el CI, el badge y el punto 4. |
| **B-2** | **Decidir qué metraje es publicable** | 🔒 **tú** | Los clips que hay llevan marca de agua de una re-subida. Sin eso no hay GIF ni vídeo. |
| **B-3** | **El clip nuevo** (lo traes tú) | 🔒 **tú** | La detección visual está a `n = 9`; un caso más no cambia la conclusión, pero un clip de una cámara que SÍ vea el contacto sí. |

### El mapeo con la oferta, responsabilidad por responsabilidad

Esto es lo que hay que tener a mano en la conversación: **cada línea de la oferta y el artefacto que la
respalda.** Lo que no está respaldado, se dice.

| Responsabilidad de la oferta | Artefacto | Estado |
|---|---|---|
| Test Design & Execution (functional / regression / exploratory / smoke) | smoke suite (30, en 4 s), `docs/qa/test_plan.md` §5.3 con la técnica y **el defecto real que cazó cada una**, 5 sesiones exploratorias con carta | ✅ |
| **Requirements Traceability** | `docs/qa/traceability_matrix.md` — 35 requisitos → criterio → test, **incluidos los huecos** | ✅ |
| **Core User Journeys** | `docs/qa/user_journeys.md` — 6 recorridos de punta a punta con criterio de aceptación y **el fallo silencioso que cada uno protege** | ✅ **hecho hoy** |
| Defect Lifecycle (log, triage, fix, verify, prevent) | `docs/qa/defect_register.md` — **43 defectos, 43 con entrada**, formato Jira, y el test de regresión declarado caso por caso | ✅ |
| Smoke / regression como puerta de release | `tests/test_smoke.py` como paso propio del CI | ✅ |
| CI / Governance & Reporting | `.github/workflows/ci.yml` — 7 pasos, incluido el de que **los números de los documentos sean ciertos** | ⚠️ existe, **sin ejecutar nunca** (B-1) |
| UAT & Accessibility (WCAG) | `docs/qa/accessibility_review.md` — contraste medido, color, `alt`, automatizado en 4 tests | 🟡 parcial (encabezados y idioma a mano) |
| Performance & Quality Monitoring | latencia por fase, coste por análisis, caché (1m16s → 0,04 s), **suelo de facturación medido** | ✅ |
| Release & Live Support | — | ❌ **no cubierto**: es soporte en directo sobre productos en producción, y eso no se simula |
| Test Management (**Testmo**), Device Lab (**TestFlight**, **Firebase**) | — | ❌ **no cubierto**: son herramientas de la casa. Se dice en la entrevista y se pregunta por ellas. |

### Los huecos declarados (y por qué no se tapan)

- **Los productos no son los suyos.** La oferta es sobre `F1.com`, la app, F1 TV, Fantasy. Este proyecto
  es datos de la FIA, telemetría e incidentes. Lo que se transfiere es **el oficio**: cómo se diseña un
  test que cazaría un fallo concreto, cómo se registra un defecto que se pueda arreglar, y cómo se
  demuestra que un número es cierto. Decirlo así es más creíble que fingir que es lo mismo.
- **La muestra es `n = 9`, no cientos.** Se publica con el `n`, y con la advertencia de que **tres de las
  cuatro dimensiones estaban sobrevaloradas cuando `n` era 3** — que es, en sí, el mejor argumento sobre
  por qué una muestra pequeña no se publica sin decirlo.
- **No hay usuarios reales.** No es un producto con tráfico: es un sistema evaluado contra ground truth
  de la FIA. Se declara.

### El orden de trabajo, con criterio de salida

1. **B-1 · Publicar el repo** *(tú)*. **Salida:** el CI corre una vez y el badge está verde. Sin esto,
   todo lo demás es difícil de enseñar.
2. **B-2 · Material publicable** *(tú)*. **Salida:** un GIF de 2–3 min con los tres productos. Es el
   punto 2 de "lo que se enseña".
3. **Cerrar los dos huecos de cobertura que sí son míos** *(yo)*: `graph.py` (64,1 %, el agente) y la
   **cobertura por ramas** — un `else` sin ejecutar es justo lo que protege la regla de datos.
4. **Índice de scripts** *(yo)*: 41 scripts y 6 que no nombra nadie — indescubribles para quien llega.
5. **B-3 · El clip nuevo** *(tú)*, cuando lo tengas: un caso más de detección, y sobre todo **una cámara
   que vea el contacto**, que es el límite que hoy no se puede arreglar con lo que hay.

**Lo que NO hay que hacer:** añadir producto. El sistema ya funciona de punta a punta; lo que falta es
que se vea.

---

## 🎯 TRABAJO PENDIENTE — estado a 2026-10-14

> **Esta sección es la fuente de verdad de lo que queda.** Los hitos de abajo tienen su detalle
> técnico, pero si hay discrepancia, manda esta lista: es la que se revisa antes de empezar.
>
> **Resumen: 29 tareas abiertas de 135** (106 hechas). De ellas, **3 bloquean la demo y están
> bloqueadas en una decisión tuya** (marcadas 🔒); **una cuarta la bloquea el tamaño del conjunto
> etiquetado**, y es la de más retorno. El resto es trabajo mío.
>
> *(El recuento se cuenta de las casillas `[ ]`/`[x]` de este fichero y lo comprueba
> `scripts/qa/verificar_numeros.py`: un número escrito a mano se queda viejo en silencio.)*

### Dónde estamos (medido, no estimado)

| | |
|---|---|
| Tests | **545 en verde** · smoke suite **30 en ~4 s** (medido 3,7–4,9 s) · `ruff` en **0 avisos** |
| Cobertura | **76,97 %** con umbral declarado de 70 % |
| Defectos | **38 levantados, 38 cerrados, 0 abiertos** |
| Coste por análisis | **$0,0031–0,0045** por incidente (media $0,0038, 5 análisis medidos) |
| Latencia | **63–181 s** en frío (media 113 s) · **0,04 s** con caché |
| Acierto | **Detección 8/9** · **Categoría 1/4** · **Coches 10 %** · `n = 9` |
| Git | Repo limpio (sin ficheros sin trackear). Historial: `git log` |

**Lo que ya funciona de punta a punta:** clip → fotogramas → observación con límites declarados →
categoría → artículos citados y **verificados** → sanción propuesta (como reparto) → **firma humana**
→ expediente **markdown + JSON + PDF** con la tira anotada y **prueba por afirmación**.

---

## 📌 LO QUE TRAES MAÑANA: un clip nuevo de un contacto

**Esto va primero porque es lo único con fecha.** Es el caso que más falta hace: el conjunto
etiquetado tiene **3 casos y solo 2 con incidente**, y el control negativo (Antonelli) es el único
que **falla**. Un contacto nuevo ataca justo la dimensión más débil.

### Qué hacer con él, en orden

1. **Guardarlo en `data/incidentes/`** con nombre `caso_D_<piloto>_<dorsal>.mp4`. El nombre importa:
   los casos se referencian así en el conjunto etiquetado.
2. **Analizarlo y ver el resultado en bruto:**
   ```bash
   uv run python scripts/analizar_incidente.py data/incidentes/caso_D_<piloto>_<dorsal>.mp4 --reglamento
   ```
   Tarda ~95 s la primera vez (una llamada al modelo) y **0,04 s después**.
3. **Sacar el ground truth de la FIA, no del modelo.** Es el paso que no se puede saltar:
   ```bash
   # Mensajes de dirección de carrera: incidente, coches implicados y decisión final
   uv run python -c "import fastf1; fastf1.Cache.enable_cache('data/f1_cache'); \
     s=fastf1.get_session(<AÑO>,'<GP>','R'); s.load(telemetry=False,weather=False,messages=True); \
     print(s.race_control_messages[s.race_control_messages['Message'].str.contains('INCIDENT|PENALTY',case=False,na=False)][['Lap','Message']].to_string())"
   ```
   **Necesito de ti:** el **año, el Gran Premio y la vuelta aproximada** del contacto. Sin eso no
   puedo buscar el ground truth y el caso no sirve para medir (solo para enseñar).
4. **Añadirlo a `data/processed/casos_evaluacion.jsonl`** con: `caso`, `clip`, `incidente` (true/false),
   `categoria` (**`null` si la FIA no la dio** — no se puede fallar una pregunta que nadie hizo),
   `coches` (los que dice la FIA), `sancion`, `fuente` (los mensajes exactos) y una `nota`.
5. **Re-ejecutar la evaluación** y ver si el número se mueve:
   ```bash
   uv run python scripts/evaluar_steward.py
   ```
6. **Si el sistema falla, NO "arreglarlo" tocando el modelo.** Primero: ¿es un fallo del sistema o
   del instrumento? El BUG-035 de este proyecto fue exactamente eso — la evaluación medía mal y
   parecía un fallo del producto. Se comprueba **leyendo la salida en bruto** del modelo, no la tabla.

### Lo que este clip puede aportar, según lo que muestre

| Si el clip muestra… | Mide… | Por qué vale |
|---|---|---|
| **Contacto dentro del encuadre** | Detección + categoría | Es la dimensión donde el sistema acierta (caso A) — confirma o desmiente |
| **Contacto fuera del encuadre** | El campo `indicios` | Es **el caso B**, y es donde el sistema dijo "no concluyente" con razón |
| **Nada (control negativo)** | Falsos positivos | Es **el caso C, el que falla**. Otro negativo diría si es un fallo sistemático o un caso suelto |
| **Un contacto con sanción clara** | La sanción propuesta | Hoy no se evalúa (el sistema da un reparto). Con más casos se podría empezar a mirar |

---

## 🔒 Bloqueado en una decisión tuya (3)

### 🔒 P-1 · Material publicable para la demo *(hito 3.11)*

**El bloqueo:** los clips que hay son **re-subidas de la retransmisión** (marca de agua
`me/Santuario_F1`). Publicarlos en LinkedIn es un strike de copyright.

**Las tres vías, con lo que cuesta cada una:**

| Vía | Qué implica | Coste | Realismo |
|---|---|---|---|
| **1. Grabación propia en simulador** | iRacing / Assetto Corsa / F1 25, repetir un toque | 1–2 h tuyas | Alto, y **es material tuyo** |
| **2. Reconstrucción sintética** | Ya está construida (`reconstruccion.py`, hay 2 GIFs en `data/outputs/reconstrucciones/`) | **0 h**, ya existe | Esquemático (vista cenital), pero demuestra que generas los datos que no puedes usar |
| **3. Clip CC con atribución** | Buscar metraje libre | 1 h | Variable |

**Lo que necesito de ti:** elegir una. **Recomiendo la 2 para empezar hoy mismo** (no cuesta nada) y
la 1 si quieres el vídeo de 2–3 min con metraje realista.

**Tarea técnica pendiente, haga lo que haga:** un **script de verificación previa** que compruebe
(a) que el clip no lleva marca de agua conocida, (b) que la resolución permite distinguir un contacto,
y (c) que la duración está en el rango útil. Hoy eso se mira a ojo.

### 🔒 P-2 · El vídeo de demo (2–3 min, guion fijo) *(hito 3.15)*

**El bloqueo:** lo grabas tú. Pero **ahora es viable en directo**: con la caché, un clip ya analizado
responde en **0,04 s**, así que se puede enseñar el sistema de verdad sin fingir tiempo real. Para un
clip nuevo hay que esperar ~95 s **y se dice en la demo** (el roadmap prohíbe fingir tiempo real).

**El guion ya está escrito** en el hito 3.15: vídeo → extracción de fotogramas → observación **con lo
que NO puede determinar** → artículos citados → sanción propuesta → **aprobación humana** → expediente.

**Un detalle que no hay que olvidar:** en la demo hay que **enseñar la corrección humana**, no solo el
resultado final. Es lo que distingue "apoyo al triaje" de "acusación automática", y es el argumento
más fuerte del proyecto.

### 🔒 P-3 · El badge de CI *(hito 4.7)*

**El bloqueo:** el repo no tiene remoto. El workflow **ya está escrito y validado**
(`.github/workflows/ci.yml`): lint + suite + smoke como paso propio. Se dispara solo en cuanto se
suba. Un badge apuntando a un repo que no existe es una imagen rota, no una verificación.

---

## ✅ Desbloqueado — lo puedo hacer yo (sin ti)

Ordenado por retorno. **El orden importa: los tres primeros son los que mueven la aguja.**

### D-1 · Ampliar el conjunto etiquetado a 10–15 casos *(hito 3.10)* — ✅ **HECHO por la vía sin clips (n = 45)**

**Resultado (2026-10-12).** Medida la dimensión de **clasificación** sobre las **45 decisiones reales**,
con la etiqueta sacada del **nombre del fichero de la FIA** (independiente del texto que se clasifica):

| Brazo | Entrada | Acierto |
|---|---|---|
| A | el `fact` oficial *(circular, se declara)* | 33/45 = **73 %** |
| B | observación **estilo visión, en español** | 4/45 = **9 %** → **31/41 = 76 %** tras el arreglo, en un conjunto independiente |

**Encontró BUG-042:** la taxonomía declaraba vocabulario "en los DOS idiomas" y en la práctica **solo
una de diez categorías** tenía español. El resto solo reconocía el inglés oficial — que es la entrada
circular. Completado el vocabulario, y **validado con un segundo conjunto generado aparte** (98 % en el
conjunto del que salieron los alias, 76 % en el independiente: la diferencia *es* el sobreajuste).

**Lo que queda de D-1:**
- [x] `n ≥ 10` con acierto por dimensión y **los fallos publicados** → 45 casos, tabla por categoría.
- [ ] **Cerrar los huecos que quedan** (`"ralentizó innecesariamente"` → `impeding`, y otros): exige un
  **tercer conjunto que nadie haya visto**, porque ajustar sobre el B lo convertiría en entrenamiento.
- [x] **Medir la dimensión de PRECEDENTES** (la otra que pedía este punto): ver abajo. → **Medido sin LLM (45/45)**: `precedentes()` devuelve las decisiones correctas, contrastado contra la etiqueta independiente del nombre del fichero (ver más abajo).
- [x] **La detección, medida con clips reales** (sprint de Singapur 2026, 7 incidentes de la FIA):
  **el detector de telemetría no resuelve esto**. 402 candidatos para 6 incidentes reales, precisión
  0,5 %, y con el filtro de frescura **0/6 de recall**. Causa: **las posiciones están congeladas el
  59,5 % de mediana** (en Azerbaiyán, 30,8 %), así que las distancias se calculan entre datos
  repetidos. Detalle en `docs/hallazgos_deteccion_singapur.md`.
- [x] **La detección VISUAL, medida con `n = 9`** ✅ *(2026-10-13)*: los **6 incidentes de la sprint**
  añadidos al conjunto (ground truth de `race_control_messages`). Y aquí está el valor de ampliar la
  muestra:

  | Dimensión | `n = 3` | **`n = 9`** |
  |---|---|---|
  | Detección (¿hay algo que revisar?) | 2/3 = 67 % | **8/9 = 89 %** |
  | Detección estricta (¿afirma contacto?) | 1/3 = 33 % | **1/9 = 11 %** |
  | Categoría | 1/1 = **100 %** | **1/4 = 25 %** |
  | Coches implicados | 42 % | **10 %** |

  **Tres de las cuatro dimensiones estaban sobrevaloradas con `n = 3`** — el "100 %" de categoría era
  **un solo caso**. No es que el sistema empeorara: es que la muestra anterior no sostenía el número.
  Los coches caen al 10 % porque en los clips de Singapur **no hay números de coche en pantalla**; un
  sistema que los inventara daría mejor porcentaje y sería peor. La distancia 89 % ↔ 11 % es el precio
  (y el valor) del campo `indicios`.
  - [x] **Arreglar la SELECCIÓN de la ventana en vídeo** ✅ *(2026-10-12)* — **con el dato que ya se
    tenía**: el clip se corta alrededor de la hora de la FIA, así que el incidente está a una distancia
    conocida del inicio, y el análisis buscaba el pico **en todo el clip**. `cortar_incidentes.py`
    ahora **escribe** dónde está (`<clip>.json`) y `analizar_incidente.py` lo lee solo.
    **Medido sobre los 6 incidentes de la sprint: los fotogramas del modelo cubrían el incidente
    2/6 (33 %) sin el dato → 6/6 (100 %) con él.** Y en el clip largo de los McLaren, 62,5 s de error
    → 2,7 s.
    - **Precisión a ese número**: los fotogramas cubren **la hora que la FIA publica**, que es la del
      mensaje `NOTED` — y los `NOTED` se escriben **después** del hecho. En el clip de los McLaren se ve
      a Piastri **fuera del coche** ("PIA Out"): las consecuencias, no el contacto. El margen de 15 s
      hacia atrás del corte es lo que absorbe la diferencia, y queda dicho en vez de escondido.
    - **Dos discriminadores locales probados y REFUTADOS** (quedan escritos para no repetirlos): la
      *extensión* del cambio (correlación 0,90 con la diferencia media: son la misma medida) y la
      *forma temporal* del pico (un corte sería aislado; medido a 1 fps, de los 8 picos mayores 3
      aislados y 5 acompañados, mezclados sin orden).
    - **Y una lección de método**: la primera versión se midió por la VENTANA, que contenía el
      incidente 5/6 — parecía bien. La medida correcta son los **fotogramas**, que solo lo cubrían 2/6.
      Medir la ventana era medir lo que no importa.
  - [ ] **Pedir la cámara correcta**: con la a bordo de uno de los coches implicados el contacto no se
    ve. Es lo que hace falta para que el análisis visual tenga algo que mirar.

**La dimensión de PRECEDENTES, medida sin LLM (2026-10-12).** `precedentes()` selecciona las decisiones
de una categoría usando `categoria_de_decision()`, que lee el **`fact`**. Contrastado contra la etiqueta
del nombre del fichero (independiente), **coincide en 45/45**: el corpus oficial está bien etiquetado y
los precedentes que se devuelven son los correctos. *(Es el único punto del sistema donde leer el `fact`
es legítimo: aquí el `fact` es el documento, no la entrada del clasificador.)*

---

### D-1 (detalle original) · Ampliar el conjunto etiquetado a 10–15 casos *(hito 3.10)*

**Por qué es el primero:** hoy el número es `n = 3`, y con `n = 3` cada caso vale el 33 %. **No se
puede afirmar una tasa de acierto, solo describir tres casos.** Es el cuello de botella real del
proyecto, no el código.

**La fuente ya está identificada y no la genera ningún LLM:** los mensajes de dirección de carrera de
FastF1 traen, por carrera, el incidente, los coches y la decisión final. **En una sola carrera
(Azerbaiyán 2026) hay 4 incidentes registrados** y solo hay clip de 2:

| Incidente (Azerbaiyán 2026) | Coches | Decisión FIA | ¿Hay clip? |
|---|---|---|---|
| Turn 1, vuelta 38 | 1 (NOR), 10 (GAS), 43 (COL) | 10 s al 43 (revisada a 5 puestos) | ✅ caso A |
| Turn 1, vuelta 40 | 41 (LIN), 30 (LAW) | No further action | ✅ caso B |
| Turn 7, vuelta 41 | 5 (BOR) | Yellow flag infringement | ❌ |
| Turn 15, vuelta 51 | 77 (BOT) | Investigado tras la carrera | ❌ |

**Cómo ampliarlo sin clips nuevos (vía que no depende de P-1):** medir la dimensión de
**clasificación y precedentes** sobre las **45 decisiones reales** que ya están en el corpus,
alimentando el sistema con el `fact` de la FIA.

> ⚠️ **Con una advertencia que hay que decir en voz alta:** la taxonomía se construyó **con ese mismo
> vocabulario**, así que medirla contra él daría cerca del 100 % y **no probaría nada** — la respuesta
> está escrita en la pregunta. Solo tendría valor si la entrada fuera una **paráfrasis** del `fact`
> (que es lo que produce un modelo de visión), no el texto oficial.

**Criterio de salida:** una tabla con `n ≥ 10`, el acierto por dimensión y **los casos donde falla,
con su explicación**. Los fallos publicados valen más que los aciertos presumidos.

### D-2 · Anotación de movimiento en los fotogramas *(hito 3.12)* — ✅ **HECHO (la parte honesta)**

**Resultado:** `case_file.tira_de_fotogramas` dibuja una **banda de movimiento** bajo cada fotograma,
sacada de `Fotograma.movimiento` (diferencia media de píxeles entre fotogramas consecutivos), con el
**pico marcado en ámbar**. 10 tests en `tests/test_tira_anotada.py`, verificados **a nivel de píxel**
(no se puede ver la imagen, así que se comprueba el color y la altura de cada barra).

**La decisión de fondo, y es la razón de que esto sea una mejora y no un adorno:** la línea de
movimiento sale de **restar píxeles**. Es determinista, local y gratis — **un dato, no una opinión del
modelo**. Una flecha de "por dónde se movió el coche" habría que preguntársela a un modelo que se ha
medido que **se inventa incidentes**; una barra que viene de una resta **no puede inventarse nada**.
Se dibuja lo que se midió.

**Accesibilidad:** los dos colores nuevos se midieron **antes de commitear** (azul 7,58:1, ámbar
11,52:1) y se añadieron al test de contraste parametrizado. La regla: **si se dibuja en la imagen,
está en el test de contraste**.

- [x] **Resaltar los indicios** — ✅ **HECHO**. Los fotogramas que señalan los indicios se marcan
  **en verde** (`Expediente.instantes_senalados()`), y **solo los sustentados**: `pruebas.py` ya
  comprueba que el instante citado corresponda a un fotograma real, así que un indicio que cita un
  instante que no se envió **no se marca**. Señalar en la imagen algo que no se puede comprobar
  convertiría la anotación en una afirmación sin prueba — justo lo que el informe evita en el texto.

  Verificado con el caso C real: **6.120 píxeles verdes** marcando los indicios y **0 rojos**, porque
  ese clip no tiene contacto declarado. Que es exactamente lo que debe pasar: el sistema dijo "hay
  indicios pero no veo el golpe", y la imagen lo enseña sin afirmar más.

**Estado de D-2: cerrado.** La tira ahora lleva la línea de movimiento (medida), el pico, el contacto
declarado y los indicios sustentados. **Todo lo que aparece en la imagen es un dato o una afirmación
del informe; nada es una invención.**

**Lo que NO se va a hacer, y por qué:** **recuadros por coche**. Los `coches_implicados` son
descripciones de texto ("Alpine azul/rosa con dorsal 43"), no coordenadas. Pedirle coordenadas a un
modelo que **se ha medido que se inventa incidentes** produciría recuadros fabricados: una imagen que
*parece* prueba y no lo es. Se cambió una prueba visual que mentiría por una comprobación que no puede
mentir (`pruebas.py`, ya hecho).

**Criterio de salida:** una tira donde se vea el movimiento y donde los indicios estén señalados, y
que la anotación **no afirme nada que el sistema no afirme**.

### D-3 · Test de regresión de coste en la suite *(hito 3.8)* — ✅ **HECHO, y encontró un defecto**

**Resultado:** `tests/test_presupuesto.py`, **40 casos** (uno por cada modelo de la tabla de precios,
parametrizados: si mañana se añade un modelo más caro, aparece como un caso nuevo que falla en vez de
colarse).

**Y el test falló en la primera ejecución**, contra código que llevaba semanas puesto y nunca se había
quejado. **BUG-037**: el presupuesto se llamaba *"techo de gasto"* y **no acotaba el gasto**.

- Comprobaba **lo ya gastado**, nunca lo que la siguiente llamada *puede* gastar. Con `gastado_usd = 0`
  en la primera llamada, el guardarraíl **no podía saltar bajo ninguna circunstancia** — y esa es
  justamente la llamada más cara.
- Medido sobre la tabla real: **una sola llamada superaba el techo de $0,05 con 13 de los 31 modelos**.
  Con `kimi-k3`, **$0,24 — 4,8 veces el techo**.
- **Causa raíz:** dos presupuestos que debían acotarse mutuamente eran **números independientes**.
  `max_usd` estaba en dólares y `max_tokens_salida` en tokens, y nada los ataba: el techo en dinero no
  veía el presupuesto en tokens, y el de tokens no sabía cuánto cuesta un token.
- **Arreglo:** `agotado(coste_peor_caso)` incluye el peor caso de la llamada siguiente, y
  `tokens_asequibles(modelo)` **deriva el límite de tokens del dinero que queda** (descontando también
  la entrada, porque contar solo la salida dejaba el total un poco por encima — el mismo error,
  cometido por el arreglo).

**Por qué importa más de lo que parece:** el README declara el coste medido ($0,0031–0,0045). Con este
defecto, un cambio de modelo podía multiplicar el coste real **por dos órdenes de magnitud** mientras
el guardarraíl informaba de que todo estaba bajo control. **Un número equivocado avalado por un
guardarraíl es peor que no tener guardarraíl.**

**Criterio de salida:** cumplido. Un proyecto que vigila su coste con un test lo demuestra — y este
test demostró algo el primer día.

### D-4 · Fijar la resolución en el suelo de facturación *(hito 3.13)* — ✅ **HECHO, medido**

**Resultado:** `scripts/medir_suelo_facturacion.py`, medido contra el proveedor real **con la
configuración actual** (7 fotogramas):

| Resolución | MP | Tokens de ENTRADA facturados |
|---|---|---|
| 1280×720 | 0,9216 | **4.087** (3× más, sin aportar nada) |
| **640×360** | **0,2304** | **1.385** ← el que se usa |
| 320×180 | 0,0576 | **1.385** (idéntico) |
| 160×90 | 0,0144 | **1.385** (idéntico) |

**El suelo existe y está confirmado:** por debajo de 0,23 MP **no se ahorra nada** — enviar menos
píxeles no abarata la llamada, solo pierde detalle. Y `RESOLUCION_TRABAJO` ya estaba en él.

**Lo que hizo falta arreglar de verdad:** la medición que justificaba el suelo era de **4 fotogramas**
(900 tokens) y el pipeline hoy envía **7–12**. Se rehízo con la configuración real (1.385 tokens) antes
de dar el suelo por bueno — el mismo caso que el coste: **un número medido caduca sin avisar**.

**Criterio de salida:** cumplido, con el comentario en `frames.py` explicando por qué no se baja más.

> **Nota de método:** la primera ejecución de la sonda falló con **HTTP 400 (MissingSessionID)** — el
> proveedor exige la cabecera `x-opencode-session`. Y la segunda falló porque pedía la respuesta
> completa del modelo (`finish_reason=length` con 200 tokens). Las dos veces el script dijo **"NO HAY
> DATOS: esto no es un resultado, es una avería"** en vez de inventarse una tabla. Para medir
> facturación no hace falta la respuesta: el `usage` viene en la respuesta truncada.

### D-5 · Ingesta multimodal del corpus: los diagramas del reglamento *(REQ-20)* — 🟡 **FASE 1 HECHA, y el plan cambió**

**Resultado de la fase 1:** ver [`docs/hallazgos_figuras_reglamento.md`](hallazgos_figuras_reglamento.md).

**Lo que se verificó:**
- **Las 13 figuras existen** (el número del roadmap era correcto): 2.821 imágenes embebidas, 2.808
  repetidas, **13 por encima de 300×200 px**, todas en la sección C. **La extracción anterior había
  guardado 5** y no había script que la reprodujera. → `scripts/extraer_figuras_reglamento.py`.
- **Los planos sí son normativos**, y más de lo que decía el roadmap: **el reglamento define sus
  términos apuntando al dibujo** (*"Journal Bearing Diameter": (Appendix C3, Drawing 7) ...*).
  **10 de los 13** están citados por el texto.

**Lo que se descartó, con medición:**
- **Describir las figuras con el modelo de visión NO sirve.** Sobre el dibujo de la p223 el modelo
  devolvió *"Articles 5.6.6 and 5.6.7"* — **artículos que no existen**; el pie de página dice
  `(Articles C5.4.6, C5.4.7)`. Puede ser que el modelo leyera mal o que el plano lleve una referencia
  obsoleta: **no se puede distinguir sin ver la imagen**. Una lectura que no se puede comprobar no
  entra en el corpus — el proyecto entero está construido sobre eso.
- **Los planos no tienen cotas numéricas** (lo dijo el modelo y lo confirma el texto: los números
  están en el artículo). Una descripción solo aportaría rótulos, que es justo lo que se transcribe mal.

**El plan nuevo, más simple y verificable:**
- Indexar **el texto que cita cada dibujo**, literal del reglamento, con la ruta de la imagen en el
  metadato. Artefacto ya construido: `data/outputs/pdf_images/mapa_dibujo_articulo.json`.
- **No cambia la arquitectura**, que era el requisito: se indexa texto y se devuelve una ruta de
  imagen — el mismo patrón que ya usa el proyecto con los PNG de telemetría.
- Responde igual la pregunta del hito: se busca `X` y se devuelve **la definición literal del
  reglamento + el plano**, sin que ningún modelo describa nada por el medio.

**Fase 2 — cómo se sabe QUÉ fichero es cada dibujo** ✅ *(resuelto)*

Adjuntar la imagen exige saber qué fichero es el "Drawing 7", y **no se deduce del PDF**: no tiene
marcadores (0 entradas de índice) y el orden de las figuras dentro de una página no está garantizado.
Se estableció con una **hipótesis escrita de antemano** (cada página del apéndice contiene su par) y
comprobándola contra el **rótulo que el propio plano lleva escrito** ("Drawing N"):

| Página | Predicho | Leído |
|---|---|---|
| 220 | {1,2} | {1,2} ✅ |
| 221 | {3,4} | {3,4} ✅ |
| 222 | {5,6} | {5,6} ✅ |
| 223 | {7,8} | {7,8} ✅ |
| 224 | {9,10} | {9,10} ✅ |

**5 de 5 páginas y 10 de 10 dibujos.** Dos confirmaciones independientes. → `mapa_dibujo_fichero.json`.

> **Por qué este uso del modelo vale y el de describir no:** aquí hay **una predicción hecha antes de
> leer**. El modelo no establece el mapa, solo puede confirmarlo o refutarlo — y si se equivoca, se
> nota. Al describir una figura no hay nada contra lo que comparar.
>
> **Y un fallo propio, cazado:** la primera versión del script emparejaba por posición (`sorted()`), y
> el nombre de fichero lleva un hash, así que ese orden es **arbitrario**. Dio 4 "no coinciden" y
> concluyó que la hipótesis caía. Mirando los **conjuntos**, los 5 cuadraban. **Un falso negativo
> habría descartado un mapa que funciona.**

**Fase 2 — la integración, y qué NO se hizo**

El texto que cita los planos **ya estaba en el corpus** (medido: *"Journal Bearing Diameter"* aparece
en 1 chunk con su *"(Appendix C3, Drawing 7)"*). Así que **crear chunks nuevos no habría aportado nada
de recuperación**. Lo que falta es la imagen, así que la ingesta **adjunta la ruta del plano a los
chunks que ya lo citan**: `ingest.adjuntar_imagenes_de_planos()` → **14 chunks** con su plano.

- [x] **Adjuntar la imagen** al chunk que cita el dibujo, con la ruta en el metadato y en `RetrievedChunk`.
- [x] **Probar la recuperación**: `scripts/probar_recuperacion_planos.py` — **3 de 3** ("journal
  bearing diameter" → Drawing 7, "deck height" → 6, "top deck" → 6). **La pregunta del hito se puede
  contestar**: el sistema devuelve la definición y el plano que la define.
- [x] **Los 3 dibujos que el texto no cita**: **no se indexan**, y se declaran en vez de describirse.
  Son las figuras de las páginas **63, 88 y 130** (fuera del apéndice C3, que ocupa 220–224): el texto
  del reglamento no las referencia, así que **no hay forma de verificar qué son** ni con qué término
  se recuperarían. Indexarlas sería añadir contenido que nadie puede comprobar — el mismo criterio que
  descartó describirlas con un modelo. Las 10 que sí se citan (Drawings 1–10) están adjuntas a sus
  definiciones y probadas.

**Los dos defectos que aparecieron al probarlo** (no se buscaban; los encontró un resultado que no
cuadraba — "1 de 3"):

- **BUG-039 — 390 de 1581 chunks compartían `chunk_id`.** El troceado es por página y una página sin
  cabecera de artículo se atribuye al último visto, así que el glosario del C18 (63 páginas) generaba
  63 chunks con `C18:root:1`. **No era cosmético**: la búsqueda deduplica por `chunk_id`, así que los
  chunks que comparten id se **descartan en silencio**. Arreglado con página + secuencia por
  documento: **1712 chunks, 0 duplicados**.
- **BUG-041 — 40 chunks del apéndice llevaban un sub-artículo FALSO.** El apéndice del C18 es una
  tabla y cada fila lleva en una columna el artículo que define ese componente, solo en su línea; la
  regex de sub-artículo lo leía como una cabecera. La respuesta citaba **"Art. C12.2.7 / p. 244"** para
  texto que es la tabla del apéndice C18. Un id falso es peor que uno ausente: rankea, desplaza a los
  correctos y **parece** una cita. Arreglado exigiendo que el número pertenezca al artículo: **0 falsos**
  (eran 40), 1712 → 1672 chunks.
- **BUG-040 — las definiciones del glosario eran irrecuperables.** El C18 define 138 términos y se
  troceaba por longitud: ~2,9 definiciones por chunk, y el chunk del "Deck Height" hablaba de otras 11
  cosas. Preguntar por "deck height" **no traía el chunk que lo define ni en el top 40**. Arreglado
  troceando **por definición** (200 definiciones sueltas; la del Deck Height pasó de 2664 chars a
  **107, con su Drawing 6**).

> **Esto corrige una conclusión previa de este roadmap.** Se había escrito que indexar el mapa de
> planos "no aporta recuperación, porque las definiciones ya están en el corpus". La primera mitad era
> cierta —el texto estaba—; la conclusión no: **estar en el corpus no es ser recuperable.** Lo que se
> mide es el **puesto**, no la presencia.

**Criterio de salida (actualizado):** el mapa indexado y **la recuperación probada**, con los dibujos
no citados declarados en vez de descritos.

### D-6 · Comparación con LlamaIndex — ✅ **HECHO y verificado** *(2026-10-13)*

**Resultado:** `src/project1_llamaindex/` implementa la misma tubería (VectorStoreIndex + BM25Retriever +
QueryFusionRetriever con RRF + citation boost como `BaseNodePostprocessor`) sobre **los mismos 1672
chunks** y el **mismo embedding** multilingual, para que lo único que cambie sea el framework.

| | Recuperación (k=4, 15 casos) |
|---|---|
| LangChain, híbrido puro | 0,60 (9/15) |
| **LlamaIndex, híbrido puro** | **0,73 (11/15)** |

**Verificado por mí, no aceptado de palabra**: la suite completa en verde y el benchmark re-ejecutado da
**11/15 = 0,7333**, exactamente lo declarado.

**Lo que hace útil la comparativa no es el ganador, es el patrón de fallos**: los casos se **cruzan**
(LlamaIndex recupera `B1.6.2`, que LangChain puro perdía, y pierde `B1.6.3` y `B1.8.6`, que LangChain
acertaba) y **los dos fallan en los mismos sitios** (`B4.1.1`, `B8.2.2`). No gana nadie: el patrón es de
**nivel de abstracción**, no de framework.

**Límite declarado, no escondido:** la expansión nativa de LlamaIndex (`num_queries>1`) **no se midió** —
su capa LLM valida el nombre del modelo contra una lista blanca de OpenAI y rechaza el del plan
(`glm-5.3-flash` → *Unknown model*).

---

### D-6 (detalle original) · Comparación con LlamaIndex

**Qué:** implementar la misma tubería (ingesta + recuperación híbrida + citas) en LlamaIndex para
comparar **ergonomía y calidad de recuperación**. Es una comparativa que el roadmap se propuso y que
sigue sin hacerse.

**Criterio de salida:** la misma tabla de métricas (hit de recuperación, precisión de citas) sobre el
mismo conjunto de evaluación, y una conclusión con **lo que cada uno hace mejor**, no un ganador.

> ✅ **HECHO (12/10/2026).** Port en `src/project1_llamaindex/retriever.py` (VectorStoreIndex + BM25 +
> QueryFusionRetriever RRF + citation boost como `BaseNodePostprocessor`) sobre los **mismos 1672
> chunks y el mismo embedding multilingual**. Medido por `scripts/benchmark_llamaindex.py` (k=4, 15
> casos, determinista): **LlamaIndex puro 0,73 (11/15) vs LangChain puro 0,60 (9/15)**. Los casos se
> cruzan (LlamaIndex recupera `B1.6.2`, pierde `B1.6.3` y `B1.8.6`). **No gana nadie**: el patrón de
> fallos es de dominio (nivel de abstracción), no de framework. La expansión nativa de LlamaIndex no
> se midió: su capa LLM valida el nombre del modelo contra una lista blanca de OpenAI y rechaza el
> proveedor del plan. Detalle: `docs/hallazgos_comparativa_frameworks.md`.

### D-7 · Deudas técnicas menores, ya identificadas

| Deuda | Dónde | Por qué importa |
|---|---|---|
| ~~**`telemetry.py` al 38 % de cobertura**~~ | — | ✅ **HECHO**: `telemetry.py` pasa a **90,4 %** y la cobertura total de **73,71 % a 78,18 %** (399 tests). `tests/test_telemetry_sesion.py`, **13 tests** contra una sesión real cargada de la caché de FastF1 (4,7 s, sin red). Cubre los puntos de entrada que faltaban: `compare_telemetry`, `stint_degradation`, `session_results`, `list_drivers` y la resolución de pilotos. **Y encontró BUG-038** (3 de los 4 tools analizaban otra carrera en silencio). Si no hay caché, los tests **se saltan, no fallan** — la caché pesa 196 MB y no se versiona, y un test que falla por un dato que no se puede versionar acaba desactivado |
| **Los puntos de entrada de las tools sin probar de punta a punta** | `compare_telemetry`, `stint_degradation`, `session_results` | La lógica de debajo está probada; **el ensamblaje no**. Mismo arreglo: sesión grabada |
| **Accesibilidad a nivel de documento** | `docs/qa/accessibility_review.md` | Contraste, color y `alt` ya están automatizados (4 tests). El orden de encabezados y el cambio de idioma siguen siendo revisión manual |
| **Sin cobertura por ramas** | Todo el proyecto | La cobertura de línea puede ser del 100 % en un condicional cuyo `else` nunca se ejecutó — y los `else` son justo los que protegen la regla de datos |

---

## 🚫 Lo que NO queda pendiente (cerrado, para no repetirlo)

Estas cosas se dieron por abiertas en su momento y **ya están hechas**. Se listan porque el roadmap
las menciona en varios sitios:

- **RAG híbrido** sobre 45 PDFs, con **verificación de citas** que separa las inventadas (Hito 1.3).
- **Observabilidad dual** LangSmith + Langfuse, con la sobrecarga medida (Hito 1.4).
- **Evaluación** con 15 casos de ground truth real (Hito 1.5).
- **Agente** con 4 tools, memoria por `thread_id`, HITL y API (`/chat`, `/approve`, `/feedback`) — Hitos 2.1–2.5.
- **Detección de incidentes desde posiciones**, sin LLM (Hito 3.1) y **reconstrucción visual** (Hito 3.2).
- **Sincronización vídeo↔telemetría automática**, con desfase 2902,7 s ± 9 s y **negativa a inventar una pendiente** (Hito 3.9).
- **Aprobación humana real** del expediente, con firma y registro de cambios (Hito 3.14).
- **Expediente en markdown + JSON + PDF**, con la tira dentro (Hito 3.12).
- **Caché del análisis** (Hito 3.13) y **evaluación por dimensiones** (Hito 3.10).
- **Pack de QA completo**: plan, **43 defectos**, trazabilidad, exploratorias, WCAG, cobertura y colección Postman (Fase 4).

---

## 🔍 Auditoría de la Idea: Riesgos y Decisiones Clave

> **Veredicto:** idea sólida y con muy buen potencial de portfolio (dominio F1 = datos reales, complejos y motivadores). Los dos proyectos están bien secuenciados (RAG → Agentes). Antes de empezar, asumir estas decisiones de diseño:

1. **FastF1 es lento, frágil y tiene rate limits.** No es una API oficial: scrapea el timing de F1. Cargar una sesión con telemetría puede tardar minutos la primera vez y fallar en horas punta. → La caché en disco es **obligatoria desde el minuto uno** y el Hito 0.1 valida la viabilidad *antes* de construir nada. `OpenF1` queda como fuente de respaldo para timings básicos.
2. **No hay telemetría en vivo.** Los datos llegan con horas de retraso tras terminar la sesión. El "Race Engineer" es un analista **retrospectivo** de carreras históricas, no un simulador en tiempo real. Ajustar el discurso y la demo a esto.
3. **La telemetría NUNCA entra en el contexto del LLM.** Son millones de filas por sesión. Patrón de diseño: las herramientas deterministas calculan resúmenes y métricas en pandas; el LLM solo ve agregados (deltas medios por curva, velocidad punta, degradación por stint) y la ruta del PNG generado.
4. **Nada de codegen libre.** En vez de un nodo que genere y ejecute Python arbitrario (inseguro, difícil de testear y de trazar), usar herramientas predefinidas con `@tool` y schemas Pydantic.
5. **Los Stewards' Decisions son difíciles de automatizar.** El formato varía por GP y año y están dispersos en el portal de documentos de la FIA. Empezar con un **corpus curado manualmente (10–20 PDFs)**; el scraping masivo queda fuera de alcance.
6. **Los reglamentos tienen versiones anuales.** El mismo artículo cambia entre 2023/2024/2025. Metadato `año` obligatorio y política por defecto: responder con la normativa vigente más reciente citando el año aplicado.
7. **Control de costes LLM.** Ragas multiplica las llamadas (cada métrica juzga con un LLM). Usar un modelo barato para evaluación (Groq/Llama, Gemini Flash) y el modelo bueno solo para la respuesta final; configurar límites de gasto en la cuenta del proveedor.
8. **La doble comparativa duplica el trabajo.** Construir el pipeline completo una vez con **LangChain + LangSmith**; portar a LlamaIndex solo lo necesario para la comparativa (Hito 1.3). Langfuse self-hosted con Docker evita límites del cloud.
9. **6 semanas es optimista.** Con dedicación parcial (10–15 h/semana) son ~8. Se añade una semana de robustecimiento/tests que faltaba en el plan original.
10. **Las APIs de LangGraph se mueven rápido.** `SqliteSaver` vive ahora en el paquete `langgraph-checkpoint-sqlite` y el patrón HITL moderno usa la función `interrupt()` (los clásicos `interrupt_before/after` siguen existiendo). Fijar versiones en `pyproject.toml` y verificar contra la docs del momento.

---

## 🛠️ Fase 0: Preparación del Entorno y Fuentes de Datos F1

Configurar un entorno reproducible en Python con librerías de F1, IA y plataformas de observabilidad.

### 📦 Dependencias Clave
```bash
# Entorno F1 y Análisis de Datos
pip install fastf1 pandas matplotlib seaborn openf1-python

# Frameworks LLM y RAG
pip install langchain langchain-community langchain-core langgraph llamaindex pydantic

# Vector Store y Recuperación
pip install qdrant-client rank_bm25 pypdf unstructured pymupdf4llm

# Observabilidad y Evaluación
pip install langsmith langfuse ragas
```

### 📋 Checklist de Configuración
- [x] Crear entorno virtual con `uv` y fijar versiones en `pyproject.toml` (LangChain/LangGraph/LlamaIndex evolucionan rápido; versiones flotantes romperán el código en semanas). → Hecho, con **grupos de dependencias separados** (`rag`, `agent`, `dev`) para que el spike de datos F1 no dependa de que LangChain resuelva. `fastf1` fijado exacto (`==3.8.3`): su parser rompe con minors nuevos de pandas/numpy.
- [x] Configurar caché de `FastF1` en disco (`fastf1.Cache.enable_cache('data/f1_cache')`) **antes de cualquier carga de datos**. → En `load_session()`, con caché en disco **y en memoria** por proceso. Medido: 5,8× de diferencia.
- [x] Levantar **Langfuse self-hosted** con Docker Compose (o decidir usar el cloud con su free tier). → **self-hosted montado y verificado**: 6 contenedores, ~2,1 GB de RAM, bootstrap automático de org/proyecto/claves. Ver `deploy/langfuse/README.md`.
- [x] Obtener API keys para:
  - Proveedor LLM (OpenAI / Gemini / Anthropic / Groq). → **Groq** (free tier). ⚠️ Ojo con el presupuesto: **200.000 tokens/día** por modelo, y una suite de Ragas se lo come entero.
  - Embeddings (OpenAI / Cohere / HuggingFace local). → **ninguna**: embeddings y reranking en local (`fastembed` + FlashRank).
  - **LangSmith** (`LANGCHAIN_API_KEY`, `LANGCHAIN_TRACING_V2=true`). → Hecho. ⚠️ La cuenta está en nube **EU**: con `LANGCHAIN_ENDPOINT` en US devuelve 403.
  - **Langfuse** (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`). → Autogeneradas por el bootstrap del compose.
- [x] Estructura base del repositorio: → Creada (los nombres reales de los módulos quedaron algo distintos; ver el árbol en el `README.md`).
  ```text
  Lang/
  ├── data/
  │   ├── fia_regulations/      # PDFs: FIA Sporting & Technical Regulations
  │   ├── stewards_decisions/   # PDFs: Sanciones y veredictos oficiales de GPs
  │   └── f1_cache/             # Caché local de FastF1
  ├── src/
  │   ├── project1_virtual_steward/
  │   │   ├── ingest.py
  │   │   ├── hybrid_retriever.py
  │   │   ├── rag_chain.py
  │   │   └── evaluate.py
  │   └── project2_race_engineer/
  │       ├── tools_telemetry.py
  │       ├── graph_agent.py
  │       └── memory_checkpointer.py
  ├── tests/
  ├── roadmap_F1.md
  └── pyproject.toml
  ```

---

### 🔹 Hito 0.1: Spike de Viabilidad de Datos F1 (antes de construir nada)
> **Por qué primero:** FastF1 no es una API oficial — depende del timing de la F1, con rate limits y disponibilidad irregular. Validar la fuente de datos *antes* de invertir en la arquitectura evita rehacer el proyecto.

- **Tareas:**
  - [x] Script mínimo: cargar `fastf1.get_session(2024, 'Monza', 'R')`, extraer telemetría de un piloto y generar un gráfico matplotlib. Medir tiempo de carga (primera vez vs con caché). → **~10 s en frío vs ~1,8 s en caliente (≈6×)**
  - [x] Verificar disponibilidad de *Stewards' Decisions* en el portal FIA y descargar manualmente un corpus inicial de 10–20 PDFs representativos (sanciones variadas: track limits, colisiones, SC, banderas). → **45 PDFs** vía `scripts/download_stewards_decisions.py`
  - [x] Decisión documentada: ¿FastF1 cubre lo necesario o hace falta OpenF1 como respaldo? → **FastF1 cubre; OpenF1 no es necesario por ahora** (`docs/hallazgos_corpus.md` §6)
- **Criterio de salida:** telemetría cargada y cacheada + corpus de PDFs en `data/` en menos de 2 días de trabajo.

---

## 🏆 Proyecto 1: FIA Virtual Steward — RAG Híbrido & Observabilidad Dual

> **Objetivo:** Construir un asistente legal y deportivo capaz de responder consultas complejas sobre normativas de la FIA (Reglamento Deportivo, Técnico y Decisiones de Comisarios en PDF), citando artículos exactos y comparando **LangChain vs LlamaIndex** bajo **LangSmith y Langfuse**.

```mermaid
flowchart LR
    PDFs[PDFs FIA: Reglamentos y Sanciones] --> Chunking[Parser Jerárquico por Artículos]
    Chunking --> Dense[(Vector Store: Qdrant)]
    Chunking --> Sparse[BM25 Index: Números de Regla]
    Query[Pregunta: '¿Sanción por adelantar con SC?'] --> Hybrid[Hybrid Retriever: Dense + BM25]
    Dense --> Hybrid
    Sparse --> Hybrid
    Hybrid --> Reranker[Cohere / Flashrank Reranker]
    Reranker --> LCEL[LLM Generation LCEL]
    LCEL --> Trace1[LangSmith Trace]
    LCEL --> Trace2[Langfuse Trace]
    LCEL --> Answer[Respuesta con Cita: Art. 55.8]
```

---

### 🔹 Hito 1.1: Descarga e Ingesta Jerárquica de Documentos FIA
- **Fuentes de datos:**
  - *FIA Formula 1 Sporting Regulations* (vigente).
  - *FIA Formula 1 Technical Regulations* (aerodinámica, peso, unidades de potencia).
  - Documentos de muestra de Comisarios (*Stewards Decisions* del último GP).
- **Conceptos a estudiar:**
  - Problema del chunking ciego: los artículos de la FIA (`Art 33.3`, `Art 55.8`) pierden contexto si se cortan a mitad de párrafo.
  - Chunking semántico y extracción con `pymupdf4llm` preservando jerarquía de títulos y números de artículo.
- **⚠️ Hallazgo verificado sobre el corpus real (30/09/2026):** la FIA cambió el esquema de numeración en 2026. Los reglamentos vigentes usan `ARTICLE B1: ...` → `B1.6.3` → apartados `a.`/`i.`, y las decisiones de 2026 citan *"Breach of Article B1.6.3a of the FIA F1 Regulations"*. Los ejemplos `Art 33.3` / `Art 55.8` son del esquema **antiguo**, que siguen usando las decisiones de 2025 y anteriores: el corpus descargado contiene **ambos** (85 citas clásicas vs 16 nuevas). Sin resolver esto, el RAG responde con el artículo equivocado la mitad de las veces. Detalle completo en `docs/hallazgos_corpus.md`.
- **Tareas:**
  - [x] Script para procesar los PDFs preservando metadatos (`articulo`, `seccion`, `año`, `tipo_doc`). → `src/project1_virtual_steward/ingest.py`. **1.581 chunks** con jerarquía sección → artículo → sub-artículo.
  - [x] Generar e indexar embeddings (OpenAI / BGE) en un vector store local con **Qdrant**. → `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` vía `fastembed` (local, sin clave ni coste por token). Índice construido en 109 s.
  - [x] Tabla de mapeo esquema clásico ↔ nuevo (`33.3` ↔ `B1.8.6`) para resolver decisiones antiguas contra la normativa vigente. → `citation_matches()` compara **componentes jerárquicos**, no prefijos textuales (comparar prefijos hacía que `B1.6.3a` y `B1.6.3` no casaran).
  - [x] **⚠️ Bug encontrado por la evaluación (Hito 1.5), no por las pruebas manuales:** la cabecera corrida de los PDFs de la FIA es *letra de sección + número de página* (`B10` en la página 10), y el chunker lo leía como número de artículo → **279 chunks falsos (18 % del corpus)** que además desplazaban a los correctos en la recuperación. Un sub-artículo **siempre lleva punto** (`B1.6.3`), así que exigir el punto lo resuelve. Arreglarlo subió el acierto de recuperación del **47 % al 60 %**. Hay dos tests de regresión.

---

### 🔹 Hito 1.2: Búsqueda Híbrida (Dense + BM25) y Reranking
- **Conceptos a estudiar:**
  - ¿Por qué falla la búsqueda semántica pura en F1? Si buscas *"violación del artículo 33.3"*, los embeddings a veces no captan el número exacto; BM25 sí.
  - Reciprocal Rank Fusion (RRF) para fusionar vectores semánticos con coincidencias léxicas.
  - Cross-encoders / Rerankers (Cohere o `flashrank`) para reordenar los top 5 fragmentos.
- **Tareas:**
  - [x] Implementar un `EnsembleRetriever` en LangChain que combine `Qdrant` con `BM25Retriever`. → `src/project1_virtual_steward/hybrid_retriever.py`. **Ojo:** en LangChain 1.x vive en `langchain_classic.retrievers`, no en `langchain.retrievers`.
  - [x] Añadir capa de reranking. → **FlashRank** (cross-encoder ONNX local) en lugar de `CohereRerank`, que exigiría una segunda clave de API. Medido: 1,1–1,8 s por consulta.
  - [x] Filtros por `year`/`section` y **búsqueda exacta por artículo citado** (el filtro debe aplicarse también a BM25: fusionar sin filtrar reinyecta lo excluido). Detalles en `docs/hallazgos_corpus.md` §8.

---

### 🔹 Hito 1.3: Cadena RAG (LangChain LCEL vs LlamaIndex) con Citas
- **Conceptos a estudiar:**
  - LCEL (`RunnableParallel`, `RunnablePassthrough`) para streaming y citación de fuentes.
  - LlamaIndex `SentenceSplitter` y `CitationQueryEngine`.
- **Tareas:**
  - [x] Construir la cadena en LangChain asegurando que la respuesta incluya citas formales (*Ej: "Según el Art. 55.8 del Reglamento Deportivo..."*). → `src/project1_virtual_steward/rag_chain.py` (LCEL). Incluye `verify_citations()`: comprueba DESPUÉS de generar que cada artículo citado existe de verdad en las fuentes recuperadas — es la defensa contra artículos inventados.
  - [x] Implementar la misma tubería en LlamaIndex para comparar ergonomía y calidad de recuperación. → **Hecho (D-6)**: misma tubería sobre los mismos 1672 chunks y los mismos 15 casos. LlamaIndex puro **0,73** (11/15) vs LangChain puro **0,60** (9/15), pero los fallos se cruzan: no gana nadie de forma concluyente. Detalle en `docs/hallazgos_comparativa_frameworks.md`.
  - [x] **Normalización de idioma de la consulta** (no estaba en el roadmap y era imprescindible): el corpus está en inglés, BM25 y el reranker son monolingües, así que una pregunta en español no recuperaba nada. Detalle medido en `docs/hallazgos_corpus.md` §10.

---

### 🔹 Hito 1.4: Observabilidad Dual (LangSmith vs Langfuse)
- **Conceptos a estudiar:**
  - Trazado de latencia por etapa (Retrieval vs Rerank vs LLM Gen).
  - Estimación de coste (\$ por cada consulta con documentos de contexto).
- **Tareas:**
  - [x] Activar tracing en **LangSmith** y analizar la jerarquía del grafo de ejecución. → verificado: la traza llega con el árbol `virtual-steward.ask → RunnableSequence → RunnableParallel → ChatPromptTemplate → ChatOpenAI → StrOutputParser`.
  - [x] Integrar **Langfuse** usando `@observe` o `CallbackHandler` para registrar metadatos de usuario, latencias y costes. → `CallbackHandler` + `propagate_attributes`. Registra `user_id`, `session_id`, etiquetas, tokens, coste estimado y si las citas fueron válidas. Ojo: hacen falta DOS contextos anidados (ver `docs/comparativa_observabilidad.md` §2).
  - [x] Documentar en un archivo Markdown las diferencias de uso entre LangSmith y Langfuse. → `docs/comparativa_observabilidad.md`, con las 5 trampas reales encontradas (región EU/US, endpoint público que no valida, `events_only` de v4, callback que debe heredar de `BaseCallbackHandler`, span activo requerido).
  - [x] **Medir la sobrecarga real de trazar** (no estaba en el roadmap): `scripts/benchmark_observability.py` compara la misma cadena en 4 modos (sin trazado / LangSmith / Langfuse / ambos). Lección metodológica: sin espaciar las llamadas, el rate limit del proveedor contamina la medición — el primer intento daba +220 % de sobrecarga falso.

---

### 🔹 Hito 1.5: Evaluación Automatizada con Ragas
- **Conceptos a estudiar:**
  - Métricas: *Faithfulness* (si inventa reglas), *Answer Relevance* (si responde a la duda), *Context Precision* (si recuperó el artículo correcto).
- **Tareas:**
  - [x] Crear un dataset de 15 preguntas tipo test de incidentes reales de F1 (ej. sanción de Verstappen en Brasil 2021, penalización por límites de pista en Austria). Incluir ground truth con el artículo exacto aplicable. → **15 casos** sacados de las Stewards' Decisions reales: su campo `Infringement` ya cita el artículo infringido, así que **el ground truth no lo genera ningún LLM**. De las 45 decisiones, 15 citan artículos que existen en el corpus; las otras 29 citan el Código Deportivo Internacional, que no está descargado y no son casos válidos.
  - [x] Ejecutar la suite de evaluación con **Ragas** y generar métricas comparativas entre LangChain y LlamaIndex. → Ragas **solo a medias**: `ragas 0.4.3` no importa con LangChain 1.x (pide un módulo que `langchain-community 0.4` eliminó; resuelto con un shim de 4 líneas en `ragas_compat.py`) y Groq **rechaza `n > 1`**, así que `answer_relevancy` y `context_precision` devuelven `nan`. De las dos que sí corren, `faithfulness` dio valores en 11 de 15 casos y **`context_recall` salió entero a `nan`**. La comparativa con LlamaIndex **queda pendiente** (el port se aparcó por la decisión 8 de la auditoría inicial).
  - [x] Usar un modelo económico como juez (Groq/Llama, Gemini Flash) para controlar el coste de la evaluación; reservar el modelo principal solo para generación. → `gpt-oss-20b` como juez y para traducción, `gpt-oss-120b` solo para la respuesta final.
  - [x] **Métricas que Ragas no puede dar con Groq, medidas con el ground truth real (deterministas y más fiables que un juez):** `retrieval_hit_rate` **0,60**, `citation_hit_rate` **0,60**, `citation_precision` **0,77**, `answer_relevancy` (juez propio) **0,73**. Los 4 casos con relevancia 0.0 son negativas explícitas del tipo *"No encuentro base normativa"*: el sistema prefiere no responder antes que inventar.
  - [x] **⚠️ Trampa metodológica:** `context_recall` marcaba 0,02 porque la referencia incluía la sanción concreta, que vive en el documento de la decisión y **no** en el corpus de reglamentos: era imposible de satisfacer. La referencia tiene que ser algo que el corpus pueda aportar.
  - [x] **⚠️ Límite del proveedor, no del sistema:** el plan gratuito de Groq permite **200.000 tokens/día** y una suite completa de Ragas los agota. Por eso `faithfulness` sale con n=11 de 15 y no es concluyente. Detalle en `docs/hallazgos_evaluacion.md`.

---

## 🏎️ Proyecto 2: F1 Race Engineer — Agente Autónomo de Telemetría y Estrategia

> **Objetivo:** Construir un agente conversacional con **LangGraph** y **`FastF1`** que actúe como Ingeniero de Pista: analiza telemetría segundo a segundo, genera gráficos comparativos, gestiona el estado de una carrera y propone estrategias de paradas en boxes con aprobación humana (*Human-In-The-Loop*).

```mermaid
flowchart TD
    User([Usuario / Piloto]) --> Input[Consulta: '¿Por qué perdí tiempo con Norris en Q3?']
    Input --> Router{LangGraph Router Node}
    
    Router -->|Telemetría / Tiempos| ToolNode[Node: FastF1 Tools\n@tool + Pydantic, sin codegen libre]
    Router -->|Reglamento / Legal| ToolRAGNode[Node: Virtual Steward RAG]
    Router -->|Estrategia de Parada| StrategyNode[Node: Pit Strategy Calculator]
    
    ToolNode --> ExecPython[Herramientas deterministas:\npandas + Matplotlib → agregados y PNG]
    StrategyNode --> HITL{¿Acción Crítica?\nHuman-In-The-Loop}
    HITL -- Requiere Aprobación --> Operator[Jefe de Equipo Aprueba/Edita]
    Operator --> Confirm[Confirmar Orden de Radio]
    
    ExecPython --> Synthesize[Node: Explicación Técnica Ingeniero]
    ToolRAGNode --> Synthesize
    Confirm --> Synthesize
    
    Synthesize --> MemoryStore[(Persistencia SQLite: Thread ID)]
    MemoryStore --> Output[Respuesta + Gráfica PNG]
    Output --> Feedback[Feedback 👍/👎 en Langfuse]
```

---

### 🔹 Hito 2.1: Creación de Herramientas de Telemetría con `FastF1`
- **Conceptos a estudiar:**
  - Carga eficiente de sesiones (`fastf1.get_session(year, gp, session_type)`).
  - Extracción de canales de telemetría: `Speed`, `Throttle`, `Brake`, `DRS`, `nGear`, `Distance`.
  - Creación de *Tool Definitions* en LangChain (`@tool` con Pydantic schemas).
  - **Regla de oro: la telemetría cruda nunca entra en el contexto del LLM.** Cada herramienta devuelve agregados compactos (dict/JSON con deltas por sector, medias, mínimos) + ruta del PNG; el cálculo pesado vive en pandas determinista, no en el prompt.
- **Tareas:**
  - [x] Crear herramienta `compare_telemetry(year, gp, session, driver_1, driver_2)`: extrae la vuelta rápida de ambos y genera una imagen comparativa de aceleración/frenada guardada en disco. → **4 herramientas** con `@tool` + schema Pydantic (`compare_telemetry`, `get_stint_degradation`, `get_session_results`, `list_drivers`). Medido: 2,1–2,7 s con caché caliente, PNG de ~198 KB y ~13 números por piloto.
  - [x] Crear herramienta `get_stint_degradation(year, gp, driver)`: calcula el delta de tiempo por vuelta según el compuesto de neumático. → Se descartan vueltas de boxes y de coche de seguridad, y se separa la degradación **cruda** (pendiente por regresión) de la del **neumático** (corrigiendo la ganancia por combustible, ~0,05 s/vuelta). Sin esa corrección el resultado salía negativo y se leía como "el neumático mejora solo".
  - [x] Crear herramienta `get_session_results(year, gp, session)`. → Más `list_drivers`, que existe para que el agente pueda **corregirse** cuando un nombre de piloto no existe.
  - [x] **⚠️ Trampas de la API de FastF1 encontradas al integrarla:** `session.drivers` devuelve **números de coche, no códigos de 3 letras**; las vueltas de boxes están en `PitInTime`/`PitOutTime` (marcas de tiempo), no en booleanos `PitIn`/`PitOut`; y FastF1 **sustituye un GP mal escrito por otro sin avisar** (`'GP Inventado' → 'British Grand Prix'`), lo que se detecta capturando su propio log. Cada una de estas dio un bug real antes de encontrarla.

---

### 🔹 Hito 2.2: Grafo de Estado con LangGraph
- **Conceptos a estudiar:**
  - `StateGraph` con estado compartido (`messages`, `current_session`, `active_drivers`, `plots_generated`).
  - Conditional Edges para enrutar según la intención (análisis de datos vs consulta de reglas vs estrategia).
- **Tareas:**
  - [x] Diseñar el grafo con nodos especializados: `agent_router`, `telemetry_tools`, `rag_regulations`, `synthesizer`. → 6 nodos: `router` → (`telemetry` ⇄ `telemetry_tools` | `regulations` | `strategy`) → `synthesizer`. El nodo de reglamentos **reutiliza el Virtual Steward del Proyecto 1** (Qdrant + BM25 + reranking + citas verificadas): la integración entre los dos proyectos es real.
  - [x] Manejar llamadas a herramientas con reintentos automáticos si el script de `FastF1` falla o si el nombre del piloto está mal escrito. → Las herramientas devuelven el error **como texto JSON**, nunca como excepción: un fallo esperado (GP inexistente, piloto desconocido) no debe reventar el grafo, el agente tiene que leerlo y corregir. `resolve_driver()` acepta `'VER'`, `'verstappen'`, `'max'` y corrige errata (`'Verstapen'`), avisando de qué piloto interpretó.
  - [x] **El router no puede ser un punto único de fallo:** clasifica con el LLM, pero si el proveedor falla (rate limit, tokens agotados) cae a un clasificador por palabras clave. Un límite de tokens del proveedor no debe dejar mudo al agente.

---

### 🔹 Hito 2.3: Memoria Persistente y Contexto de Sesión
- **Conceptos a estudiar:**
  - `SqliteSaver` de LangGraph (paquete `langgraph-checkpoint-sqlite`) para guardar el contexto de la sesión por `thread_id`.
  - Memoria conversacional multi-turno (ej. el usuario pide primero comparar a Norris y Verstappen, y en el siguiente turno pregunta *"¿Y en el segundo sector quién usó más DRS?"* sin repetir el año ni el GP).
- **Tareas:**
  - [x] Configurar persistencia con `SqliteSaver`. → `langgraph-checkpoint-sqlite`; el grafo se compila con checkpointer y la clave es el `thread_id`.
  - [x] Implementar memoria contextual para recordar los pilotos y el circuito de la conversación actual. → **verificado en vivo**: tras preguntar por "Verstappen y Norris en Monza 2024", la pregunta siguiente *"¿y en el segundo sector quién usó más DRS?"* se resolvió sin repetir ni GP ni pilotos. Mecanismo: el nodo de herramientas **convierte la salida de las herramientas en estado** (`current_session`, `active_drivers`, `last_driver`, `plots_generated`) y ese contexto se inyecta en el prompt de cada turno.
  - [x] **⚠️ Lección:** guardar los pilotos en un `set` ordenado alfabéticamente no dice cuál se usó **último**, y tomar el primero hacía que preguntar por Verstappen respondiera sobre Norris. Hace falta un `last_driver` explícito *y* buscar el piloto mencionado en la pregunta actual.

---

### 🔹 Hito 2.4: Human-In-The-Loop (HITL) para Estrategia de Carrera
- **Conceptos a estudiar:**
  - `interrupt_before` / `interrupt_after` y la función `interrupt()` (patrón HITL moderno de LangGraph) para pausar la ejecución del agente.
  - Modificación del estado del grafo por un humano antes de reanudar la ejecución.
- **Tareas:**
  - [x] Crear un nodo de decisión de parada en boxes bajo *Safety Car* o *Lluvia*. → Nodo `strategy` con cálculo **determinista en Python** (`pit_strategy`): compara *degradación × vueltas restantes* contra el coste de la parada. El LLM no decide esto, lo explica. Se descartan las vueltas bajo SC/bandera amarilla al estimar la degradación, así que la lluvia y el SC entran por los datos, no por una suposición del modelo.
  - [x] Si la confianza en la estrategia es menor al umbral o el coste es alto (ej. perder posición en pista), activar una interrupción para que el "Jefe de Equipo" apruebe o cambie el compuesto de neumático. → `interrupt()` + reanudación con `Command(resume=...)`. **Verificado sobre HTTP**: el grafo se paró y devolvió la propuesta con su razonamiento; al aprobar, la decisión humana **anula** el cálculo (`human_override: true`) y la respuesta final explica las dos cosas. Hay un test que cubre el mecanismo completo.
  - [x] **`at_lap`: analizar una carrera ya terminada** (no estaba en el roadmap y es imprescindible). Al acabar la carrera quedan 0 vueltas, así que "¿debería parar ahora?" no significa nada. El agente sitúa el análisis en un momento concreto: *"en la vuelta 40, ¿merecía la pena que Verstappen parara?"* → 13 vueltas restantes, 0,8 s de degradación frente a 22 s de parada. Es el modo de uso realista, porque **no hay telemetría en vivo** (decisión 2 de la auditoría).

---

### 🔹 Hito 2.5: API FastAPI, Generación de Gráficos y Feedback en Langfuse
- **Conceptos a estudiar:**
  - Servir respuestas en streaming junto con archivos generados (imágenes PNG de telemetría).
  - Captura de feedback del usuario (evaluación de la utilidad del análisis de telemetría) vinculado al `trace_id` en Langfuse.
- **Tareas:**
  - [x] Crear endpoints en FastAPI: `POST /chat` (devuelve texto y ruta del gráfico de telemetría) y `POST /feedback` (calificación 👍/👎). → Más `POST /approve` (reanudar el HITL) y `GET /health`. `/chat` devuelve respuesta, intención, rutas de los PNG, artículos citados, el cálculo de estrategia, la aprobación pendiente si la hay y el `trace_id`.
  - [x] Registrar en Langfuse los gráficos generados y las métricas de feedback de usuario para detectar prompts defectuosos. → **verificado en ClickHouse**: 5 trazas `race-engineer.chat` + 1 `race-engineer.approve`, y el feedback como score `user_feedback` **enlazado al `trace_id`** de la respuesta valorada. Ese enlace es lo que permite ir de un 👎 a la traza concreta y ver qué herramienta se llamó y con qué argumentos.
  - [x] **⚠️ Trampa al servir el agente:** los *dependency groups* de `uv` **no son aditivos al sincronizar**: `uv sync --group agent` desinstala lo del grupo `rag`. Hay que sincronizar todos los grupos juntos (`uv sync --group rag --group agent --group dev`) o el entorno se rompe a medias. Y arrancar con `uv run python -m uvicorn ...`, no `uv run uvicorn`, para no coger un intérprete ajeno al proyecto.

---

## 📅 Calendario de Trabajo Sugerido

> Asumiendo dedicación parcial (10–15 h/semana). Con dedicación completa, comprimible a ~4–5 semanas. La semana extra de robustecimiento no es opcional: es donde el proyecto pasa de "script que funciona" a "portfolio presentable".

| Semana | Hito Principal | Entregable Concreto |
| :---: | :--- | :--- |
| **Semana 1** | Fase 0 + Hito 0.1 + Hito 1.1 | Spike de viabilidad F1 superado, entorno listo y PDFs de la FIA procesados en Qdrant. |
| **Semana 2** | Hitos 1.2 & 1.3 | Motor RAG Híbrido (Dense + BM25 + Reranking) con citación de artículos de la FIA. |
| **Semana 3** | Hitos 1.4 & 1.5 | Trazas duales en LangSmith/Langfuse y evaluación de fidelidad con Ragas (modelo barato como juez). |
| **Semana 4** | Hitos 2.1 & 2.2 | Herramientas `FastF1` listas y orquestación con LangGraph (análisis de telemetría funcional). |
| **Semana 5** | Hitos 2.3 & 2.4 | Memoria persistente SQLite por conversación y flujo de aprobación humana (HITL). |
| **Semana 6** | Hito 2.5 | API FastAPI con entrega de gráficos de telemetría y feedback loop en Langfuse. |
| **Semana 7** | Robustecimiento y demo | Tests de las herramientas (`tests/`), manejo de errores de FastF1, README con GIFs de demo, informe comparativo LangChain vs LlamaIndex y LangSmith vs Langfuse. |

> **Estado real:** las semanas 1–6 están completadas y la 7 en su mayor parte (**114 tests en verde**,
> errores de FastF1 tratados, README escrito). Quedan sin cerrar los **GIFs de demo** (hay PNGs
> generados) y la **comparativa con LlamaIndex**. Ver la auditoría de cierre.

---

## 🔎 Auditoría de Cierre: lo que el plan no preveía

> Escrita **después** de implementar los dos proyectos. Esto no es una lista de deseos: cada punto
> salió de un problema real encontrado durante la construcción. Sirve para quien retome el proyecto
> (o lo copie a otro dominio) y para no volver a tropezar en lo mismo.

### 🧩 Necesario y no estaba en el plan

1. **Caché de sesiones en memoria, además de en disco.** Cargar una sesión es lo más caro del flujo
   y en una conversación se repite. Pero la clave de esa caché **tiene que incluir si la telemetría
   está cargada**: si una consulta barata (resultados) deja la sesión cacheada, la siguiente
   comparación de telemetría falla con `DataNotLoadedError`. Fue un bug real.
2. **Métricas deterministas propias, además de las del framework.** Comparar el artículo citado
   contra el que dictaminaron los comisarios de verdad (`retrieval_hit`, `citation_hit`,
   `citation_precision`) es gratis, no depende de ningún proveedor y no tiene margen de
   interpretación. Ragas es un complemento, no la base.
3. **El ground truth se extrae, no se genera.** Las Stewards' Decisions citan el artículo infringido
   en su campo `Infringement`. Generarlo con un LLM habría costado tokens y añadido una fuente de
   error al propio patrón de medida.
4. **Un modo "situado en la vuelta N" para el análisis de estrategia.** Sin él, preguntar "¿debería
   parar ahora?" sobre una carrera terminada devuelve *0 vueltas restantes* y no significa nada.
5. **Respaldo determinista del router.** Si el clasificador por LLM falla por rate limit o tokens
   agotados, el agente entero se queda mudo. Con un clasificador por palabras clave detrás, degrada
   en vez de caer.
6. **Un `last_driver` explícito en el estado.** Un conjunto de pilotos ordenado alfabéticamente no
   dice cuál se usó último; tomar el primero hacía que preguntar por Verstappen respondiera sobre
   Norris.
7. **Capturar los logs de FastF1.** Es la única forma fiable de saber que sustituyó el GP que pediste
   por otro. Comparar cadenas de texto da falsos positivos (`'Monza'` no aparece en
   `'Italian Grand Prix'`, pero es la misma carrera).
8. **Separar la degradación cruda de la del neumático.** La pendiente del ritmo incluye la ganancia
   por combustible (~0,05 s/vuelta); sin corregirla, la "degradación" sale negativa y parece que el
   neumático mejora con el uso.
9. **Tests con dobles de FastF1** (una `FakeSession` de 20 líneas). Permiten probar resolución de
   pilotos, estrategia y extracción de contexto **sin red y sin caché**, que es lo que hace que la
   suite corra en 20 s en vez de en minutos.
10. **Presupuesto de tokens como restricción de diseño, no como detalle.** El plan gratuito de Groq
    son **200.000 tokens/día** por modelo: eso decide cuántos casos puede tener una evaluación y
    obliga a que el juez sea un modelo distinto del que genera.

### 🔁 Lo que el plan pedía y se hizo de otra forma (y por qué)

| El plan decía | Se hizo | Motivo |
|---|---|---|
| Ragas como suite de evaluación | Ragas **a medias** + métricas deterministas | `ragas 0.4.3` no importa con LangChain 1.x (shim de 4 líneas) y Groq rechaza `n>1`, así que 2 de 4 métricas devuelven `nan` |
| Comparativa con LlamaIndex (Hito 1.3) | Aparcada | La auditoría inicial (decisión 8) ya decía construir una vez con LangChain; el port queda como trabajo futuro |
| Nodo `CodeGenNode` ejecutando Python | `@tool` con schemas Pydantic | Seguridad, testabilidad y trazabilidad (auditoría inicial, decisión 4) |
| `@observe` para Langfuse | `CallbackHandler` + `propagate_attributes` | `@observe` no da `user_id`/`session_id` como conceptos de primera clase ni necesitaba dos contextos anidados |
| Reranker Cohere | FlashRank local | Evita una segunda clave de API y un coste por consulta |
| Embeddings de proveedor | `fastembed` local (mpnet multilingüe) | Sin clave, sin coste por token |
| Respuestas en streaming (Hito 2.5) | Respuesta completa | El cuello de botella real es FastF1 (2–3 s), no la generación; queda pendiente si se quiere |

### ⏭️ Trabajo futuro, por orden de rentabilidad

1. **Ampliar el corpus de decisiones** (45 → cientos). Es lo que más movería la aguja: hoy la
   evaluación son 15 casos y 11 de ellos sobre solo dos artículos.
2. **Ragas completo**: o plan de pago de Groq (Dev tier) o un **juez local con Ollama** (coste cero
   y sin rate limits). Añadir `context_precision` con un juez propio de una llamada por caso.
3. **Port a LlamaIndex** para cerrar la comparativa de frameworks, aunque sea con el subconjunto
   mínimo (ingesta + retriever + query engine).
4. ~~**Medir el *pit loss* por circuito** en vez de usar 22 s por defecto: es el parámetro que más
   mueve el resultado de la estrategia.~~ ✅ **HECHO (Mejora nº 4)**: medido (21,9–26,6 s) y, al medir
   su efecto, **desmentido** — moverlo ±2 s cambia 3 de 2506 recomendaciones. Ver `docs/hallazgos_pit_loss.md`.
5. **Demo visual**: GIFs o un vídeo corto con el flujo completo (`/chat` → HITL → `/approve` →
   `/feedback`), que es lo que el roadmap pedía para la semana 7.
6. **Empaquetado**: `docker compose` del agente + API para que el proyecto se levante con un comando,
   igual que ya se hace con Langfuse.
7. **Front-end mínimo** (o CLI interactiva) para que la demo no dependa de `curl`.

---

## 🔭 Fase 2: Proyecto 3 — Steward Forense (análisis visual de incidentes)

> **Objetivo:** que el Steward no se quede en el texto y la telemetría, sino que **analice imágenes y
> vídeo de incidentes** y emita un **expediente con pruebas**: qué ha pasado, en qué categoría
> encaja, qué artículos se infringen y qué sanción procede (o que no procede ninguna).
>
> **Entregable estrella (hito 3.6):** darle un **vídeo corto de un incidente** y obtener el
> expediente completo. Es también la base de los **vídeos de demo para LinkedIn** (hito 3.7), que
> son parte del objetivo profesional del proyecto, no un adorno.

### ✅ Estado de implementación (30/09/2026)

El **hito 3.6 está construido y funciona de punta a punta**, y el 3.8 está aplicado desde el primer
día (no como parche posterior). Código en `src/project3_forensic_steward/`:

| Pieza | Estado | Nota |
|---|---|---|
| **Detector de incidentes desde posiciones (`incidents`, hito 3.1)** | ✅ | 99 salidas de pista + 174 acercamientos en Monza 2024; **247 artefactos descartados con motivo** |
| **Reconstrucción visual (`reconstruccion`, hito 3.2)** | ✅ | Vista cenital + **GIF animado** desde las posiciones; la única vía legal de tener "fotogramas" |
| Localizar el incidente sin gastar tokens (`frames`) | ✅ | 24 fotogramas a 160×90 con Pillow: **$0** |
| Ventana por episodio de movimiento | ✅ | Cubre el contacto; centrarla en el pico lo dejaba fuera |
| Fotogramas densos en la ventana, a 640×360 | ✅ | Suelo de facturación medido |
| Deduplicar fotogramas idénticos | ✅ | Enviar dos veces la misma imagen cuesta y no aporta |
| Observación estructurada, **todos los fotogramas en una petición** | ✅ | Permite razonar sobre la secuencia |
| **Detección del fallo silencioso** (`FalloVision`) | ✅ | HTTP 200 vacío = error, no "no hay nada" |
| Reintento con presupuesto doblado + modelo de respaldo | ✅ | Verificado en una ejecución real |
| Techo de gasto comprobado **antes** de llamar | ✅ | `Presupuesto` |
| Taxonomía desde el corpus real | ✅ | 45/45 decisiones, 10 categorías, 0 sin clasificar |
| Precedentes reales (artículos + sanciones) | ✅ | 11 colisiones → 9 "no further action" |
| Categorización determinista + campo estructurado | ✅ | El campo `contacto` manda sobre las palabras |
| Expediente con tira de fotogramas y trazabilidad | ✅ | `expediente.md` + `expediente.json` + `tira.png` |
| Tests | ✅ | **240 en total** (la suite completa) |
| Enlazar con la cadena RAG del Proyecto 1 | ✅ | `--reglamento`: cita el artículo y **verifica que exista** |
| Aprobación humana por HTTP (HITL) | ⬜ | El expediente dice "pendiente de revisión", pero **no hay mecanismo** |
| Clip real para medir acierto | 🟡 | **3 clips aportados** (Colapinto, Lindblad, Antonelli) con ground truth de la FIA |
| Vídeo de demo para LinkedIn (3.7) | ⬜ | Bloqueado por derechos: los clips son **re-subidas** |
| **Fiabilidad de los modelos de visión** | ✅ | Se midió que **se inventan incidentes**; hay guardarraíles |
| **Sincronización vídeo ↔ telemetría** | ✅ | Automática, sin calibrar a mano: desfase a **1,8 s** del valor medido a mano |

### ⚠️ Tres hallazgos que cambiaron el diseño (medidos con metraje real)

1. **Los modelos de visión se INVENTAN incidentes.** Sobre un clip verificado donde los coches
   circulan con normalidad, `qwen3.8-flash` describió un accidente múltiple con restos y humo
   **4 de 4 veces**; `minimax-m3` (el modelo elegido al principio) **1 de 2**. Medido con
   `scripts/benchmark_vision_fiabilidad.py`. Consecuencias: modelo cambiado por **fiabilidad medida**,
   no por velocidad; el prompt prohíbe deducir; y hay **segunda opinión obligatoria** (si dos lecturas
   no coinciden, el expediente se marca NO CONCLUYENTE en vez de elegir una).
2. **Un respaldo que se inventa cosas es más peligroso que no tener respaldo.** El sistema tenía una
   cadena de degradación "si el bueno no contesta, prueba otro", y esa cadena metía en silencio el
   modelo menos fiable del banco. Ahora, si el principal no contesta, **falla y lo dice**.
3. **"No pasó nada" no es lo mismo que "pasó algo y no veo el golpe".** Un comisario no descarta un
   incidente porque no haya visto el contacto: mira las consecuencias. El sistema tenía un fallo
   conceptual aquí y ahora distingue `contacto` de `indicios`.

### ⚠️ Y una limitación de diseño que se corrigió: la sanción no se puede predecir así

El sistema proponía **la sanción más frecuente del corpus**. Para "provocar una colisión" el corpus
dice **82% sin sanción** (9 de 11), así que **nunca podía proponer una penalización en una colisión**.
No era un fallo del modelo: predecía la tasa base en vez del caso. Medido con el incidente real de
Colapinto, que la FIA sancionó con **5 puestos de parrilla**: el sistema dijo "no procede". Ahora no
afirma una sanción; da **el reparto** y declara que no es decidible con el vídeo.

### ⚠️ Restricciones verificadas ANTES de diseñar (30/09/2026)

Estas tres comprobaciones condicionan todo el diseño, así que van primero:

| Comprobación | Resultado | Consecuencia |
|---|---|---|
| ¿Traen imágenes las Stewards' Decisions? | **No.** La única imagen de cada PDF es el **logotipo de cabecera** (1202×107 px, verificado abriéndola) | El corpus actual **no** aporta fotogramas de incidentes |
| ¿Se puede usar el vídeo de F1? | **No.** F1 TV y YouTube están protegidos por derechos de autor | Nada de *scraping* de vídeo: hay que generar o recibir las imágenes |
| ¿Hay modelos de visión disponibles? | **Sí.** `deepseek-v4-flash-vision-exp` y `mimo-v2.5` leyeron correctamente un gráfico de telemetría (identificaron los pilotos y quién tenía más velocidad punta) | La capacidad existe: el problema es de datos, no de modelo |

**Cómo se resuelve entonces**, por tres vías legales y complementarias:

- **A. Fotograma que aporta el usuario.** El caso realista: el usuario tiene acceso a una emisión y
  aporta una captura. El Steward la analiza. Legal y disponible ya.
- **B. Reconstrucción sintética desde datos de posición.** `FastF1` publica `pos_data` (x/y de cada
  coche). Con eso se **generan** los fotogramas del incidente: vista cenital, animación de los
  segundos previos y trazas de ambos coches. Sin derechos de autor, reproducible y **original**
  (nadie más lo tiene en su portfolio).
- **C. Imágenes con licencia CC** (Wikimedia Commons, con atribución) para el conjunto de evaluación.

### 🔹 Hito 3.1: Detector de incidentes desde telemetría (sin LLM)

- **Tareas:**
  - [x] Detectar automáticamente, a partir de `pos_data` + telemetría: **salidas de pista**, límites
    de pista excedidos, **reincorporaciones** (vuelta al trazado con otro coche cerca), cambios
    bruscos de velocidad (indicio de contacto) y diferencias de velocidad anómalas entre coches.
    → `src/project3_forensic_steward/incidents.py`. **Cinco de seis supuestos iniciales resultaron
    falsos** al medirlos (las coordenadas están en **decímetros**, no en metros; el campo `Status`
    dice `OnTrack` incluso en las muestras sin posición; distancia 0,0 m entre dos coches **no** es
    contacto; y la distancia mínima por interpolación fabrica mínimos de 0,06 m entre coches a 6 m).
  - [x] Salida: lista de **incidentes candidatos** con vuelta, curva, coches implicados y métrica que
    lo disparó. Determinista y testeable, como el cálculo de estrategia. → **274 candidatos y 247
    artefactos descartados con su motivo** (241 posiciones congeladas, 5 duplicadas, 1 otra).
    `detectar` pasó de **148,86 s a 9,43 s** (16×) muestreando 24 vueltas en vez de 800.
  - [x] Esto invierte el flujo: hoy el usuario pregunta por un incidente; con esto el agente puede
    **encontrarlos** y proponer un triaje. → Y declara lo que **no** puede afirmar: con **11,8 m entre
    muestras** y un coche de 5,6 m, **un contacto no es detectable** desde posiciones.

### 🔹 Hito 3.2: Reconstrucción visual del incidente (el "generador de fotogramas")

- **Tareas:**
  - [x] Render **cenital** del circuito con la posición de los coches implicados en la vuelta del
    incidente, más las trazas de velocidad/acelerador/freno de ambos. → `reconstruccion.py`, con
    helper `encuadre` (zoom al incidente).
  - [x] **Animación** de los ~3 segundos alrededor del incidente (GIF/MP4). → Hecho: hay GIFs en
    `data/outputs/reconstrucciones/`. **Y dibuja la incertidumbre**: círculos semitransparentes de
    **5,9 m de radio** (mitad de la resolución) en vez de un punto exacto, porque dos coches a 2,8 m
    se solapan. Un punto habría sido mentir con un dibujo.
  - [x] Reutiliza lo ya construido: `telemetry.py` (sesión y agregados) y el patrón del GIF de demo
    (`scripts/make_demo_gif.py`).

### 🔹 Hito 3.3: El Steward con visión

- **Tareas:**
  - [x] Nuevo rol **`vision`** en `src/common/llm.py` (ya hay modelos que funcionan: verificado).
    → Con `ROLES_SIN_HERENCIA_GLOBAL`: el rol heredaba el modelo de **texto** global y devolvía HTTP
    400. El default es el modelo **más fiable medido**, no el más rápido.
  - [x] Herramienta `analyze_frame(ruta_imagen, pregunta)` con salida **estructurada**: coches que
    aparecen, posiciones relativas, si hay contacto, zona del circuito, condiciones. El esquema
    obliga a que el modelo diga qué ve y qué **no** puede determinar. → `vision.py`, con los campos
    `no_determinable`, `indicios` y `rotulos` (ver los tres hallazgos de arriba).
  - [x] **Regla de diseño:** la imagen **describe**, el reglamento **decide**. → Cumplida: el
    expediente tiene secciones separadas para la observación, los **rótulos leídos** y la **identidad
    de los coches del dato**. El modelo nunca dicta la sanción.
  - [x] El veredicto pasa por el HITL ya construido (Proyecto 2): aprobación humana antes de emitir.
    → ✅ **HECHO, es el hito 3.14.**

### 🔹 Hito 3.4: Ingesta multimodal del corpus

- **Tareas:**
  - [ ] Extraer los **diagramas reales** del reglamento técnico (verificado: 13 figuras de más de
    300×200 px en 254 páginas, con contenido normativo de verdad — medidas, definiciones como la
    masa del cigüeñal). El resto de las ~1.500 "imágenes" por documento son adornos de página
    repetidos 254 veces.
  - [ ] Describir cada figura con el modelo de visión y **indexar la descripción como texto** en el
    mismo vector store, guardando la ruta de la imagen. Es RAG multimodal sin cambiar la arquitectura:
    se recupera la descripción y se devuelve también la imagen.
  - [ ] Pregunta que hoy no se puede responder y que con esto sí: *"¿qué muestra el dibujo que define
    la masa del cigüeñal?"*.

### 🔹 Hito 3.5: Evaluación del Steward visual → **absorbido por el Hito 3.10**

> Este hito se escribió cuando la evaluación era una idea. Hoy hay pipeline, clips con ground truth y
> una limitación medida (la muestra es de **2 incidentes**), así que su contenido se ha reescrito como
> **Hito 3.10: El número de acierto**, con el estado real y lo que falta. Se deja aquí la referencia
> para no tener dos listas de lo mismo.

Lo que pedía, y dónde está ahora:

| Pedía | Dónde está |
|---|---|
| Conjunto de prueba con ground truth real | **3.10**: 3 clips aportados + los que se obtengan con derechos limpios (3.11) |
| Métricas de coches, maniobra y artículo | **3.10**: medidas **por dimensiones separadas**, para saber dónde falla |
| Reconocer cuándo la imagen no basta | ✅ Ya en el sistema: campos `no_determinable` e `indicios` |
| Expediente por consulta (markdown/PDF) | ✅ Markdown ya; **el PDF y los fotogramas anotados son el 3.12** |

### 🔹 Hito 3.6: Análisis de vídeo de incidente → expediente con pruebas

> **Qué se pide:** darle un vídeo corto de un incidente y que devuelva **qué ha pasado**, en qué
> **categoría** encaja, **qué pruebas** lo sustentan (fotograma a fotograma), **qué artículos** del
> reglamento se infringen y cuál es la **penalización más justa** — o que **no procede ninguna**.

**Verificado antes de diseñar (30/09/2026), con un prototipo que funciona**
(`scripts/prototipo_video_incidente.py`: genera un vídeo sintético, extrae fotogramas y los analiza):

| Comprobación | Resultado | Consecuencia |
|---|---|---|
| ¿Hace falta OpenCV u otra dependencia? | **No**: `ffmpeg` ya está instalado (v9.0) | Cero dependencias nuevas |
| ¿Acepta el modelo **varios fotogramas en una petición**? | **Sí**: con 4 fotogramas describió el movimiento de ambos coches y quién se desvió | Se puede razonar sobre la **secuencia**, no fotograma a fotograma suelto |
| ¿Cuánto cuesta un análisis? | **$0,0038** de media (medido sobre 5 análisis: 9.247–14.380 tokens de salida) | Sigue siendo céntimos: analizar incidentes es prácticamente gratis |

> ⚠️ **Este número se midió DOS veces y las dos eran verdad.** El primer valor (**$0,00034**, con
> 4 fotogramas y 776 tokens de salida) era correcto para la configuración de entonces. El pipeline
> cambió después: hoy se envían **7–12 fotogramas** y el modelo razona **9.247–14.380 tokens** antes
> de responder. El coste subió **~12×**, y el número viejo siguió escrito aquí durante semanas.
>
> **Un número medido tiene fecha de caducidad, y no avisa.** No era un dato falso: era un dato
> caducado, que es más difícil de detectar porque cuando se comprobó, era cierto. Por eso el test de
> regresión de coste (D-3) importa: es lo que hace que un cambio así deje de pasar en silencio.
| ¿Respeta un esquema estructurado? | **Sí**, y además declaró por sí solo lo que **no** podía determinar | El "no lo sé" es obtenible sin pelear con el modelo |
| ⚠️ ¿Basta con repartir los fotogramas? | **No.** Con 4 fotogramas uniformes el contacto cayó **entre** dos y el modelo dijo, con razón, que no podía confirmarlo | **La selección de fotogramas decide lo que el sistema puede ver** |

Esa última fila manda en el diseño: un incidente se decide en décimas de segundo y el muestreo
uniforme lo tira a la basura.

- **Tareas:**
  - [x] **Selección de fotogramas clave, no reparto uniforme.** → Y hay **tres correcciones medidas**
    sobre el diseño inicial: (a) el pico de movimiento **no** es el contacto, va **0,72 s antes**
    (medido), así que los fotogramas van **desde el pico hacia delante**; (b) con **paso fijo de
    0,7 s** y no derivado del tamaño de la ventana, porque con 2 fotogramas en una ventana de 12 s
    quedaban a 12 s y el contacto caía en medio; (c) en clips largos se añaden fotogramas de
    **contexto** repartidos, porque la ventana cubría 2 s de un clip de 18 y **se perdieron dos
    incidentes reales**. Resultado: **$0,00042 y 47 s** frente a $0,0028 y 113 s.
  - [x] **Taxonomía construida desde las decisiones reales.** → `taxonomy.py`: **cobertura 45/45
    (100%) en 10 categorías**. Y dos bugs reales por el camino: `Counter(dict(tuplas))` colapsaba los
    recuentos, y las sanciones con letra ("Five seconds") no se parseaban. **Añadido después**: un
    limpiador de **negaciones**, porque el clasificador leía *"sin que se aprecie un choque"* y sacaba
    "Provocar una colisión" — el informe se contradecía a sí mismo.
  - [x] **Observación estructurada** (esquema Pydantic): coches implicados, trayectorias, contacto
    sí/no, instante, maniobra, condiciones, y **qué no se puede determinar**. → `ObservacionEstructurada`,
    con `no_determinable` obligatorio y dos campos que salieron de medir: **`indicios`** (señales de
    incidente sin contacto visible) y **`rotulos`** (el texto de pantalla, única identidad legítima).
  - [x] **Una prueba por afirmación.** → ✅ **HECHO**: `src/project3_forensic_steward/pruebas.py`
    (`verify_frame_claims`, hermano de `verify_citations`). El informe dice **cuántas afirmaciones
    tienen detrás un fotograma de los que vio el modelo** y marca las que no (medido en el caso A
    real: **3 de 5**). Con dos decisiones que importan: los recuadros por coche se **descartaron a
    propósito** (los `coches_implicados` son texto, no coordenadas, y pedírselas a un modelo que se
    inventa incidentes daría recuadros fabricados), y la tolerancia lleva **tope absoluto** para que
    un fotograma lejano no pase por prueba.
  - [x] **Del hecho al artículo**: la observación alimenta el RAG del Proyecto 1 → artículos
    aplicables con su cita, su sección y su año. → `--reglamento`: cita el artículo **y verifica que
    exista** (la cadena separa los citados de los inventados). Verificado sobre el clip real: 3
    artículos citados, ninguno inventado.
  - [x] **Propuesta de sanción, con el ground truth delante.** → **Corregido tras medir el fallo**:
    el sistema devolvía **la sanción más frecuente del corpus**, y para "provocar una colisión" el
    corpus dice **82% sin sanción** (9 de 11), así que **nunca podía proponer una penalización en una
    colisión**. No era fallo del modelo: predecía la tasa base en vez del caso. Ahora da **el reparto**
    y declara que no es decidible con el vídeo.
  - [x] **HITL antes de emitir** → ✅ **HECHO (hito 3.14)**: `aprobacion.py` +
    `scripts/aprobar_expediente.py`. El expediente firmado guarda **quién aprobó, cuándo y qué
    cambió** respecto a la propuesta. La frase "no sustituye a los comisarios" dejó de ser texto y
    pasó a ser mecanismo.
  - [x] Límites explícitos y visibles: duración máxima del vídeo, número máximo de fotogramas por
    análisis, y aviso cuando la resolución no permite distinguir un contacto. → El expediente cierra
    con **"Lo que NO se ha podido determinar"** y declara el coste y el modelo usado.

**Lo que se reutiliza** (esto no se construye de cero): `ffmpeg` para los fotogramas, el registro de
roles para el modelo de visión, la cadena RAG del Proyecto 1 para los artículos, el HITL y la
memoria del Proyecto 2, la observabilidad dual y la suite de evaluación ya existentes.

### 🔹 Hito 3.7: Expediente visual y demos para LinkedIn

> **Por qué este hito existe como hito y no como "extra":** el objetivo declarado es **construir
> perfil profesional con el proyecto**. Eso convierte la presentación en un entregable de primera
> clase. Un expediente bien presentado vale más que diez funciones invisibles.

**Tareas** — *el seguimiento de este hito vive en la **Fase 3** (hitos 3.10–3.15), donde está el
detalle. Aquí queda solo el resumen para no tener dos listas que se contradigan:*

  - [x] **El expediente como artefacto** — ✅ hecho: markdown + **PDF** + JSON, con las 10 secciones
    (incluidas "firma humana" y "lo que NO se ha podido determinar"). El PDF se genera **leyendo el
    markdown**, así que no pueden divergir. → Fase 3, hito 3.12.
  - [ ] **Fotogramas anotados** — 🟡 **a medias**: el fotograma del contacto va marcado con recuadro
    **y etiqueta de texto** (no solo color: WCAG 1.4.1). Faltan el recuadro por coche y la flecha del
    movimiento. → Fase 3, hito 3.12.
  - [ ] **Legalidad del material** — ⬜ pendiente y **bloqueado en una decisión tuya**. F1 TV y
    YouTube están protegidos. Las tres vías limpias siguen siendo válidas: (1) **grabación propia en
    simulador**, la recomendada; (2) la **reconstrucción sintética** del Hito 3.2, que ya está
    construida; (3) clips **CC con atribución**. Nada de reemitir señal ajena. → Fase 3, hito 3.11.
  - [ ] **El vídeo de demo (2–3 min, guion fijo)** — ⬜ pendiente, y **ahora es viable**: con la caché
    del hito 3.13 la demo puede ser **en directo** (un clip ya analizado responde en 0,04 s) sin
    fingir tiempo real. Para un clip nuevo hay que esperar ~95 s y **se dice en la demo**. → Fase 3,
    hito 3.15.
  - [x] **Los números que se pueden presumir** — ✅ **medidos**, no estimados: coste por incidente,
    latencia desglosada (modelo 74 %, fotogramas 26 %) y el **acierto por dimensiones con su `n`**.
    → [`hallazgos_evaluacion_steward.md`](hallazgos_evaluacion_steward.md).
  - [ ] **Lo que NO conviene afirmar en LinkedIn** — ⬜ pendiente, pero el material ya está escrito
    en el README y en los hallazgos: no sustituye a los comisarios; no puede decidir la sanción con
    el vídeo; no ve el contacto si el ángulo no lo muestra; y **se midió que los modelos de visión se
    inventan incidentes**. → Fase 3, hito 3.15.

---

### 🔹 Hito 3.8: Coste y tokens del análisis de vídeo

> **Por qué este hito es aparte:** el análisis de vídeo es la función que más tokens gasta de todo el
> proyecto (cada fotograma es una imagen entera), y es la que se va a usar en las demos. Sin medirlo,
> "optimizar costes" es adivinar. Se midió antes de escribir, y **tres de las cuatro intuiciones
> resultaron falsas**.

**Lo medido** (`scripts/benchmark_video_cost.py`, 4 fotogramas, `deepseek-v4-flash-vision-exp`
a $0,14/M entrada y $0,28/M salida):

| Configuración | Tokens entrada | Coste | Qué enseña |
|---|---|---|---|
| 1280×720 | **2.444** | $0,00076 | Subir resolución cuesta **2,7×** más |
| 640×360 | **900** | $0,00055 | ~200 tokens por imagen |
| 320×180 | **900** | $0,00055 | **Idéntico.** Por debajo de 640×360 no se ahorra nada |
| Salida (prompt "corto" vs "largo") | — | — | **No cambia el coste**: el gasto está en el razonamiento, no en el formato |

1. **Hay un suelo de facturación por imagen.** 640×360 y 320×180 cuestan **exactamente lo mismo**
   (900 tokens). Bajar de 640×360 no ahorra un céntimo y solo pierde detalle. → **Fijar los
   fotogramas en ~0,23 MP** y no gastar esfuerzo por debajo.
2. **La salida pesa más que la entrada.** Con salida a 2× el precio, la respuesta fue el **55–77 %**
   del coste. Ahí está el dinero, no en las imágenes.
3. ⚠️ **El modelo de visión es de razonamiento y se atasca.** Medido: consumió **1.500, 4.000 y
   8.000** tokens íntegros en `reasoning_content` y devolvió **0 caracteres de respuesta**
   (`finish_reason=length`). Y es **no determinista**: la misma llamada que dio un JSON correcto en
   el prototipo devolvió vacío al repetirse.
4. ⚠️ **Ese fallo es SILENCIOSO.** Un HTTP 200 con contenido vacío parece "el sistema no encontró
   nada", cuando en realidad **el modelo nunca contestó**. Es un problema de corrección disfrazado de
   problema de coste: por eso el fallo se arregla antes de construir la demo (3.7) sobre él.
5. **El prompt corto no sirvió de nada.** La hipótesis era que un esquema de salida más breve
   reduciría el gasto; se midió y **el formato no mueve el coste** (900 → 873 tokens de entrada: el
   texto del prompt son ~27 tokens frente a ~200 por imagen). La palanca no es escribir menos, es
   **mandar menos imágenes y no dejar que el razonamiento se desboque**.

- **Tareas:**
  - [x] **Detectar el fallo, no confundirlo con un resultado.** → `FalloVision`. Y medido: el modelo
    de visión es de **razonamiento** y gasta **entre 5.000 y más de 16.000 tokens** pensando antes de
    escribir nada, sin ser estable (con 4.000 y 8.000 falla; una ejecución quemó **46.194 caracteres**
    sin responder). **Y un respaldo que se inventa cosas es más peligroso que no tener respaldo**: el
    que había metía en silencio el modelo menos fiable del banco.
  - [x] **Fijar la resolución en el suelo de facturación** (~0,23 MP) y comprobarlo por proveedor.
    → Fijada en **640×360**, que es donde el coste deja de bajar.
  - [x] **Localizar el incidente sin gastar tokens.** → 24 fotogramas a **160×90** con Pillow: **$0**.
    El coste real medido: **$0,00042 por análisis** con los fotogramas concentrados.
  - [ ] **Escalonado grueso → fino.** Pasada barata a baja resolución para localizar; pasada a alta
    resolución **solo del recorte** donde ocurre el incidente. → **Pendiente.** Es la palanca que
    queda, y ataca el coste donde de verdad está (la salida del modelo, no la imagen).
  - [x] **Presupuesto por análisis con aborto.** → Clase `Presupuesto`, comprobada **antes** de llamar.
  - [x] **Caché del análisis.** Reanalizar el mismo vídeo cuesta **$0 y 0,04 s** → ✅ **HECHO, es el
    hito 3.13**: `cache_vision.py` + `preparar()` reutilizando su caché. Medido: **7.831×** más
    rápido. La clave lleva modelo, pregunta y nº de fotogramas, no solo el vídeo.
  - [x] **Coste por análisis en la observabilidad.** → El expediente cierra con el coste. Y el
    agujero detectado sigue documentado: un modelo sin precio en la tabla reporta coste **desconocido,
    no cero**.
  - [ ] **Test de regresión de coste en la suite.** → **Pendiente.** Un proyecto que vigila su coste
    con un test lo demuestra; uno que lo promete en el README, no.

**La lección que se lleva al resto del proyecto:** medir antes de optimizar. De las cuatro
intuiciones de partida, dos eran falsas (el prompt corto y bajar la resolución) y una escondía un
fallo de corrección (el modelo que se atasca). Ninguna de las tres se habría visto sin medir.

### 🔹 Hito 3.9: Sincronizar la grabación con la telemetría, sin calibrar a mano

> **Qué resuelve:** FastF1 dice en qué **vuelta** ocurre cada incidente, pero no en qué **segundo del
> vídeo**. Sin esa equivalencia, los clips salen de otro momento de la carrera — y un desfase
> equivocado **no da error**: da un vídeo donde no pasa nada, que es peor porque parece que el sistema
> falló al analizar.
>
> **Por qué es un hito y no un detalle:** hasta ahora el desfase se medía **a mano** (leyendo
> fotogramas uno a uno) y se **escribía en el código**. Ese número solo valía para esa grabación:
> cambiar de carrera obligaba a recalibrar a ojo.

- **Tareas:**
  - [x] **Automatizarlo entero.** `scripts/sincronizar_automatico.py`: el contador de vueltas de la
    pantalla es un reloj que cambia una vez por vuelta, así que se **extrae solo esa franja**
    (200×30 px, **7.804 recortes en 83 s**) y se detectan los cambios **por píxeles** (gratis, local).
    El modelo solo se usa para anclar qué vuelta es cada tramo (~50 lecturas de una imagen diminuta).
  - [x] **Calcular el desfase por mediana, con su incertidumbre.** Los mínimos cuadrados **se van
    enteros** con pocos pares y un outlier (daban pendientes de 0,92 a 1,09); la mediana no se mueve,
    y la desviación absoluta mediana da la incertidumbre real.
  - [x] **No afirmar la pendiente si no es medible.** Con menos de ~1.500 s de línea base, un error de
    5 s en un extremo ya inventa una pendiente del 1%. El programa **lo dice** en vez de dar un número.
  - [x] **Veredicto explícito y leído por el cortador.** Una sincronización imprecisa **no se usa**: se
    dice. Y `cortar_incidentes.py` **lee** la calibración en vez de llevarla escrita, declarando de
    dónde viene y su incertidumbre.
- **Resultado medido (carrera completa, 2 h):**
  ```
  pares (video, datos): 50            <- las 51 vueltas
  desfase (mediana): 2892.5s | incertidumbre (MAD): 14.5s
  VEREDICTO: ACEPTABLE CON AVISO: sirve para cortar clips de mas de 29s
  ```
  **Contraste**: la calibración manual —leyendo fotogramas a mano— dio **2890,7 s**. **1,8 s de
  diferencia.** Y el incidente del turno 1, que a mano se situó en t≈4582 s, sale en **t=4581 s**.
- **Límite que queda, medido:** la detección por píxeles tiene **397 falsos positivos para 51 vueltas**
  (el fondo del gráfico es semitransparente y cambia solo). Se probaron **tres formas** de separarlos y
  ninguna funcionó: la fuerza no distingue (los falsos positivos son tan fuertes como las transiciones)
  y descartar los intervalos ambiguos dejó el análisis con **un solo par**. El desfase mediano es bueno
  (±2 s), pero **cada corte se dispersa ±14 s**. Lo arreglaría aislar el texto con **OCR** en vez de por
  umbral de brillo. Detalle completo en `docs/sincronizacion_video.md`.

---

## 🎯 Fase 3: de "funciona" a "demuestra que funciona" (lo que falta para el post)

> **El objetivo declarado es un post en LinkedIn que demuestre eficacia.** Eso no se consigue
> añadiendo funciones: se consigue **midiendo**, con **material que se pueda publicar** y con una
> **prueba visual**. Esta fase es la que separa "tengo un sistema" de "puedo demostrar que sirve".
>
> No es una lista de deseos: cada hito sale de un bloqueo **verificado** hoy.

### 🔴 Los tres bloqueos, verificados

| Bloqueo | Evidencia | Consecuencia |
|---|---|---|
| **No hay número de acierto** | La muestra real es de **2 incidentes** (Colapinto y Lindblad). El sistema detectó 1 de 2 y acertó la categoría en el que detectó | "Funciona" sin número no es demostrar eficacia. Con n=2, un caso es el 50% |
| **El material no se puede publicar** | Los clips aportados son **re-subidas de la retransmisión**: llevan marca de agua `me/Santuario_F1` y la F1 está protegida | Publicarlos en LinkedIn es un strike de copyright, no una demo |
| **No hay prueba visual** | El expediente lleva una **tira de fotogramas sin anotar**. No señala dónde está el contacto ni a qué coche se refiere cada afirmación | Un informe sin imagen anotada es una opinión con formato bonito |

### 🔹 Hito 3.10: El número de acierto (conjunto etiquetado y medida honesta)

> **Por qué primero:** es lo único que convierte "el sistema funciona" en "el sistema acierta X de Y".
> Y hay que hacerlo **antes** de grabar la demo, porque el guion se escribe alrededor de los números.

- **Tareas:**
  - [ ] **Conjunto de 10–15 incidentes etiquetados** con ground truth de la FIA: los mensajes de
    dirección de carrera de FastF1 ya traen coches, tipo y **sanción final**. No lo genera ningún LLM.
    Los 3 clips actuales (Colapinto 43 → Gasly/Norris, Lindblad 41 → Lawson, Antonelli 12) son el
    arranque; faltan los que se puedan obtener con derechos limpios (hito 3.11).
  - [ ] **Medir por dimensiones separadas, no un solo número.** Detección (¿hay incidente?),
    categoría, coches implicados, artículo citado y sanción propuesta. Un "acierto del 80%" que mezcla
    las cinco esconde justo lo que interesa saber: **dónde falla**.
  - [ ] **Reportar `n` y el intervalo**, no solo el porcentaje. Con 10 casos, cada uno vale 10 puntos;
    decir "acierta el 90%" sin decir "sobre 10" es lo que hace un perfil que no ha medido nada.
  - [x] **Script de evaluación reproducible** — ✅ **HECHO**. `scripts/evaluar_steward.py`, con el
    conjunto etiquetado en `data/processed/casos_evaluacion.jsonl` (ground truth de los mensajes de
    dirección de carrera de la FIA, que no los genera ningún LLM). Mide **por dimensiones separadas**
    (detección, categoría, coches, "no concluyente") con su `n` cada una, y **se niega a dar un número
    único**: un "80%" que mezcla las cuatro esconde justo lo que interesa saber.
  - [ ] **Ampliar el conjunto etiquetado a 10–15 incidentes** — ⬜ pendiente. Hoy hay **3 casos**
    (Colapinto/43, Lindblad/41 y Antonelli/12 como control negativo). **Es el cuello de botella real
    del hito**, no el script.
  - [ ] **Medir el acierto en lo que el sistema dice que NO sabe.** Un steward automático que declara
    "no concluyente" cuando no ve el contacto **tiene razón** en ese caso: contarlo como fallo sería
    medir mal. Es una dimensión propia.
- **Criterio de salida:** una tabla con `n`, el acierto por dimensión y los casos donde falla, con su
  explicación. **Los fallos publicados valen más que los aciertos presumidos.**

### 🔹 Hito 3.11: Material de demo con derechos limpios (y cómo verificarlo)

> **Por qué es un hito y no un trámite:** sin esto no hay post. Y descubrirlo *después* de grabar la
> demo cuesta el trabajo entero.

- **Tareas:**
  - [ ] **Grabación propia en simulador** (iRacing, Assetto Corsa, F1 25): es material propio, se ve
    realista y se produce en media hora. **Vía recomendada.** Se provoca el incidente a propósito y se
    graba solo ese momento.
  - [ ] **La reconstrucción sintética del hito 3.2 como segunda vía** (ya está construida: hay GIFs en
    `data/outputs/reconstrucciones/`). Es original del proyecto y demuestra que sabes **generar** los
    datos que no puedes usar. Es el activo más difícil de copiar de todo el portfolio.
  - [ ] **Verificación automática antes de publicar**: un script que compruebe (a) que el clip está
    fuera del control de versiones (`git check-ignore`), (b) que no lleva marca de agua de una
    re-subida, y (c) que la fuente es propia o CC con atribución. **Un vídeo retirado por copyright
    hace más daño al perfil que un vídeo que no se publicó.**
  - [ ] **Requisitos del clip, medidos** (no preferencias): 3–10 s; los dos coches en el encuadre; los
    2–3 s previos incluidos; sin HUD tapando la acción; y **el rótulo del piloto visible** si existe,
    porque es la única identidad legítima en metraje de retransmisión.
  - [ ] **Un clip donde el contacto esté DENTRO del encuadre.** Verificado que no sirve cualquier
    plano: en el onboard del coche que **causa** el incidente, los coches golpeados van a su lado,
    fuera de cuadro. El onboard útil es el de la **víctima**.

### 🔹 Hito 3.12: Prueba visual — fotogramas anotados

> **Por qué:** el post necesita **una imagen que pruebe la afirmación**. Hoy el expediente enseña una
> tira de fotogramas sin señalar nada, y el lector tiene que creerse el texto.

- **Tareas:**
  - [x] **El expediente en PDF** — ✅ **HECHO**. `src/project3_forensic_steward/informe_pdf.py` +
    `scripts/analizar_incidente.py` (sale por defecto, `--sin-pdf` para omitirlo). Lleva encabezado,
    las 10 secciones, la tira de fotogramas **dentro** y el pie con la declaración de límites en cada
    página. **Renderiza el markdown, no lo reconstruye**: así el PDF y el `.md` no pueden divergir.
  - [x] **Marca del instante de contacto** — ✅ (recuadro + etiqueta de texto, no solo color: WCAG 1.4.1).
  - [ ] **Recuadro en cada coche implicado y flecha del movimiento** — ⬜ pendiente. Hoy solo se marca
    el fotograma del contacto; los coches no están identificados sobre la imagen.
  - [x] **Una prueba por afirmación** — ✅ **HECHO**. `src/project3_forensic_steward/pruebas.py`
    (`verify_frame_claims`, hermano de `verify_citations`). El informe dice **cuántas afirmaciones
    tienen detrás un fotograma de los que vio el modelo** y marca las que no. Medido en el caso A
    real: **3 de 5**.

    Dos decisiones que valen más que el código:
    - **Los recuadros por coche se descartaron a propósito.** Los `coches_implicados` son
      descripciones de texto, no coordenadas. Pedirle coordenadas a un modelo que **se inventa
      incidentes** daría recuadros fabricados: una imagen que *parece* prueba y no lo es. Se cambió
      una prueba visual que mentiría por una comprobación que no puede mentir.
    - **La tolerancia lleva tope absoluto (0,75 s).** Sin él, con fotogramas separados 5 s la
      tolerancia salía 2,5 s y daba por sustentada una afirmación sobre un instante que **ninguna
      imagen mostraba**. La pregunta correcta no es "¿hay un fotograma cerca?" sino **"¿hay un
      fotograma que muestre ESE momento?"**.
  - [ ] **Resaltar los indicios**: cuando el sistema no ve el golpe pero sí la consecuencia (un coche
    cruzado, fuera de trazada), la anotación tiene que señalarlo. Es la diferencia entre "no pasó nada"
    y "pasó algo y no lo veo", y visualmente se entiende al instante.

### 🔹 Hito 3.13: Que la demo se pueda ver (latencia y caché)

> **Por qué:** un análisis tarda hoy **100–150 s** (el modelo de visión razona ~7.000 tokens antes de
> responder). En un vídeo de 2–3 minutos **sin cortes ocultos** —que es lo que le da valor— eso es el
> vídeo entero para un solo caso.

- **Tareas:**
  - [x] **Caché del análisis** — ✅ **HECHO**. `src/project3_forensic_steward/cache_vision.py`.
    Reanalizar el mismo clip es **$0 y 0 s**. Y la clave **no es solo el hash del vídeo**: lleva
    modelo, pregunta, nº de fotogramas y verificación, porque cachear solo por el vídeo devolvería el
    resultado del **modelo anterior** — el mismo error que BUG-023 (una caché que convirtió un fallo
    transitorio en permanente) con otra cara. `--forzar` para repetir la llamada.
  - [x] **Medir el desglose de la latencia** — ✅ **HECHO**. `scripts/medir_latencia.py`, medido sobre
    los 3 clips reales:

    | Fase | En frío | En caliente | Qué es |
    |---|---|---|---|
    | Fotogramas (ffmpeg) | **~25 s** | 0,01 s | extracción + localización |
    | Modelo de visión | **62–81 s** | 0 s | razona ~7.000 tokens antes de responder |
    | Precedentes (local) | ~0 s | ~0 s | sin LLM, sobre el corpus |
    | **TOTAL por clip** | **113 s** de media (rango 63–181 s) | **0,0 s** | |

    **Dónde domina: el modelo (74%), pero los fotogramas eran un 26% real** — y se pagaban **enteros
    en cada ejecución**, porque la caché del modelo no bastaba: la extracción con ffmpeg se repetía
    igual. Ese fue el hallazgo del hito. **La caché acelera el análisis 7.831×.**
  - [x] **Decidir con el dato delante** — ✅ **DECIDIDO**: con la caché, **la demo puede ser en
    directo**. Un clip ya analizado responde en 0,04 s, así que se puede enseñar el sistema de verdad
    sin fingir nada. Para un clip nuevo hay que esperar ~95 s, y eso **se dice en la demo** en vez de
    esconderlo con un corte: el roadmap prohíbe fingir tiempo real.
  - [x] **Fijar la resolución en el suelo de facturación** (~0,23 MP) y comprobarlo por proveedor: es
    una regla de facturación, no una intuición. → Fijada en **640×360** (hito 3.8).

### 🔹 Hito 3.14: Aprobación humana real (que "apoyo al triaje" sea un mecanismo)

> **Por qué:** el expediente termina con una sección que dice *"pendiente de revisión, no tiene validez
> sin la aprobación de un comisario"*. Hoy eso es **texto**: no hay nada que apruebe. La afirmación
> "no sustituye a los comisarios" es el argumento más fuerte del proyecto, y sin mecanismo es una frase.

- **Tareas:**
  - [x] **Reutilizar el HITL del Proyecto 2** (`interrupt()` + `Command(resume=...)`), que ya está
    construido y verificado sobre HTTP. → Implementado en `src/project3_forensic_steward/aprobacion.py` +
    `scripts/aprobar_expediente.py` (08/10/2026).
  - [x] **El expediente firmado**: quién aprobó, cuándo y **qué cambió** respecto a la propuesta
    automática. Un humano que corrige al sistema es la mejor prueba de que el sistema es una
    herramienta y no un oráculo. → `render_firma` + campos de firma (`que_cambio`, `firmado_en`,
    `sancion_corregida`); verificado contra el expediente real de Colapinto (clave `5757472dfbe9448a`).
  - [ ] **En la demo, enseñar la corrección humana**, no solo el resultado final. Es lo que distingue
    este proyecto de "un LLM que opina sobre F1". → Depende del clip de simulador (persona, hito 3.11).

### 🔹 Hito 3.15: El guion y los números que se pueden presumir

- **Tareas:**
  - [ ] **El vídeo de 2–3 min, con guion fijo**: se le da el vídeo al sistema → **extracción de
    fotogramas** → **observación** con lo que NO puede determinar → **artículos citados** con su
    referencia → **sanción propuesta** (o "no decidible", que también es un resultado) → **aprobación
    humana** → **expediente final**. Sin cortes ocultos: el valor está en ver el proceso.
  - [ ] **La tabla de números medidos** (no estimados): coste por incidente, latencia real, acierto por
    dimensión con su `n`, y el acierto de recuperación del artículo (0,76, N=3) con su precisión de citas.
  - [ ] **La sección "lo que este sistema NO hace"**, en el propio post: no sustituye a los comisarios;
    no puede decidir la sanción con el vídeo; no ve el contacto si el ángulo no lo muestra; y **se
    midió que los modelos de visión se inventan incidentes**, por eso hay segunda opinión y campo de
    indicios.
  - [ ] **Lo que NO conviene afirmar**: que sustituye a los comisarios. Prometer de más es la forma más
    rápida de que un perfil técnico lo desmonte en los comentarios — y este sistema ya demuestra que
    **sabe decir "no lo sé"**, que es un argumento mucho más fuerte que un adjetivo.

> **El titular honesto y comprobable**: *"de N incidentes reales acertó la detección en X, la categoría
> en Y, y declaró 'no concluyente' en Z — que era lo correcto en esos casos"*. Vale más que cualquier
> superlativo, y no se puede rebatir.

---

## 🧪 Fase 4: el pack de QA (de "proyecto que funciona" a "proyecto que se puede auditar")

> **Por qué esta fase existe.** La Fase 3 produce **evidencia de eficacia** (números, demo, material
> publicable). Esta produce **evidencia de proceso**: cómo se planificó el testing, cómo se registraron
> los defectos, cómo se trazaron los requisitos y qué se declara sin cubrir.
>
> El proyecto ya **era** un portfolio de QA sin llamarlo así: 292 tests, 33 defectos reales con causa
> raíz, benchmarks de fiabilidad, fallos silenciosos encontrados y corregidos. Lo que faltaba no era
> trabajo, era **el envoltorio que lo hace legible para quien contrata QA**: un plan, un registro, una
> matriz y un índice. Eso es lo que se construyó aquí.

### 🔹 Hito 4.1: Plan de pruebas y registro de defectos ✅ *(hecho)*

- [x] **`docs/qa/test_plan.md`** — sistema bajo test (los 3 componentes), alcance, **perfil de riesgo**
      ("su modo de fallo más peligroso no es un crash, es una respuesta incorrecta con confianza"),
      estrategia por nivel, criterios de entrada y salida.
- [x] **`docs/qa/defect_register.md`** — **33 defectos, 33 cerrados, 0 abiertos** (6 Críticos,
      11 Altos, 14 Medios, 2 Bajos) en formato Jira: ID, severidad, tipo, quién lo encontró,
      reproducción, causa raíz, evidencia, corrección y **test de regresión**.
- **Criterio de salida:** ningún defecto sin causa raíz y sin test que lo proteja. Cumplido.

### 🔹 Hito 4.2: Smoke suite (la puerta antes de una release) ✅ *(hecho)*

- [x] **`tests/test_smoke.py` — 28 casos en 5 s.** Sin red, sin claves, sin corpus, sin ffmpeg:
      corre en cualquier máquina.
- [x] **Cubre el camino crítico de los tres componentes Y los defectos de mayor severidad.** Cada
      test que protege un fallo histórico lleva su `BUG-xxx`: una suite que no protege los fallos que
      **ya ocurrieron** es decoración.
- **Criterio de salida:** si el smoke suite falla, no se llama "released" a nada. Cumplido.

### 🔹 Hito 4.3: API testing (contrato, negativos y transiciones) ✅ *(hecho)*

- [x] **`docs/qa/api_collection.json`** — colección de Postman con **8 peticiones**: contrato,
      negativos y **transiciones de estado** (chat → captura `trace_id` → feedback lo consume; la
      aprobación HITL sobre un hilo que no está pausado).
- [x] **`tests/test_api_contract.py` (8 casos, sin red).** Encontró **3 huecos de validación** que
      ahora son BUG-030/031/032: mensaje vacío que gastaba una llamada al proveedor, decisión HITL
      como cadena libre (una errata dejaba el grafo en un estado indefinido) y valor de feedback sin
      rango (contaminaba el dashboard de calidad).
- **Criterio de salida:** el contrato se puede verificar sin leer el código. Cumplido.

### 🔹 Hito 4.4: Trazabilidad de requisitos (con los huecos declarados) ✅ *(hecho)*

- [x] **`docs/qa/traceability_matrix.md`** — 19 requisitos → criterios de aceptación → tests.
      **Una matriz que reporta 100% de cobertura normalmente miente**; esta declara 16 cubiertos,
      2 parciales y 1 sin cubrir, con el motivo y el riesgo aceptado.
- **Criterio de salida:** se puede responder "¿esto está probado?" sin abrir el código. Cumplido.

### 🔹 Hito 4.5: Sesiones exploratorias documentadas ✅ *(hecho)*

- [x] **`docs/qa/exploratory_sessions.md`** — 5 sesiones con carta, timebox, hallazgos y **lo que se
      refutó**. De aquí salieron **13 de los 33 defectos (~40%)**, y cuatro creencias equivocadas
      ("la rejilla induce invención", "más fps mide mejor", "un segundo modelo sirve de referencia")
      que cambiaron la arquitectura más que los propios defectos.
- **Criterio de salida:** cada sesión declara qué creía antes y qué resultó ser falso. Cumplido.

### 🔹 Hito 4.6: Accesibilidad WCAG medida ✅ *(hecho)*

- [x] **`docs/qa/accessibility_review.md`** — contraste **calculado**, no estimado: la etiqueta de
      contacto estaba en 6,92:1 (pasa AA, se queda a 0,08 de AAA) y son 5 valores de color.
      El `alt` de la tira **no describía nada** (`![tira de fotogramas]`) y ahora lleva los hechos.
- [x] **4 comprobaciones automatizadas en el smoke suite** — el hueco que la matriz declaraba
      ("accesibilidad sin comprobación automática") se cerró con tests, no con una promesa.
- **Criterio de salida:** las comprobaciones de WCAG que se pueden automatizar, automatizadas.
  La revisión a nivel de documento sigue siendo manual y **se declara como tal**.

### 🔹 Hito 4.7: CI — que la suite se ejecute sola ✅ *(hecho)*

- [x] **`.github/workflows/ci.yml`** — `ruff` + suite completa con cobertura + **smoke suite como paso
      propio** (para que se vea cuándo falla *esa* puerta y no un test cualquiera). YAML validado con
      el parser real, no a ojo.
- [ ] **Badge de estado en el README** — ⬜ pendiente de que el repo tenga remoto. Un badge apuntando
      a un repo que no existe es una imagen rota, no una verificación.
- **Criterio de salida:** un push que rompe un test se ve en GitHub sin que nadie lo cuente.
  **Cumplido en cuanto se suba**; hoy el workflow está listo y sin remoto al que dispararse.

### 🔹 Hito 4.8: Cobertura de código medida ✅ *(hecho)*

- [x] **`docs/qa/coverage_report.md`** — **72,38% real** (3.374 sentencias, 932 sin cubrir), con tabla
      por módulo y **umbral declarado de 70%** en `pyproject.toml` (deliberadamente por debajo del
      valor medido: un umbral pegado al valor actual convierte cualquier refactor en un fallo de CI y
      acaba desactivado).
- [x] **`scripts/qa/cobertura_por_modulo.py`** — la tabla se **regenera**, no se cita. Marca en rojo
      los módulos críticos por debajo del 70%.
- **El hallazgo:** el módulo más bajo es `telemetry.py` (**38%**), justo el que sostiene la regla de
  datos del proyecto. Leídas las líneas sin cubrir, son **exactamente la frontera con FastF1**:
  `aggregate_telemetry` y `segment_deltas` —las funciones puras que convierten la telemetría en los
  agregados que el modelo puede ver— **sí están cubiertas**. La lógica está probada; el I/O no. Son
  dos riesgos distintos, y meterlos juntos en "38%" engañaría en las dos direcciones.
- **Criterio de salida:** la cobertura es un dato publicado con su umbral y sus huecos nombrados
  (fixture de sesión FastF1 grabada, conversación multi-turno guionizada). Cumplido.

> **El titular de esta fase**: *"33 defectos, todos cerrados, cada uno con su causa raíz y su test de
> regresión; 292 tests; y un smoke suite de 5 segundos que protege justo los fallos que ya pasaron"*.
> Eso es un STLC completo, y es lo que pide la oferta.

---

## 🛠️ Mejoras recomendadas (ordenadas por retorno)

> Cada una sale de un problema **medido**, no de una intuición.

| # | Mejora | Por qué (evidencia) |
|---|---|---|
| 1 | **Expansión de consulta** | Es la única palanca que ataca la causa real del 60 %: los fallos son de **vocabulario** (la decisión dice *"unnecessarily impeded"* y el reglamento lo formula de otra manera). Generar sinónimos/variantes con el modelo barato antes de recuperar, y medir el antes/después sobre los mismos 15 casos |
| 2 | **Decidir qué hacer con Ragas** | Se ha peleado con 5 problemas distintos: import roto con LangChain 1.x, Groq rechaza `n>1`, la API de Responses también rechaza `n`, juez de razonamiento sin presupuesto (`LLMDidNotFinish`) y tope diario de tokens. Con `RAGAS_JUDGE_MAX_TOKENS=12000` y un juez de `/chat/completions` **sí da valores** (`context_recall` 0,75), pero tarda ~30 s por caso y pierde la mitad. Opciones: (a) subconjunto pequeño + presupuesto alto, (b) sustituirlo por métricas propias, que ya son la base |
| 3 | **Ampliar el corpus de decisiones** (45 → cientos) | La evaluación son 15 casos y 11 sobre dos artículos. Es la mayor palanca sobre la calidad de la evaluación. El portal no es paginable por HTTP: hace falta otra vía de descubrimiento |
| 4 | **Medir el *pit loss* por circuito** ✅ **HECHO** | Era un valor fijo (22 s) descrito como "el parámetro que más mueve el resultado". Medido: **21,9–26,6 s** entre circuitos (global **23,49 s**, n=143). Y al medir su efecto, la afirmación **se desmintió**: mover ±2 s cambia la recomendación en **3 de 2506 escenarios (0,12 %)**. Ver `docs/hallazgos_pit_loss.md` |
| 5 | **Caché de respuestas del LLM para la evaluación** | Reevaluar cuesta minutos y dinero. Guardar respuesta+contextos por (pregunta, modelo) hace que ajustar una métrica sea instantáneo |
| 6 | **Coste y latencia por rol desde Langfuse** | Ya hay trazas con tokens y coste. Falta la vista agregada que responde "¿cuánto me cuesta cada rol y cuánto tarda?" |
| 7 | **Streaming en la API** | Prometido en el roadmap y no hecho. Menos crítico de lo que parecía (el cuello de botella es FastF1, 2–3 s), pero es lo esperable en una demo |
| 8 | **Empaquetado y demo** | `docker compose` del agente + API (como ya se hizo con Langfuse) y una CLI/frontend para no depender de `curl` |
| 9 | **Guardarraíl de versiones** | Avisar cuando una pregunta mezcla el esquema de numeración de 2025 con el de 2026. El corpus tiene ambos y responder con el año equivocado es un error silencioso |
| 10 | **Recomendar la sanción, no solo el artículo** | El ground truth de las decisiones incluye la sanción (*"fined €100"*, *"5-second penalty"*). Hoy se mide el artículo; se puede medir también si la sanción propuesta coincide con la real. **Ojo:** ya se midió que devolver la sanción más frecuente del corpus **no puede acertar una penalización en una colisión** (la moda es "sin sanción", 82%). La sanción hay que **decidirla con señales del caso**, no copiarla del corpus |
| 11 | **OCR en la sincronización vídeo ↔ telemetría** | El desfase mediano ya es bueno (±2 s frente a la calibración manual), pero **cada corte se dispersa ±14 s** porque la detección por píxeles tiene 397 falsos positivos para 51 vueltas. Aislar el texto del contador con OCR en vez de por umbral de brillo es lo que lo arregla |
| 12 | **Test de regresión de coste** | El análisis de vídeo es la función que más tokens gasta. Si alguien sube el número de fotogramas o la resolución, el test debe fallar **y decir cuánto sube**. Un proyecto que vigila su coste con un test lo demuestra; uno que lo promete en el README, no |
| 13 | **Comparar el acierto entre los modelos de visión** | Ya hay banco (`scripts/benchmark_vision_fiabilidad.py`) y resultados: `qwen3.8-flash` se inventa incidentes **4 de 4**, `minimax-m3` 1 de 2, `deepseek` 0. Repetirlo con cada modelo nuevo del plan **antes** de usarlo es lo que evita que un cambio de modelo meta un fabricante en producción |

---

## 🏎️ Recursos de Datos y Documentación

- **Librería FastF1:** [https://docs.fastf1.dev/](https://docs.fastf1.dev/)
- **Documentos Oficiales FIA:** [https://www.fia.com/regulation/category/110](https://www.fia.com/regulation/category/110)
- **API OpenF1:** [https://openf1.org/](https://openf1.org/)
- **LangGraph Docs:** [https://langchain-ai.github.io/langgraph/](https://langchain-ai.github.io/langgraph/)
- **Langfuse Docs:** [https://langfuse.com/docs](https://langfuse.com/docs)
- **LangSmith Docs:** [https://docs.smith.langchain.com/](https://docs.smith.langchain.com/)
