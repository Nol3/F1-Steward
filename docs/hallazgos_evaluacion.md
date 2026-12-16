# Evaluación del FIA Virtual Steward (Hito 1.5)

## 1. El ground truth no está inventado: sale de las decisiones reales

Lo habitual en un tutorial de RAG es generar el dataset de evaluación con un LLM. Aquí no hace
falta, y es mejor no hacerlo: cada **Stewards' Decision** trae un campo `Infringement` que **cita el
artículo infringido**. Es decir, para cada incidente real sabemos cuál es el artículo correcto sin
que ningún modelo opine.

De las 45 decisiones descargadas (Hito 1.1):

| | Decisiones | Qué se hizo |
|---|---|---|
| Citan artículos que **existen** en el corpus | **15** | Se usan como casos de prueba |
| Citan el Código Deportivo Internacional (`Appendix L, Art 2(d)`) | 29 | **Se descartan** |
| Sin artículo citado | 1 | Descartada |

Descartar las 29 es una decisión de diseño, no un atajo: esos artículos están en **otro** documento
de la FIA que no forma parte del corpus. Preguntar por ellos mediría la ausencia de un PDF, no la
calidad del sistema. Un test debe poder responderse con lo que hay.

**Reparto de los 15 casos** (refleja los incidentes que de verdad llegan a comisarios):

| Artículo esperado | Casos | Incidente |
|---|---|---|
| `B1.6.3` | 7 | Exceso de velocidad en el pit lane |
| `B1.8.6` | 4 | Salirse de la pista y ganar ventaja |
| `B4.1.1` | 2 | Impedir innecesariamente a otro piloto |
| `B1.6.2` | 1 | — |
| `B8.2.2` | 1 | Elementos de unidad de potencia |

```bash
uv run python -m src.project1_virtual_steward.evaluate --build
```

## 2. Ragas solo se puede usar a medias con Groq (y está documentado)

Dos problemas encontrados, con su evidencia:

**(a) Ragas 0.4.3 no importa con LangChain 1.x.** Hace
`from langchain_community.chat_models.vertexai import ChatVertexAI`, módulo que
`langchain-community 0.4` **eliminó** (Vertex AI se movió a su propio paquete). Ragas declara sus
dependencias de LangChain **sin fijar versión**, así que el resolver instala una combinación que no
funciona. Arreglado con un shim de cuatro líneas en `ragas_compat.py` (Ragas solo usa esa clase para
comprobaciones de tipo opcionales). Bajar todo el stack a LangChain 0.3 no es opción: el proyecto
usa `langchain_classic` y `langchain-qdrant`, que son de la 1.x.

**(b) Groq rechaza `n > 1`** (`'n': number must be at most 1`). Ragas pide 3 generaciones para
`answer_relevancy` y para `context_precision`, y ambas devuelven `nan`. Comprobado con una muestra:

```
faithfulness: OK -> {'faithfulness': [1.0]}
context_recall: OK -> {'context_recall': [1.0]}
context_precision: nan
answer_relevancy: nan
```

En lugar de forzar la herramienta, cada cosa se mide con el instrumento más fiable disponible:

| Métrica | Instrumento | Resultado | Por qué |
|---|---|---|---|
| `retrieval_hit` | Determinista | ✅ 0,60 | ¿Está el artículo correcto entre las fuentes? Ground truth real, sin juez |
| `citation_precision` | Determinista | ✅ 0,77 | ¿Las citas de la respuesta existen en las fuentes? (anti-alucinación) |
| `citation_hit` | Determinista | ✅ 0,60 | ¿Citó el artículo correcto? Es el objetivo final |
| `faithfulness` | **Ragas** | ⚠️ 0,34 en **11 de 15** | Funciona, pero 4 casos quedaron `nan` y el presupuesto de tokens no permite repetirlo |
| `context_recall` | **Ragas** | ❌ **todo `nan`** | No dio ni un valor limpio en la ejecución; no es utilizable con este proveedor |
| `answer_relevancy` | Juez propio (1 llamada, `n=1`) | ✅ 0,73 | Ragas no puede con Groq |

Las tres deterministas son, de hecho, **más fiables** que un juez para lo que miden: comparar
identificadores de artículo contra el ground truth no tiene margen de interpretación.

## 3. Los dos bugs que la evaluación destapó

Esta es la mejor justificación de por qué merece la pena medir. Ninguno de los dos se veía en
pruebas manuales con consultas sueltas; los dos aparecían en cuanto se midió en serio.

### 3.1 Bug de ingesta: el número de página leído como número de artículo

**Síntoma.** En los resultados del primer informe aparecían identificadores imposibles:
`B77`, `B84`, `B51`, `A21`, `A10`… y en casi todas las consultas.

**Diagnóstico.** Mirando la página de cada uno, el patrón era obvio:

```
A10  -> página 10      B30 -> página 30
A14  -> página 14      B51 -> página 51
A21  -> página 21      B77 -> página 77
```

Los PDFs de la FIA llevan en la cabecera corrida **la letra de la sección seguida del número de
página**: la página 10 de la Sección A lleva `A10`. El chunker buscaba los sub-artículos con

```python
r"^([A-F]\d+(?:\.\d+)*[a-z]?)$"   # el \.\d+ era OPCIONAL
```

y como `A10` aparece solo en su línea, lo tomaba por un sub-artículo. Se generaron **279 chunks
falsos de 1573 (18 % del corpus)**, y como son fragmentos grandes, entraban en el top de casi
cualquier consulta y **desplazaban a los artículos correctos**.

**Por qué no lo cazó el detector de cabeceras.** El filtro de boilerplate elimina líneas repetidas
en muchas páginas, y `A10` solo aparece en una: cada página tiene un valor distinto. Ese tipo de
cabecera hay que quitarla comparando con el número de página real, no por frecuencia.

**Arreglo, en dos capas:**

1. Un sub-artículo **siempre lleva punto** (`B1.6.3`), así que el `\.\d+` pasa a ser obligatorio.
2. Además se elimina explícitamente la línea de cabecera cuando coincide con
   `f"{seccion}{numero_de_pagina}"`.

Tras el arreglo: **0 sub-artículos inválidos** (antes 279), y los identificadores recuperados son
todos del estilo `B1.6.3`, `B8.2.2`. Hay dos tests de regresión fijando el comportamiento.

### 3.2 Bug de metodología: una referencia que el corpus no podía satisfacer

`context_recall` marcaba **0,024**. No era el sistema: era la referencia.

La primera versión construía la respuesta de referencia a partir de la decisión real, incluyendo la
sanción concreta (*"fined 100 EUR"*, *"No further action"*). Esos datos viven en el **documento de
la decisión**, no en el corpus de reglamentos. `context_recall` pregunta si el contexto recuperado
contiene lo necesario para la referencia: con datos que el corpus no tiene, la métrica era
**imposible de satisfacer por construcción**.

Arreglado: la referencia es ahora **el texto del propio artículo en el corpus**
(`reference_from_corpus`), que es lo que el sistema sí puede recuperar y citar. La decisión real
sigue siendo el ground truth para el **artículo**, que es lo que se mide de forma determinista.

Además se detectó que el juez se quedaba sin tokens (`LLMDidNotFinishException`, 6 de 15 casos):
`gpt-oss-20b` razona, y Ragas pide salidas estructuradas largas. Subido el presupuesto a 4.000
tokens y recortados los contextos, porque el plan gratuito de Groq limita **8.000 tokens por
minuto** y las peticiones de Ragas se acercaban al techo.

### 3.3 El límite diario de tokens, y un fallo de red que se llevó por delante los datos

El plan gratuito de Groq permite **200.000 tokens por día** y modelo. Una suite completa de Ragas
(15 muestras × 2 métricas, con descomposición en afirmaciones) se lo come entero. Al intentar
repetir la medición para obtener las notas por caso, la API respondió:

```
Rate limit reached for model `openai/gpt-oss-20b` ... on tokens per day (TPD):
Limit 200000, Used 199960, Requested 4049
```

Conclusión honesta: **`context_recall` no dio ni un valor limpio** y `faithfulness` se quedó en 11
de 15 casos. No es un problema del sistema evaluado: es el techo del proveedor. Las métricas
deterministas no tienen ese problema y por eso son la base de esta evaluación.

### 3.4 Ragas, veredicto final: funciona, pero hay que ganárselo

Tras cambiar de proveedor (OpenCode Go) aparecieron **dos problemas más**, y el último dio la clave:

| # | Problema | Mensaje real |
|---|---|---|
| 3 | Los modelos de la **API de Responses** no admiten `n` | `AsyncResponses.create() got an unexpected keyword argument 'n'` |
| 4 | Juez de razonamiento con presupuesto corto | `LLMDidNotFinishException` |
| 5 | Con `RAGAS_JUDGE_MAX_TOKENS=12000` y juez de `/chat/completions` | **`context_recall` = 0,75** ✅ |

Es decir: **Ragas sí funciona**, pero exige tres condiciones a la vez — modelo que acepte `n`
(no vale la API de Responses), presupuesto de tokens amplio y paciencia (~30 s por caso con
`RunConfig(max_workers=1)`, porque en paralelo el proveedor devuelve 429).

Conclusión para el roadmap: las métricas deterministas siguen siendo la base y Ragas es un
complemento caro. Las opciones son darle un subconjunto pequeño con presupuesto alto, o sustituirlo
por métricas propias (el juez de una llamada por caso ya está escrito y funciona).

**Y un error mío, que merece quedar escrito:** la primera versión de `--only-ragas` (reevaluar
reutilizando las respuestas ya guardadas) **sobrescribía el informe con valores vacíos** cuando el
rerun fallaba. Es decir, un fallo de red destruía datos ya medidos. Arreglado: ahora se conservan
los valores anteriores y solo se sustituyen si el rerun trae uno nuevo. Un fallo transitorio del
proveedor nunca debe ser una pérdida de datos.

## 4. Resultados

Ejecución del 30/09/2026, 15 casos, juez `gpt-oss-20b`, respuesta `gpt-oss-120b`.

| Métrica | Valor | n | Nota |
|---|---|---|---|
| `retrieval_hit_rate` | **0,60** | 15/15 | 9 de 15 casos traen el artículo correcto entre las fuentes |
| `citation_hit_rate` | **0,60** | 15/15 | Los mismos 9 casos: acierta la recuperación, acierta la cita |
| `citation_precision` | **0,77** | 11/15 | De las citas emitidas, el 77 % existen en las fuentes |
| `answer_relevancy` | **0,73** | 15/15 | 11 respuestas sustantivas (1,0) + 4 negativas explícitas (0,0) |
| `faithfulness` (Ragas) | 0,34 | **11 de 15** | 4 `nan` por límite de tokens; **no concluyente** |
| `context_recall` (Ragas) | — | **0 de 15** | Todo `nan`: no utilizable con este proveedor |

**Cómo se lee esto.** El sistema acierta **cuando el artículo está entre las fuentes** y, cuando no
lo está, **se niega a responder en vez de inventar**: los 4 casos de relevancia 0.0 son literalmente
*"No encuentro base normativa para responder a eso en los documentos recuperados"*. Para un
asistente de comisarios eso es el comportamiento correcto — el margen de mejora está en la
**recuperación**, no en la generación.

**Qué falla y por qué (los 6 casos sin acierto):**

| Artículo esperado | Casos fallados | Incidente |
|---|---|---|
| `B4.1.1` | 2 de 2 | Impedir a otro piloto ("unnecessarily impeded") |
| `B1.8.6` | 1 de 4 | Salirse de la pista y ganar ventaja |
| `B1.6.2` | 1 de 1 | — |
| `B8.2.2` | 1 de 1 | Elementos de unidad de potencia |
| `B1.6.3` | 1 de 7 | Exceso de velocidad en el pit lane |

El patrón es claro y tiene una explicación concreta: **el vocabulario de las decisiones no coincide
con el del reglamento**. Las decisiones dicen *"unnecessarily impeded"* o *"unsafe release"*, y el
reglamento formula esas conductas de otra manera. En el caso de pit lane speeding la coincidencia
literal (*"Pit lane speeding – 85.9 km/h"*) hace que acierte 6 de 7. Es un problema de
**desalineación léxica**, y su solución pasa por sinónimos/expansión de consulta, no por cambiar el
LLM.

### 4.1 La expansión de consulta (Mejora nº 1): 0,60 → 0,73–0,80 (media 0,76)

Esa desalineación léxica se atacó con una capa nueva de **expansión de consulta**
(`src/project1_virtual_steward/query_expansion.py`): antes de recuperar, el modelo barato
(rol `translation`, `gpt-6-luna`) genera variantes sinonimas del incidente (p.ej.
*"unnecessarily impeded"* → *"unnecessarily impedes another driver"*), y la parte densa + BM25 +
el cross-encoder buscan con todas. Medido sobre los **mismos 15 casos**
(`scripts/benchmark_query_expansion.py`, solo recuperación, sin LLM de respuesta, con
`--no-cache` para que cada pasada genere variantes nuevas):

| Modo | Aciertos | Tasa |
|---|---|---|
| Sin expansión (línea de base) | 9/15 | **0,60** — idéntico en las 3 pasadas (es determinista) |
| Con expansión — pasada 1 | 12/15 | 0,80 |
| Con expansión — pasada 2 | 11/15 | 0,73 |
| Con expansión — pasada 3 | 11/15 | 0,73 |
| **Con expansión — media (N=3)** | **34/45** | **0,76** |

> **Por qué tres pasadas y no una.** La expansión la genera un LLM: cada pasada produce variantes
> distintas, así que el número **ya no es determinista**. Una sola pasada da 0,80 o 0,73 según el día,
> y el titular de un post no puede depender de eso. Media y rango, con su N, o no es una medición.
> (La primera medición de esta mejora se registró como 0,80 con N=1: no reproducía, y por eso está
> medida así.)

**Gana siempre 3 casos** que fallaban por desalineación léxica pura (los 3, en las 3 pasadas):

| Artículo | Incidente | Antes recuperaba | Ahora |
|---|---|---|---|
| `B1.6.2` | *Unsafe release from a pit stop* (GP belga) | B3.4.3, B1.8.7… | **B1.6.2** |
| `B1.8.6` | *Left the track … gained advantage* (GP británico) | B3, B3.4.2… | **B1.8.6** |
| `B1.6.3` | Pit lane speeding (GP español, coche 22) | B5.2.2, B5… | **B1.6.3** |

**Y en 2 de las 3 pasadas pierde 1** que la línea de base sí acertaba, y nunca el mismo:

| Pasada | Caso que se pierde | Artículo |
|---|---|---|
| 2 | Pit lane speeding (GP español, coche 1) | `B1.6.3` |
| 3 | *Left the track … gained advantage* (GP canadiense) | `B1.8.6` |

Es el hallazgo incómodo, y es el que hay que contar: **la expansión no es monótona**. Cuando añade la
variante que rescata al caso A, en esa misma pasada puede desplazar del top-4 a un caso B que el texto
original ya clavaba. El neto sigue siendo positivo (+3 fijos, −1 intermitente ⇒ **+2 de media**), pero
*"0,60 → 0,80"* era una pasada con suerte, no el comportamiento esperado.

**Los que siguen fallando** (3 en la pasada buena, 4 en las otras dos) tienen explicación propia y
diferente: los 2× `B4.1.1` (*impeding*) y el `B8.2.2` (unidad de potencia) no los resuelve la
sinonimia porque la brecha no es de vocabulario sino de **nivel de abstracción**: la decisión describe
un incidente concreto (*"4th Control Electronics Unit"*) y el artículo habla de la regla general
(*"no more than 3 engines/turbochargers/exhaust sets"*). Ahí la palanca no es lexicalizar más, sino un
paso de recuperación que traduzca el incidente a la regla general (p.ej. una variante que diga *"power
unit element limit exceeded"*), o simplemente aceptar que parte de esos casos dependen de más documento.

**Lo que esta medición NO cubre** (y hay que decirlo): mide solo recuperación. La expansión añade
**una llamada LLM por consulta** antes de recuperar —y `retrieve(expand=True)` está habilitado por
defecto—, así que ese coste y esa latencia por consulta siguen sin medir. La varianza entre pasadas se
acotaría congelando las variantes en vez de generarlas de nuevo en cada consulta.

**Coste de medir**: recuperación pura → las únicas llamadas LLM son las de generación de variantes
(~15 consultas × 3 variantes ≈ 0,01 € por pasada con `gpt-6-luna`); las métricas son deterministas.
Sus tests (`tests/test_query_expansion.py`) cubren el contrato (conserva artículos/números, falla al
original si el modelo devuelve vacío, caché).

Una nota sobre el `drs_open_pct`, que confundió al agente en una prueba: la vuelta rápida se hace
normalmente **en aire limpio**, y el DRS solo se activa con un coche a menos de 1 s. Un 0 % de DRS
en una vuelta rápida es correcto, no un error de dato. Se documentó en la propia herramienta para
que el modelo no lo interprete mal.

## 5. Limitaciones, dichas claramente

1. **El conjunto es pequeño y está sesgado.** 15 casos, y 11 de ellos sobre solo dos artículos
   (pit lane y límites de pista). Es lo que contienen las decisiones reales descargadas: el proyecto
   tiene 45 de los cientos que publica la FIA al año. Para conclusiones fuertes habría que ampliar
   el corpus de decisiones (ver `docs/hallazgos_corpus.md` §11: el portal de la FIA no es paginable).
2. **Solo cubre 2026.** El corpus de reglamentos es la temporada vigente; las decisiones de 2025
   citan el esquema de numeración antiguo, que no está entre los documentos descargados.
3. **`context_precision` no se mide con Ragas.** `retrieval_hit` cubre parte de esa pregunta (¿estaba
   el artículo correcto?) pero no mide el orden ni el ruido entre los fragmentos.
4. **La comparativa LangChain vs LlamaIndex queda pendiente.** El roadmap la pedía; el port a
   LlamaIndex se aparcó por decisión de la auditoría (§8: construir primero una vez con LangChain).
