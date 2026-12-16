# Hallazgos del corpus FIA (verificados sobre los datos descargados)

> Fecha de verificación: 30/09/2026. Todo lo de aquí está medido sobre los PDFs reales en
> `data/`, no inferido. Reproducible con `uv run python -m src.project1_virtual_steward.ingest`.

## 1. La numeración de los reglamentos cambió en 2026 ⚠️

**El supuesto central del roadmap está desactualizado.** El roadmap usa como ejemplos
`Art 33.3` y `Art 55.8`; ese esquema ya no existe en la normativa vigente.

| | Esquema clásico (≤2025) | Esquema nuevo (2026+) |
|---|---|---|
| Encabezado | `33) TRACK LIMITS` | `ARTICLE B1: ORGANISATION OF A COMPETITION` |
| Artículo | `33.3` | `B1.8.6` |
| Apartado | `33.3 (a)` | `B1.6.3a` |
| Cómo lo cita una decisión | *"Breach of Article 33.3 of the FIA Formula One Sporting Regulations"* | *"Breach of Article B1.6.3a of the FIA F1 Regulations"* |

Los reglamentos 2026 dividen el texto en secciones A–F con artículos prefijados por letra:

| Sección | Contenido | Artículos | Páginas |
|---|---|---|---|
| A | General Provisions | 18 (`A1`–`A18`) | 84 |
| B | Sporting | 30 (`B1`–`B30`) | 98 |
| C | Technical | 36 (`C1`–`C36`) | 254 |
| F | Operational | 12 (`F1`–`F12`) | 32 |

**El corpus contiene los dos esquemas a la vez.** Conteo de citas en las 45 decisiones
descargadas: **85 citas del esquema clásico** (decisiones de 2025) y **16 del esquema nuevo**
(decisiones de 2026). Cualquier RAG que ignore esto responderá con el artículo equivocado la
mitad de las veces.

Consecuencias de diseño ya aplicadas:

1. El chunker preserva el ID completo con prefijo de sección (`B1.6.3`, no `6.3`).
2. Cada chunk lleva `year` + `section`, así que la política "responde con la normativa vigente
   y cita el año" es implementable.
3. **Pendiente (Hito 1.1):** tabla de mapeo clásico ↔ nuevo para poder resolver una decisión de
   2025 contra el reglamento de 2026.

## 2. Los PDFs traen cabeceras y pies repetidos

Cada página repite `SECTION B: SPORTING REGULATIONS`, el número de página, el copyright y
`Issue 08`. Detectados por frecuencia (líneas presentes en ≥40 % de las páginas) y eliminados.
Sin esto, ~98 copias de "Issue 08" entran en el índice BM25 y ensucian el ranking.

## 3. Las páginas de índice generan chunks basura

El índice lista encabezados `ARTICLE A1: ...` con el número de página en la línea siguiente y
**sin cuerpo**. Un detector por "líneas que acaban en número" no lo pilla (el número está en
otra línea). El discriminante que funciona: si el cuerpo medio por artículo de la página es
< 40 caracteres, es índice. Con esto se eliminaron 488 chunks de contenido ínfimo
(2061 → 1573 chunks).

## 4. Las Stewards' Decisions son ground truth automático

Cada decisión trae campos estructurados y —clave— el campo `Infringement` **cita el artículo
infringido**. Parseando ese campo se obtiene un dataset de evaluación con ground truth sin
etiquetar a mano: **44 de 45 decisiones** tienen artículo citado.

Ejemplo (decisión real, GP de Italia 2026):

```json
{
  "doc_number": "27",
  "session": "Free Practice 2",
  "car": "12",
  "driver": "Kimi Antonelli",
  "fact": "Pit lane speeding – 80.1 km/h",
  "infringement": "Breach of Article B1.6.3a of the FIA F1 Regulations.",
  "decision": "The competitor (Mercedes-AMG PETRONAS F1 Team) is fined €100.",
  "articles_cited": ["B1.6.3a"]
}
```

Esto alimenta directamente el Hito 1.5 (Ragas) y es más fiable que preguntarle a un LLM juez.

## 5. Trampa de parseo: la etiqueta y el valor comparten línea

En el PDF, `Fact` y `Session` llevan el valor en la línea siguiente, pero `Infringement` lo
lleva **en la misma línea** (`Infringement Breach of Article B1.6.3a...`). Un parser que exija
salto de línea tras la etiqueta devuelve `None` justo en el campo más valioso. Con el patrón
corregido, las decisiones con artículo citado pasaron de 5/45 a 44/45.

## 6. Viabilidad de FastF1: medida, no supuesta

Spike real (`scripts/spike_0_1_fastf1.py`, GP de Italia 2024, carrera completa):

| Métrica | Valor |
|---|---|
| Carga en frío (descarga + parseo) | **10,4 s** (9,6–10,4 s entre ejecuciones) |
| Carga en caliente (caché en disco) | **1,8 s** |
| Aceleración por caché | **5,8×** (5,8–6,2× entre ejecuciones) |
| Tamaño de caché por sesión de carrera | ~85 MB |
| Muestras de telemetría por vuelta | ~620–630 |

Conclusión: **FastF1 es más rápido de lo que temía la auditoría** (~10 s en frío, no minutos),
pero la caché sigue siendo obligatoria porque ~6× es la diferencia entre un agente usable y
uno que hace esperar al usuario en cada pregunta. La variación entre ejecuciones (9,6–10,4 s)
es de red, no del código.

Ojo al leer los informes: `spike_0_1_report.json` es el run en frío (el que da la cifra buena);
un run con caché ya caliente escribe `spike_0_1_report_warm.json`, porque si no la medición
interesante se pierde.

Reducción de telemetría verificada: una vuelta cruda (632 muestras × 8 canales) se resume en
13 números listos para el prompt. Ejemplo real:

```
VER (vuelta 43, MEDIUM, 81.745 s): max 333.0 km/h, media 253.6, acelerador medio 79.2 %,
   72.8 % a fondo, 7 frenadas, 13.3 % del tiempo frenando, 0 % DRS, 8 marchas
NOR (vuelta 53, HARD,   81.432 s): max 339.0 km/h, media 253.3, acelerador medio 76.7 %,
   69.2 % a fondo, 7 frenadas, 12.0 % del tiempo frenando, 0 % DRS, 8 marchas
```

Nota: `drs_open_pct = 0 %` en las vueltas rápidas es plausible (suelen marcarse en aire limpio
sin DRS), pero conviene validarlo con una vuelta en tráfico antes de mostrarlo en la demo.

## 8. Búsqueda híbrida: tres fallos reales y su arreglo (Hito 1.2)

Verificado sobre el índice real (1.573 chunks, Qdrant local + BM25 + FlashRank).

**a) El filtro por sección mentía.** Con `--section B` devolvía chunks de las secciones C y F.
Causa: solo se filtraba el lado denso (Qdrant acepta filtros); **BM25 no soporta filtros**, así
que la fusión RRF reinyectaba justo lo que el filtro había excluido. Arreglo: el filtro se aplica
también al corpus de BM25 y al resultado fusionado.

**b) Buscar un artículo citado explícitamente no lo devolvía.** Preguntar *"what does Article
B1.6.3a say"* no traía `B1.6.3` ni entre los 20 candidatos: la consulta es rara para un
cross-encoder entrenado en MS MARCO, y un identificador así no tiene señal semántica. Arreglo:
si la consulta cita un artículo, se busca de forma **determinista** en los metadatos y se coloca
delante. Los embeddings no son la herramienta para resolver identificadores.

**c) Comparar identificadores como texto rompe en las dos direcciones.**
- `"b1.6.3a".startswith("b1")` es `True` → todos los artículos `B1.*` entran como coincidencia
  exacta y la recuperación se llena de ruido.
- Al revés, `"b1.6.3".startswith("b1.6.3a")` es `False` → la cita más específica (la decisión
  cita `B1.6.3a`, con la letra del apartado) no encontraba su propio chunk.
La solución es comparar **componentes jerárquicos** (`("b1","6","3")` vs `("b1","1","2")`), no
prefijos de string, tratando la letra final del apartado como un refinamiento del último nivel.

**d) Un número no es un artículo.** El patrón `\d+\.\d+` casa igual con `33.3` (artículo) que con
`80.1` (km/h). Los identificadores del esquema nuevo (`B1.6.3a`) son inequívocos porque llevan
prefijo de sección; los del esquema clásico solo se aceptan si van precedidos de una palabra de
citación (*"Article 33.3"*). Sin esto, *"speeding at 80.1 km/h"* producía una búsqueda exacta del
artículo inexistente `80.1`.

**e) Qdrant local no admite dos clientes en el mismo proceso.** Toma un lock exclusivo sobre la
carpeta; crear un `HybridRetriever` por consulta reventaba con *"Storage folder is already
accessed by another instance"*. Arreglo: cache de vector stores a nivel de proceso.

**f) Un filtro sin resultados reventaba.** `BM25Retriever.from_documents([])` lanza
`ValueError: not enough values to unpack`. Un filtro que no deja pasar nada debe devolver vacío.

### Rendimiento medido

| Operación | Tiempo |
|---|---|
| Construcción del índice (1.573 chunks, descarga del modelo incluida) | 109 s |
| Consulta con reranking | 1,1–1,8 s |
| Consulta sin reranking | ~1,1 s |

### Nota de versiones

`EnsembleRetriever` **ya no vive en `langchain.retrievers`** (LangChain 1.x): está en
`langchain_classic.retrievers`. `BM25Retriever` sí sigue en `langchain_community.retrievers`, que
es además el import recomendado. `langchain-community` está anunciado como *sunset*: al ejecutar
salen avisos de deprecación, y `FastEmbedEmbeddings` (embeddings densos locales) todavía no tiene
reemplazo fuera de ese paquete. Alternativa nativa a vigilar: `langchain_qdrant.FastEmbedSparse`,
que movería el índice disperso dentro de Qdrant y eliminaría el `BM25Retriever` en memoria.

## 10. Recuperación multilingüe: el corpus está en inglés y las preguntas en español (Hito 1.3)

**Síntoma.** *"Que sancion se aplica si un piloto sale de la pista y gana ventaja?"* devolvía
`B11.8.2`, `A2.4.2`, `B11.7.1` y el agente respondía honestamente *"no encuentro base normativa"*.
La respuesta correcta está en `B1.8.6`, que el mismo motor encuentra sin problema cuando se
pregunta en inglés.

**Primer intento, y por qué no bastó.** Cambiar los embeddings a un modelo multilingüe
(`paraphrase-multilingual-mpnet-base-v2`, 768 dims) parecía la solución obvia. **No lo es**: con
el reranker desactivado la consulta en español seguía devolviendo `B1.9.6`, `A82`, `B1.9.4` en
lugar de `B1.8.6`. El motivo es que en la tubería hay dos componentes monolingües que los
embeddings no tocan:

1. **BM25** compara tokens literales. Una consulta en español no comparte prácticamente ningún
   token con documentos en inglés, así que su mitad de la fusión solo aporta ruido.
2. **El reranker** (`ms-marco-MiniLM-L-12-v2`) es un cross-encoder entrenado en MS MARCO, que es
   inglés. Ante una consulta en español produce puntuaciones sin sentido y **desordena** los
   resultados que la parte densa había traído bien. De hecho empeora el resultado: sin reranker
   la lista era `['B1.9.6','A82','B1.9.4']`, con reranker `['B11.8.2','A2.4.2','B11.7.1']`.

**Solución: normalizar la consulta, no el índice.** Antes de recuperar, si la pregunta parece
español se traduce al inglés con un modelo barato; se responde en el idioma original porque al
LLM se le pasa la pregunta tal cual. Así los tres componentes trabajan en su idioma fuerte.
Verificado: la misma pregunta ahora devuelve `B1.8.6` como primera fuente y cita verificada.

**Trampa que costó un ciclo de depuración.** El traductor "fallaba" en silencio: devolvía
`traduccion vacia` y seguía con el texto en español. Causa: `gpt-oss-20b` es un **modelo de
razonamiento** y, con `max_tokens=200`, se gastaba el presupuesto pensando y devolvía contenido
**vacío con la llamada en HTTP 200**. Es el mismo fallo que ya había aparecido en
`scripts/check_keys.py` con `max_tokens=5`: hay que dejar margen (≥ 1000 tokens) o el resultado
parece roto sin serlo.

**Coste:** una llamada extra por consulta en español, cacheada en memoria por pregunta. Las
consultas en inglés no pagan nada (la heurística de idioma las descarta).

## 12. El `chunk_id` no era único: 390 de 1581 chunks compartían id (BUG-039)

**Cómo se encontró.** No fue una revisión de higiene de datos. Fue intentar explicar por qué una
prueba de recuperación de planos daba **1 de 3**: el mismo `chunk_id` (`reg_2026_C_20:C18:root:1`)
aparecía en dos consultas distintas, **una vez con un plano adjunto y otra sin él**. Un identificador
que devuelve dos contenidos distintos no puede ser un identificador.

**Lo que había.**

| | |
|---|---|
| chunks | 1581 |
| ids únicos | **1252** |
| ids repetidos | **61** |
| chunks afectados | **390 (25%)** |
| peor caso | `C18:root:1` → **63 chunks distintos** |

**Causa.** El id era `{doc}:{article}:{sub or 'root'}:{part_idx}`, y **el troceado es por página**: una
página que no repite la cabecera del artículo se atribuye al último artículo visto. Así, un artículo
largo produce **un bloque por página**, todos con `part_idx = 1` y la misma etiqueta. El glosario del
C18 ocupa 63 páginas → 63 bloques → un id. Los sub-artículos cuyo texto continúa en varias páginas
colisionaban igual (`B2.5.2` aparecía 3 veces).

**Por qué importa — y no es cosmético.** La búsqueda deduplica por id:

```python
if chunk_id in seen:
    continue          # hybrid_retriever.py
```

**Los chunks que comparten id se descartan en silencio.** Gana el primero y el resto —que pueden ser
los relevantes— no llegan ni al reranker. Además, la búsqueda exacta por artículo calculaba
`exact_ids = {doc.metadata["chunk_id"] ...}` y marcaba como `exact_match` **todos** los chunks que
compartían id: citar `C18` marcaba los 63.

**Arreglo.** El id lleva la página y una secuencia por documento:
`{doc}:{article}:{sub or 'root'}:p{página}:{parte}:{seq}`.

**Medido después:** 1581 chunks, **1581 ids únicos, 0 duplicados**.
Test de regresión: `tests/test_ingest.py::test_los_chunk_id_son_unicos` (sobre el corpus real — un id
duplicado solo aparece cuando el troceado se ejecuta de verdad sobre los PDFs).

> **Lo útil fue el número raro.** El "1 de 3" no era un problema de recuperación: era el síntoma de un
> corpus mal identificado. Merece la pena perseguir un resultado que no cuadra hasta entenderlo, en
> vez de ajustar el umbral hasta que pase.

---

## 13. El glosario troceado por página hacía irrecuperables sus definiciones (BUG-040)

**Cómo se encontró.** Con el mapa de planos ya verificado y adjuntado a los chunks, la prueba de
recuperación dio **1 de 3**. El detalle decía por qué: para `"journal bearing diameter"` llegaba un
plano, pero **no el suyo** — venía de un artículo de ruedas que había quedado en el puesto 2.

**Lo que se midió.**

| Consulta | Chunk que define el término | Dónde aparecía |
|---|---|---|
| `journal bearing diameter` | `C18:root:p199` (3131 chars) | puesto **4** de 40 |
| `deck height` | `C18:root:p196` (2664 chars) | **fuera del top 40** |

**Causa.** El C18 es un **diccionario**: define 138 términos. Troceado por longitud (2400–3100 chars),
cada chunk lleva **~2,9 definiciones** — y el chunk del "Deck Height" hablaba además de otras **11**
cosas. La definición está ahí, pero es 1 de 12 temas en un texto de 2664 chars: se diluye y no
rankea.

> **Esto corrige algo que se dio por bueno antes.** Se había concluido que *"indexar el mapa de planos
> no aporta recuperación, porque las definiciones ya están en el corpus"*. La primera parte es cierta
> —el texto estaba— pero la conclusión no: **estar en el corpus no es ser recuperable.** Lo que se
> mide no es la presencia, es el **puesto**. La medición lo corrigió.

**Arreglo.** Un glosario se trocea **por definición**, no por longitud
(`ingest.split_definitions`). El corte es determinista: cada definición empieza por `“Término”:`, y se
exige que las definiciones cubran ≥75% del texto — en prosa normal puede aparecer una cita entre
comillas, pero un glosario es **casi todo** definiciones. Si no se cumple, se trocea como siempre.

**Medido después:**

| | |
|---|---|
| chunks | 1581 → **1712** |
| ids duplicados | 0 → **0** |
| definiciones sueltas del C18 | **200** |
| chunk de "Deck Height" | 2664 chars (12 definiciones) → **107 chars, con su Drawing 6** |

**Por qué importa más allá de los planos.** No es una mejora para los dibujos: es que **cualquier
término del glosario** —que es donde el reglamento define su vocabulario— pase a ser recuperable.

---

## 14. El apéndice del C18 es una tabla, y su columna de artículos se leía como cabeceras (BUG-041)

**Cómo se encontró.** Auditando los ids del corpus tras el arreglo del `chunk_id` (BUG-039): aparecieron
chunks con `article=C18` y `sub_article=C12.2.7`. Un sub-artículo del C18 no puede ser del C12.

**Lo que había: 40 chunks del glosario con un sub-artículo falso** — `C12.2.7`, `C13.7.1`, `C10.4`,
`C9.5`, `C10.5.3`… todos de otros artículos.

**Causa.** El apéndice del C18 es una **tabla**: cada fila lleva, en una columna, el número del artículo
que define ese componente, y ese número queda **solo en su línea**. La regex de sub-artículo
(`^([A-F]\d+(?:\.\d+)+[a-z]?)\s*$`, multilínea) lo lee como una cabecera. Y el chunk resultante
**no contiene ese número en su texto** — la marca se consume al trocear, así que nada en el contenido
delata el error.

**Por qué importa: un identificador falso es peor que uno ausente.** Es recuperable, así que rankea y
desplaza a los chunks correctos, y nada en la salida parece roto. Medido:

| Consulta | Lo que respondía |
|---|---|
| `"Front floor assembly mounting brackets Survival Cell"` | `Art. C12.2.7 \| p. 244` — **el texto es la tabla del apéndice C18** |

Y las dos primeras respuestas eran tablas del apéndice con el nombre de otro artículo. Quien compruebe
"Art. C12.2.7" contra el reglamento encuentra otro texto; la página es lo único incoherente, y solo
porque la cita la incluye.

**Arreglo.** Un número solo cuenta como sub-artículo **si pertenece al artículo que se está troceando**
(`m.group(1).startswith(f"{article}.")`). Es determinista y no depende de adivinar la forma del texto:
si el número no es del artículo, no es su sub-artículo.

**Medido después:** **0 sub-artículos falsos** (eran 40), 1712 → 1672 chunks (esas 40 marcas además
forzaban troceados de más), 0 ids duplicados.
Test: `tests/test_ingest.py::test_ningun_chunk_tiene_un_sub_articulo_que_no_sea_suyo`.

> **Los tres defectos de esta tanda salieron de mirar el corpus, no la salida.** Ninguno daba un error:
> un id repetido descarta chunks en silencio, un término diluido simplemente no se recupera, y un
> sub-artículo falso produce una cita que **parece** una cita. Los tres se ven mirando los datos —
> ids, rangos, etiquetas—, no el resultado.

---

## 11. Lo que no se pudo automatizar

El portal de la FIA (`fia.com`) sirve el listado de documentos vía JavaScript: `/events/.../<gp>`
y `.../eventtiming-information` devuelven HTML sin enlaces a los PDFs (verificado con peticiones
HTTP y con navegador real). Los PDFs sí son públicos y están indexados en buscadores, así que el
corpus inicial se sembró descubriendo URLs indexadas
(`scripts/download_stewards_decisions.py` + `data/stewards_decisions/_discovered_urls.json`).

Consecuencia: **ampliar el corpus requiere añadir entradas a ese JSON**, no hay endpoint estable
para paginar el archivo histórico.
