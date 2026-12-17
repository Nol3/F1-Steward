# F1-Steward — Explainable F1 Race Steward

[![CI](https://github.com/Nol3/F1-Steward/actions/workflows/ci.yml/badge.svg)](https://github.com/Nol3/F1-Steward/actions)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![React 19](https://img.shields.io/badge/frontend-React%2019-61dafb.svg)](frontend/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](src/api_gateway/)
[![Tests: 545](https://img.shields.io/badge/tests-545%20en%20verde-brightgreen.svg)](docs/qa/coverage_report.md)

**F1-Steward** (también escrito **F1 Steward**) es un **steward de Fórmula 1 explicable y open source**
(*explainable F1 race steward*): responde consultas sobre reglamentos FIA con **citas verificadas**,
analiza **telemetría FastF1** con un agente **LangGraph + human-in-the-loop**, revisa **vídeo forense**
hasta un **expediente PDF firmado** y hace **triaje determinista de incidentes** con cinemática,
reglas simbólicas, panel de tres comisarios y **FTS5/BM25**. Demo pública sin claves:
**https://nol3.vercel.app/demos/f1-steward/** · Repo: **https://github.com/Nol3/F1-Steward**

> **No es un oráculo ni una sanción oficial.** Es una herramienta de apoyo al comisario: cada número
> lleva su `n`, cada cita se contrasta contra la fuente y la decisión final la firma una persona.
> Proyecto no afiliado a la FIA ni a la Fórmula 1. Licencia MIT.

Proyecto formativo de ingeniería de aplicaciones LLM sobre datos reales de F1 (roadmap histórico en
[`docs/roadmap.md`](docs/roadmap.md); plan de portfolio activo en
[`docs/roadmap_portfolio.md`](docs/roadmap_portfolio.md)):

- **Proyecto 1 — FIA Virtual Steward:** RAG híbrido (Qdrant + BM25 + reranking) sobre reglamentos y
  decisiones de la FIA, con citas verificables, observabilidad dual y evaluación con ground truth
  real; además índice **FTS5/BM25** sin embeddings para citas exactas y clon limpio.
- **Proyecto 2 — F1 Race Engineer:** agente de telemetría y estrategia con FastF1 + LangGraph,
  memoria persistente, aprobación humana (HITL) y API FastAPI; presupuesto de coste y timeout por
  petición.
- **Proyecto 3 — Steward forense:** clip de vídeo → observación de visión por afirmación → taxonomía
  de decisiones → expediente MD/JSON/PDF con tira de fotogramas → firma humana (HITL) → PDF firmado.
- **Triaje determinista (nuevo):** pack de telemetría → cinemática en el contacto → predicados con
  procedencia → reglas simbólicas Apéndice L / Reglamento Deportivo → **panel de 3 comisarios**
  (Strict / LetThemRace / Data) con consenso 2/3 → citas FTS5 y vecinos por cinemática. Sin LLM,
  sin claves, mismo resultado siempre. El título de la decisión **no** se usa como pista (se puede
  activar como ablación para demostrar la fuga de etiqueta).

**Qué lo hace distinto frente a un demo típico de steward con LLM** (sin nombrar proyectos de
terceros; compara capacidades, no marketing):

| Capacidad | Demo típico de steward con LLM | F1-Steward |
|---|---|---|
| Evidencia de reglamento | Respuesta del LLM con citas | **Citas verificadas** contra fuente; artículo inexistente → `invalid`; sin segunda llamada que reescriba el texto verificado |
| Vídeo / forense | No suele haber vídeo | Vídeo → expediente PDF, tira de fotogramas, **firma humana** y caso sintético reproducible |
| Triaje de telemetría | Un LLM (o panel de personas LLM) decide | **Determinista y auditables**: reglas simbólicas + panel 2/3 + ablación de título + FTS5; el LLM es opcional |
| Human-in-the-loop | A menudo solo UI | `interrupt()`/`Command(resume)`, checkpointer SQLite, `thread_id`, API y PDF firmado |
| Coste y límites | Puede no estar acotado | Presupuesto por petición (`$0.05` → HTTP 402), rate limit, timeout, errores sin filtrar excepciones |
| Evaluación | Una métrica suelta | Evals reproducibles con `n`, benchmark de regresión (n=8) y evaluación P3 (n=9); ver [`docs/evals_p2_p3.md`](docs/evals_p2_p3.md) y [`docs/triage_eval.md`](docs/triage_eval.md) |
| Demo y licencia | Local sin deploy o sin licencia | Demo pública estática **https://nol3.vercel.app/demos/f1-steward/** · **MIT** · CI en Actions |

**El plan del proyecto vive versionado aquí dentro**: [`docs/roadmap_portfolio.md`](docs/roadmap_portfolio.md)
es la fuente de verdad del portfolio; [`docs/roadmap.md`](docs/roadmap.md) conserva el histórico.

---

## Cómo se usa

```bash
uv sync --group rag --group agent --group dev

# Proyecto 1: preguntar al reglamento
uv run python -m src.project1_virtual_steward.rag_chain --ask "Que sancion se aplica por exceso de velocidad en el pit lane?" --k 4

# Proyecto 2: agente de telemetría
uv run python -m uvicorn src.project2_race_engineer.api:app --port 8077
curl -X POST http://127.0.0.1:8077/chat -H "Content-Type: application/json" \
  -d '{"message":"Compara la vuelta rápida de Verstappen y Norris en Monza 2024","thread_id":"demo"}'
```

Las claves van en `.env` (copiar de `.env.example`). **Nunca** en `pyproject.toml`.

### Workbench web (P0.2)

Demo pública estática (fixtures precargados, sin claves ni backend expuesto):
**https://nol3.vercel.app/demos/f1-steward/**

```bash
uv run python -m uvicorn src.project2_race_engineer.api:app --port 8077   # API + gateway
cd frontend && npm install && npm run dev                                 # SPA en :5173
```

Cuatro pestañas (`Reglamento`, `Race Engineer`, `Steward forense`, `Triage`) contra el gateway. El
pipeline forense P3 también se puede recorrer entero con un `thread_id`: `POST /incidents/pipeline/run`
→ `GET /incidents/pipeline/{thread_id}` → `POST /incidents/pipeline/{thread_id}/sign`. El **triaje
determinista** está en `POST /incidents/triage` (sin LLM; acepta `pack` con `telemetry` o `rows`) y
la búsqueda lexical en `GET /regulations/search` (FTS5/BM25, filtros `year`, `section`, `doc_type`).
Variables del gateway (`F1_API_KEY`, `F1_CORS_ORIGINS`, `F1_RATE_LIMIT_PER_MINUTE`, `F1_RAG_WARMUP`,
`F1_REQUEST_BUDGET_USD`, `F1_REQUEST_TIMEOUT_S`) en `.env.example`; detalle en
[`frontend/README.md`](frontend/README.md).

### Triaje determinista y FTS5 (sin claves ni coste)

```bash
uv run python scripts/generar_packs_triage.py          # 8 packs sinteticos en docs/demo/triage_packs/
uv run python -m src.project1_virtual_steward.fts_store build   # data/processed/regulations_fts.db
uv run python -m src.project1_virtual_steward.fts_store query "pit lane speed limit" -k 3
# POST /incidents/triage espera {"pack": <pack>}; ejemplo reproducible en Python:
uv run python - <<'PY'
import json, urllib.request
pack = json.load(open("docs/demo/triage_packs/syn-001-tight-contact.json"))
req = urllib.request.Request(
    "http://127.0.0.1:8077/incidents/triage",
    data=json.dumps({"pack": pack}).encode(),
    headers={"Content-Type": "application/json"},
)
print(urllib.request.urlopen(req).read().decode())
PY
uv run python scripts/qa/evaluar_triage.py             # benchmark sintético n=8 + ablaciones
uv run python scripts/generar_packs_reales_triaje.py   # 4 packs reales FastF1 + etiquetas FIA
uv run python scripts/qa/evaluar_triage.py --packs docs/demo/triage_packs_reales \
    --out docs/qa/triage_benchmark_reales.json         # set real n=5: 2/5 honesto
uv run python scripts/extraer_pack_fastf1.py --year 2024 --gp Monza --session R \
    --drivers VER NOR --lap 1 --out pack.json          # adaptador FastF1 -> pack (decimetros -> metros)
```

- **Reglas simbólicas** con `rule_id`, severidad, razón y referencias (Apéndice L, DSG, Art. 33.3/34).
- **Panel determinista**: Strict, LetThemRace y Data; consenso 2/3; 1-1-1 o fallo del votante LLM
  opcional → `REVIEW`; `requires_human_review` y `human_signoff_required` siempre visibles.
- **Ablación de título**: `use_title_prior=false` por defecto; activarlo demuestra el sesgo de
  etiqueta en el set sintético (`docs/triage_eval.md`), no se usa en la demo.
- **FTS5/BM25**: SQLite stdlib, filtros por año/sección, cobertura mínima de tokens para no citar
  artículos que solo comparten una palabra; si el corpus local no tiene el Apéndice L, no se inventa
  la cita (se dice).
- **Vecinos** por coseno sobre 8 rasgos cinemáticos (sin embeddings), con `incident_id`, verdad y
  métricas; nunca incluye el propio incidente.

### Landing SEO y demo

- Landing estática indexable: [`docs/seo_landing.md`](docs/seo_landing.md) explica la página
  `https://nol3.vercel.app/f1-steward/` y el JSON-LD de la demo.
- `og-image.png` 1200×630 generada por `scripts/qa/generar_og_image.py` para GitHub/Vercel/OG.
- [Cómo funciona el triaje y sus unidades](docs/api_triage.md) · [cómo se mide](docs/triage_eval.md) · [roadmap y pendientes de F1-Steward](docs/roadmap_f1_steward.md).
- Artefactos de la auditoría competitiva y del benchmark: `docs/triage_eval.md`,
  `docs/qa/triage_benchmark.json` y la sección §5.bis de `docs/roadmap_portfolio.md`.
- El `README` y la demo usan el nombre canónico **F1-Steward** en `<title>`, `h1`, descripción,
  Open Graph y `SoftwareApplication`/`FAQPage`; los badges enlazan CI y licencia.
- Si buscas «F1-Steward» o «F1 Steward» en Google, la posición depende de la indexación y de la
  autoridad del dominio; el proyecto publica sitemap, enlaces cruzados desde el portfolio y
  contenido estructurado, pero **ninguna página puede garantizar el puesto #1**. Ver
  [`docs/seo_landing.md`](docs/seo_landing.md).

---

## Modelos: proveedor y modelo por rol

El proyecto **no está atado a un proveedor**. Todos los soportados exponen la API de OpenAI, así que
cambiar de uno a otro es cambiar variables de entorno, no código. El modelo se elige **por rol**
(`rag_answer`, `judge`, `router`, `translation`, `agent`), porque cada uno exige cosas distintas.

```bash
uv run python scripts/check_keys.py               # qué modelo usa cada rol y si falta clave
uv run python scripts/check_keys.py --list-models # modelos que expone tu suscripción
uv run python scripts/probe_model.py gpt-6-luna   # ¿sirve para cada rol? (con llamadas reales)
```

El sondeo comprueba **catálogo, chat, function calling y salida estructurada**. No es un adorno: de
tres modelos baratos probados, solo `gpt-6-luna` pasó las cuatro pruebas, y es además el más barato
del plan (0,10 $/0,50 $ por millón de tokens; la sonda completa costó **0,00002 $**).

Detalle de las trampas encontradas (endpoints por familia de modelo, cabecera de sesión obligatoria,
contenido en lista con la API de Responses, presupuesto de tokens en modelos de razonamiento):
**[`docs/elegir_modelos.md`](docs/elegir_modelos.md)**.

---

## Demo

Comparativa de telemetría generada por el agente (vuelta rápida VER vs NOR, Monza 2024):
la línea avanza con la vuelta y marca el punto exacto del trazado en cada instante.

![Demo de telemetría](docs/demo/telemetria_2024_Monza_R.gif)

```bash
uv run python scripts/make_demo_gif.py --year 2024 --gp Monza --session R --drivers VER NOR
```

El GIF sale de los mismos agregados que ve el LLM (`aggregate_telemetry`): **4,4 MB → 2,0 MB** de
GIF para representar 2 × 632 muestras × 8 canales, porque el agente nunca toca la telemetría cruda.


### Proyecto 3: el Steward forense — de un clip al expediente

```bash
# Un clip corto de incidente -> observacion, categoria, articulos y expediente (md + json + PDF)
uv run python scripts/analizar_incidente.py data/incidentes/caso_A_colapinto_43.mp4 --vuelta 38
```

El expediente sale con **10 secciones** —incluidas *"lo que NO se ha podido determinar"* y *"firma
humana"*— más la **tira de fotogramas anotada** y el **PDF** con esa tira dentro. El PDF se genera
**leyendo el mismo markdown**: no puede divergir del informe.

**La tira anotada lleva cuatro cosas, y las cuatro son datos o afirmaciones del informe:**

| Marca | De dónde sale |
|---|---|
| **Banda de movimiento** bajo cada fotograma | Diferencia media de píxeles entre fotogramas — **medida**, determinista y gratis |
| **Pico** en ámbar | El mayor movimiento de la tira |
| **Recuadro rojo + "contacto"** | El instante de contacto que declaró el modelo |
| **Recuadro verde + "indicio"** | Los fotogramas que señalan los indicios, y **solo los sustentados** por un fotograma real |

**No hay recuadros por coche, y es deliberado.** Los `coches_implicados` son descripciones de texto
("Alpine azul/rosa con dorsal 43"), no coordenadas, y pedírselas a un modelo que **se ha medido que se
inventa incidentes** produciría recuadros fabricados: una imagen que *parece* una prueba y no lo es.
Una barra que sale de restar píxeles **no puede inventarse nada**.

**Reanalizar el mismo clip cuesta $0 y 0,04 s** (antes 1m16s). La caché guarda también los fotogramas,
y su clave lleva el modelo y la pregunta además del vídeo — cachear solo por el vídeo devolvería el
resultado del modelo *anterior*.

**Lo que cuesta y lo que tarda, medido sobre 5 análisis reales:**

| | Valor | Nota |
|---|---|---|
| Coste por análisis | **$0,0031–0,0045** (media $0,0038) | 9.247–14.380 tokens de salida: el modelo razona mucho antes de responder |
| Latencia en frío | **63–181 s** (media 113 s) | Desglose: modelo ~74 %, extracción de fotogramas ~26 % |
| Latencia con caché | **0,04 s** | |
| Techo de gasto | **$0,05** por análisis | Acotado de verdad: el límite de tokens se deriva del dinero que queda |

> **Sobre el coste: este número se midió dos veces y las dos eran verdad.** El primer valor
> (**$0,00034**, con 4 fotogramas) era correcto para la configuración de entonces. El pipeline cambió
> después — hoy envía 7–12 fotogramas y el modelo produce 9.247–14.380 tokens — y el coste subió
> **~12×** sin que nada avisara. Lo detectó el test de regresión de coste (BUG-037). **Un número
> medido tiene fecha de caducidad, y no avisa.**

#### El número, medido contra el ground truth de la FIA

```bash
uv run python scripts/evaluar_steward.py     # 0,7 s con caché
```

| Dimensión | Resultado | n |
|---|---|---|
| **Detección** (¿hay algo que revisar?) | **8/9 (89 %)** | 9 |
| **Detección estricta** (¿afirma contacto?) | **1/9 (11 %)** | 9 |
| **Categoría** | **1/4 (25 %)** | 4 |
| **Coches implicados** | **10 % de cobertura** | 8 |
| **"No concluyente" bien usado** | 1 caso | 9 |

> **El titular honesto:** *de 9 casos, el sistema señaló "algo que revisar" en 8, pero **solo afirmó
> contacto en 1**; acertó la categoría en 1 de los 4 casos en que la FIA la había definido, e
> identificó el 10 % de los coches que la FIA nombró. Y en el clip de control —donde no hubo
> incidente— **dijo que había indicios**.*

**Con n=9 el número ya no es anecdótico**, pero la muestra sigue contando: **tres de las cuatro
dimensiones estaban sobrevaloradas cuando se midieron con n=3** (el "100 %" de categoría era **un solo
caso**), y la distancia **89 % ↔ 11 %** es el coste medido del campo `indicios`. El detalle, incluido
**por qué el control negativo falla y por qué no conviene "arreglarlo"
quitando los indicios**, está en [`docs/hallazgos_evaluacion_steward.md`](docs/hallazgos_evaluacion_steward.md).

**La sanción no se evalúa a propósito:** el sistema devuelve el reparto de precedentes, no una cifra,
porque la decisión real depende de factores que no están en el vídeo.

---

## Estado por hitos

| Hito | Estado | Qué se entregó |
|---|---|---|
| 0.1 Spike de viabilidad | ✅ | FastF1 medido: caché obligatoria (5,8×) |
| 1.1 Ingesta jerárquica | ✅ | 1.581 chunks con jerarquía + 45 decisiones parseadas |
| 1.2 Búsqueda híbrida | ✅ | Qdrant + BM25 + RRF + reranking local |
| 1.3 Cadena RAG con citas | ✅ | LCEL + verificación de citas + normalización de idioma |
| 1.4 Observabilidad dual | ✅ | LangSmith + Langfuse self-hosted, sobrecarga medida |
| 1.5 Evaluación | ✅ | 15 casos con ground truth real + Ragas (con salvedades) |
| 2.1 Herramientas FastF1 | ✅ | 4 `@tool` con schemas Pydantic, agregados + PNG |
| 2.2 Grafo LangGraph | ✅ | 6 nodos, router, bucle ReAct, memoria y HITL |
| 2.3 Memoria persistente | ✅ | SQLite por `thread_id`, verificado multi-turno |
| 2.4 HITL | ✅ | `interrupt()` + `Command(resume)` verificados sobre HTTP |
| 2.5 API + feedback | ✅ | `/chat`, `/approve`, `/feedback` → Langfuse |
| Semana 7 Robustecimiento | ✅ | Errores de FastF1 tratados, este README |
| **Fase 2 (prototipo)** | ✅ | **Vídeo → fotogramas → análisis**: cadena verificada de punta a punta, ver abajo |
| 3.14 Aprobación humana | ✅ | El expediente no vale sin firma: `interrupt()` + `Command(resume)` |
| 3.10 El número de acierto | ✅ | 3 casos con ground truth de la FIA, medidos **por dimensiones** → [`docs/hallazgos_evaluacion_steward.md`](docs/hallazgos_evaluacion_steward.md) |
| 3.12 Expediente en PDF + prueba por afirmación | ✅ | `informe_pdf.py` (se genera leyendo el markdown) + `pruebas.py` (cada hecho cita su fotograma) |
| 3.13 Caché y latencia | ✅ | Reanalizar el mismo clip: **$0 y 0,7 s** (antes 1m16s) |
| **Fase 4: pack de QA** | ✅ | Plan, 43 defectos, trazabilidad, exploratorias, WCAG y cobertura medida → [`docs/qa/`](docs/qa/README.md) |

**Tests: 545 en verde** (`uv run pytest`) · **smoke suite: 30 en ~4 s** (`uv run pytest tests/test_smoke.py`)
· **cobertura medida: 76,97 %** con umbral declarado de 70 % · `ruff` en cero avisos. *(En CI limpio;
con corpus PDF/Qdrant y caché FastF1 locales: más tests y mayor cobertura.)*

---

## Proyecto 3: análisis de vídeo de incidentes (Fase 2, en desarrollo)

El Steward recibe **un vídeo corto de un incidente** y emite un **expediente**: qué ha pasado, en qué
categoría encaja, qué artículos se citaron de verdad en casos así, qué sanción procede (o que no
procede ninguna) y qué **no** se ha podido determinar. Con la **tira de fotogramas** como prueba
visual y la firma humana al final.

```bash
# Analizar un vídeo de incidente -> expediente
uv run python scripts/analizar_incidente.py ruta/al/incidente.mp4

# O al revés: buscar los incidentes en una sesión y dibujarlos (sin metraje externo)
uv run python scripts/detectar_incidentes.py --year 2024 --gp Monza --dibujar 3

# Y sobre una carrera grabada: localizar los incidentes con los datos de la FIA y cortarlos
uv run python scripts/cortar_incidentes.py --year 2026 --gp Azerbaijan --cortar 4 --con-replay
```

El corte de clips funciona **sin recodificar** (copia los streams, como LosslessCut): instantáneo y
sin pérdida de calidad. Se indica si el corte se desplaza al fotograma clave anterior.

**De una carrera grabada se puede sacar el ground truth automáticamente**: los mensajes de dirección de
carrera de FastF1 traen el incidente, los coches y **la sanción final** (p. ej. *"10 second time penalty
for car 43 - causing a collision"*). Cada clip sale ya etiquetado como caso de evaluación. Con un aviso
importante, medido: la retransmisión **no siempre está enfocando** el incidente, así que sirve para
saber qué pasó y cuándo, pero no siempre para tener la evidencia visual. Detalle en
[`docs/hallazgos_cortes.md`](docs/hallazgos_cortes.md).

### Sincronizar la grabación con la telemetría, sin calibrar a mano

Para cortar el clip de un incidente hay que saber **en qué segundo del vídeo** ocurre algo que los datos
sitúan en un tiempo de sesión. Antes eso se hacía a ojo y el desfase resultante se escribía en el
código, así que solo valía para esa grabación.

`scripts/sincronizar_automatico.py` lo hace solo: el contador de vueltas de la pantalla es un reloj que
cambia una vez por vuelta, así que se **extrae solo esa franja** (200×30 px, 700 recortes en 9 s), se
detectan los cambios **por píxeles** (gratis y local) y se pregunta al modelo unas pocas veces para
anclar qué vuelta es cada tramo. El desfase se calcula **por mediana, con su incertidumbre**, y el
programa termina diciendo si sirve:

```
desfases por par: [2893.7, 2934.1, 2969.4, 2909.6, 2902.7, 2877.7, 2895.6]
desfase (mediana): 2902.7s | incertidumbre (MAD): 9.0s
VEREDICTO: ACEPTABLE CON AVISO: sirve para cortar clips de mas de 18s, no para menos.
```

Y el cortador **lee esa calibración** en vez de llevarla escrita. Las cuatro trampas (el gráfico es
semitransparente; el umbral relativo se desploma; la transición se anima; las lecturas del modelo
retroceden y el contador no) están medidas en
[`docs/sincronizacion_video.md`](docs/sincronizacion_video.md).

**Flujo** (`src/project3_forensic_steward/`):

| Paso | Módulo | Coste |
|---|---|---|
| 0. **Encontrar los incidentes candidatos** en la telemetría de una sesión | `incidents` | **$0** |
| 0b. **Dibujar** el incidente (vista cenital + GIF desde las posiciones) | `reconstruccion` | **$0** |
| 0c. **Triar un clip**: separarlo en planos y preguntar por cada uno | `scripts/triaje_clip.py` | ~$0,003/plano |
| 1. Localizar el incidente (24 fotogramas a 160×90, movimiento por píxeles) | `frames` | **$0** |
| 2. Observar la secuencia (8 fotogramas, **todos en una petición**) | `vision` | ~$0,005 |
| 3. Categorizar + precedentes reales del corpus | `taxonomy` | $0 |
| 4. Expediente: informe + tira + trazabilidad | `case_file` | $0 |

El paso 0 **invierte el flujo**: en vez de esperar a que alguien pregunte por un incidente, el sistema
los busca en los datos de posición de toda la carrera. Sobre Monza 2024 encuentra **99 salidas de
pista y 174 acercamientos**, y descarta **247 artefactos con su motivo** (posiciones congeladas,
coordenadas repetidas). Todo sin LLM.

⚠️ Y declara lo que **no** puede afirmar: con **11,8 m entre muestras** de posición y un coche de
5,6 m, **un contacto no es detectable**. El detector propone candidatos; el vídeo confirma. Detalle
en [`docs/hallazgos_posiciones.md`](docs/hallazgos_posiciones.md).

### ⚠️ Los modelos de visión se inventan incidentes

Medido con metraje real, no supuesto. Sobre un clip verificado donde los coches circulan con
normalidad, los modelos de visión **describen accidentes múltiples con restos y humo que no existen**:

| Modelo | Aciertos | **Inventa** |
|---|---|---|
| **`deepseek-v4-flash-vision-exp`** (el elegido) | **6/6** | **0** |
| `minimax-m3` | 1/2 | 1 |
| `qwen3.8-flash` | 0/4 | **4** |

Por eso el análisis pide ahora **una segunda opinión** (`--verificar`, por defecto repite con el mismo
modelo) y, si los dos veredictos **no coinciden**, el expediente se marca como **no concluyente** en
vez de elegir uno. Un Steward que se inventa un accidente es peor que uno que no contesta.

Detalle completo en [`docs/hallazgos_fiabilidad_vision.md`](docs/hallazgos_fiabilidad_vision.md).

**La regla del proyecto: la imagen describe, el reglamento decide.** El modelo de visión no dicta
sanciones; la propuesta sale de la **sanción más frecuente en los precedentes reales** de esa
categoría.

### Lo que se midió antes de construir (y por qué importa)

| Hallazgo | Consecuencia |
|---|---|
| De **8 modelos** probados, solo **2 ven las imágenes *y* responden** | El rol `vision` usa `minimax-m3`; el modelo con "vision" en el nombre **no contesta** |
| Un **HTTP 200 con contenido vacío** parece "no encontré nada" | Se trata como **error** (`FalloVision`) con reintento y respaldo: decir "no veo contacto" sin haber mirado es el peor fallo posible |
| **640×360 y 320×180 cuestan lo mismo** (900 tokens) | Hay un suelo de facturación: bajar más solo pierde detalle |
| El pico de movimiento está en la **aproximación**, no en el golpe | La ventana se define por el episodio de movimiento: cubre el contacto (medido: 0,48–1,43 s) |
| La **salida** es el 55–81 % del coste | El gasto está en la respuesta, no en las imágenes |

Detalle completo en [`docs/hallazgos_video.md`](docs/hallazgos_video.md).

### Lo que falta y lo que hace falta de una persona

- ⚠️ **Un clip real para medir acierto.** El vídeo sintético de prueba (dos rectángulos que se cruzan)
  es **ambiguo** y sirve para fiabilidad, no para precisión. Hace falta una grabación propia en
  simulador (iRacing, Assetto Corsa): es además la vía limpia para las demos, porque el vídeo de F1
  está protegido por derechos de autor.
- Enlazar el expediente con la cadena RAG del Proyecto 1 (hoy los artículos salen de los precedentes).
- Aprobación humana por HTTP, reutilizando el HITL del Proyecto 2.
- Latencia: 65 s por análisis es demasiado para una demo en directo.

---

## Arquitectura de datos del agente

La decisión de diseño que más consecuencias tiene en el Proyecto 2:

| Tarea | Quién la hace | Por qué |
|---|---|---|
| Clasificar la intención | LLM (con respaldo por palabras clave) | El lenguaje natural es ambiguo |
| Calcular telemetría y agregados | pandas | Reproducible y testeable sin LLM |
| Decidir si merece la pena parar | Python (`strategy.py`) | Es comparar dos números |
| Redactar la explicación | LLM | Es lo que un LLM hace bien |
| Aprobar una orden de parada | Persona (HITL) | Decisión con consecuencias reales |

**La telemetría cruda nunca entra en el contexto del LLM.** Una vuelta son 632 muestras × 8 canales;
`aggregate_telemetry()` la reduce a ~13 números, y el LLM recibe esos números y la **ruta** del PNG.

Por el mismo motivo no hay *codegen*: las herramientas son `@tool` con schema Pydantic, así que los
argumentos se validan antes de ejecutar y cada llamada queda trazada con sus parámetros.

---

## Resultados medidos

### Datos y recuperación

| Medición | Valor |
|---|---|
| Carga de sesión FastF1 en frío | **10,4 s** (9,6–10,4 s) |
| Carga en caliente (caché) | **1,8 s** → **5,8×** |
| Construcción del índice (1.581 chunks, embeddings locales) | 109 s |
| Consulta con reranking | 1,1–1,8 s |
| Comparativa completa de telemetría (2 pilotos + PNG) | **2,1–2,7 s** con caché caliente |

### Observabilidad (Hito 1.4)

| Medición | Resultado |
|---|---|
| Sobrecarga de trazar en ambos sistemas (LLM de latencia fija, 30 iteraciones) | **+2,7 ms (+1,1 %)** |
| Coste por consulta (`gpt-oss-120b`, 4 chunks) | **~$0,0005** |
| Langfuse self-hosted (consumo real) | ~2,1 GB RAM · ~5,8 GB disco |

### Evaluación (Hito 1.5)

15 casos de prueba construidos a partir de **Stewards' Decisions reales**, cuyo campo `Infringement`
cita el artículo infringido → ground truth sin intervención de ningún LLM.

| Métrica | Groq (`gpt-oss-120b`) | OpenCode Go (`gpt-6-luna`) | Cómo se mide |
|---|---|---|---|
| `retrieval_hit_rate` | 0,60 | **0,76** (11–12/15, N=3) | ¿Está el artículo correcto entre las fuentes? (base determinista; con expansión de consulta, media de 3 pasadas, Mejora nº 1) |
| `citation_hit_rate` | 0,60 | 0,60 | ¿Citó el artículo correcto? (determinista) |
| `citation_precision` | 0,77 | **1,00** | ¿Sus citas existen en las fuentes? (anti-alucinación) |
| `answer_relevancy` | 0,73 | 0,73 | Juez LLM: 11 respuestas sustantivas, 4 rechazos explícitos |
| `faithfulness` (Ragas) | 0,34 (n=11/15) | — | **No concluyente**: ver más abajo |
| `context_recall` (Ragas) | — (0/15) | 0,75 (n=1/2) | Con `RAGAS_JUDGE_MAX_TOKENS=12000` empieza a dar valores |

> **`retrieval_hit_rate` 0,60 → 0,76 de media (0,73–0,80; 11–12/15; N=3) con la expansión de consulta
> (Mejora nº 1).** El 0,60 era la línea de base registrada y es determinista. Con la expansión
> (`query_expansion.py`, habilitada por defecto en `retrieve`), medido sobre los **mismos 15 casos** con
> recuperación pura (`scripts/benchmark_query_expansion.py`), el resultado **cambia entre pasadas**
> porque las variantes las genera un LLM: no es un número determinista y publicarlo como un único valor
> era un error. Gana siempre tres casos que fallaban por vocabulario (`B1.6.2` *unsafe release*,
> `B1.8.6` *left the track* del GP británico, `B1.6.3` pit lane speeding del GP español) y en 2 de las
> 3 pasadas pierde uno que la base acertaba: la expansión **no es monótona**. Los que siguen fallando
> no son de vocabulario sino de **nivel de abstracción** (*"4th Control Electronics Unit"* → B8.2.2).
> Detalle, tablas por pasada y límites: [`docs/hallazgos_evaluacion.md`](docs/hallazgos_evaluacion.md) §4.1.

Detalle, metodología y los bugs que destapó: **[`docs/hallazgos_evaluacion.md`](docs/hallazgos_evaluacion.md)**

Dos lecturas de esta tabla, y las dos importan:

1. **Cambiar de modelo NO mueve la recuperación** (0,60 exacto en ambos): quien decide si aparece el
   artículo correcto son los embeddings locales, BM25 y el reranker, ninguno de los cuales es un LLM.
   La excepción medida es la expansión de consulta: mete un LLM en el camino de recuperación y sí mueve
   el número (0,60 → 0,76 de media), a cambio de una llamada más por consulta y de perder el determinismo.
2. **Cambiar de modelo sí mejora la fidelidad de las citas**: de 0,77 a **1,00**, es decir, cero citas
   inventadas. Para un asistente de comisarios, eso es el beneficio que cuenta.

Cuando el artículo correcto no aparece entre las fuentes, el sistema **se niega a responder en vez de
inventar**: los 4 casos de relevancia 0.0 son literalmente *"No encuentro base normativa para
responder a eso"*.

### Agente (Hito 2.5)

- Trazas verificadas en Langfuse: **5 `race-engineer.chat` + 1 `race-engineer.approve`**.
- Feedback 👍/👎 registrado como score `user_feedback`, **enlazado al `trace_id`** de la respuesta
  valorada (así se puede abrir la traza culpable de una respuesta mala).

---

## Corpus

| Dataset | Ficheros | Tamaño | Origen |
|---|---|---|---|
| Reglamentos FIA 2026 (secciones A, B, C, F) | 4 PDFs | 8,6 MB | `fia.com/regulation/category/110` |
| Stewards' Decisions (2026, 12 tipos de incidente) | 45 PDFs | 18,0 MB | `fia.com/system/files/decision-document/` |
| Caché de telemetría FastF1 | por sesión | ~85 MB | timing público de F1 |

PDFs y caché **no se versionan**: se regeneran con los scripts de `scripts/`.

---

## El pack de QA: este proyecto como evidencia de testing

> Este repositorio no solo *funciona*: está **probado**, y la prueba está documentada como lo
> documentaría un equipo de QA. El pack completo vive en [`docs/qa/`](docs/qa/README.md).

**Por qué está aquí.** El modo de fallo más peligroso de este sistema no es un *crash*: es **una
respuesta incorrecta dicha con confianza**. Un steward automático que se inventa un accidente, o que
acusa a un piloto justo de lo que acaba de decir que no ocurrió, es peor que uno que falla. Eso hace
que el testing no sea un trámite: es la parte del proyecto que decide si el resultado sirve.

### Qué contiene

| Documento | Qué es |
|---|---|
| [`test_plan.md`](docs/qa/test_plan.md)| Plan de pruebas: sistema bajo prueba, alcance, perfil de riesgo y criterios de entrada/salida |
| [`user_journeys.md`](docs/qa/user_journeys.md) | **6 recorridos de punta a punta**, cada uno con su criterio de aceptación y **el fallo silencioso que protege** |
| [`defect_register.md`](docs/qa/defect_register.md) | **43 defectos, todos cerrados**, formato Jira: reproducción, causa raíz, evidencia y **test de regresión** |
| [`traceability_matrix.md`](docs/qa/traceability_matrix.md) | **35 requisitos** → criterios de aceptación → tests, **con los huecos declarados** |
| [`exploratory_sessions.md`](docs/qa/exploratory_sessions.md) | 5 sesiones exploratorias con carta y timebox, y **lo que se refutó** |
| [`accessibility_review.md`](docs/qa/accessibility_review.md) | Revisión WCAG 2.1 con **contrastes medidos**, no estimados |
| [`coverage_report.md`](docs/qa/coverage_report.md) | **76,97 %** de cobertura por módulo, con los huecos nombrados |
| [`api_collection.json`](docs/qa/api_collection.json) | Colección de Postman: contrato, negativos y transiciones de estado |

### Los números

| | |
|---|---|
| Tests | **545 en verde** (33 ficheros) |
| Smoke suite | **30 casos en ~4 s**, sin red ni claves — la puerta antes de llamar "released" a nada |
| Defectos | **38 levantados, 38 cerrados, 0 abiertos** (6 críticos, 14 altos, 16 medios, 2 bajos) |
| Exploratorias | **~40 % de los defectos** salieron de 5 sesiones con carta |
| Cobertura | **76,97 %** medida · umbral **declarado** de 70 % en CI |
| Accesibilidad | **4 comprobaciones WCAG automatizadas** (contraste, color, texto alternativo) |

### Los defectos que valen la pena leer

No son "el botón es del color equivocado". Son estos:

- **BUG-001 — una respuesta vacía del modelo se leía como "no hay nada".** El sistema podía decir *"no
  se aprecia contacto"* **sin haber mirado**. Un fallo de corrección disfrazado de resultado. Ahora,
  no contestar es un **error** (`FalloVision`), no una observación vacía.
- **BUG-003 — el modelo de visión describió un accidente múltiple que no existía.** Medido en 8
  modelos: ninguno es fiable a la primera (`qwen3.8-flash` inventó **4 de 4**). De ahí la segunda
  opinión, el campo de indicios y la decisión de que **la referencia es la FIA, no otro modelo**.
- **BUG-008 — el informe decía "sin choque" y la categoría salía "Provocar una colisión".** El
  sistema se contradecía a sí mismo en el mismo documento.
- **BUG-014 — la comprobación anti-alucinación decía "válida" citando el artículo equivocado.** Y la
  entrada del registro **corrige su propia descripción inicial**: `B1.6.3a` contra un chunk `B1.6.3`
  **no** es un defecto, porque la letra es un apartado *dentro* del chunk. Confundirlo con un bug
  llevaba a "arreglar" algo correcto.
- **BUG-023 — una caché convirtió un fallo transitorio en permanente.** El primer fallo se guardó
  como bueno y el segundo lo leyó como válido.
- **BUG-030 a 032 — tres huecos de validación** que salieron de escribir los tests de contrato:
  un mensaje vacío gastaba una llamada al proveedor, la decisión HITL era una cadena libre (una
  errata dejaba el grafo en un estado indefinido) y el valor del feedback no tenía rango.
- **BUG-034 — el PDF sustituía su imagen de prueba por un marcador.** El informe se generaba sin
  error, con la frase `[falta la imagen]` donde iba la evidencia. **Un defecto disfrazado de
  resultado**, la misma clase que BUG-001.
- **BUG-035 — un fallo en el propio instrumento de medida.** La evaluación reportaba **0 % de
  cobertura de coches** cuando el coche sí estaba identificado: buscaba los números solo en la prosa.
  Un defecto del producto hace que el producto esté mal; **uno de la evaluación hace que todas las
  decisiones futuras estén mal, con aspecto de dato**.

### Cómo se ejecuta

```bash
uv run pytest                          # los 292
uv run pytest tests/test_smoke.py -q   # los 30 de humo, en 5 s
uv run ruff check src scripts tests    # cero avisos
uv run python scripts/qa/cobertura_por_modulo.py   # la tabla de cobertura, regenerada
```

Y en CI: [`.github/workflows/ci.yml`](.github/workflows/ci.yml) ejecuta lint + suite + smoke en cada
push.

### Lo que este pack NO afirma

- **No hay CI disparándose todavía**: el workflow está listo, pero el repo no tiene remoto.
- **No hay pruebas de carga**: no existe un modelo de tráfico real; probar una ficción daría una
  confianza ficticia.
- **La accesibilidad a nivel de documento sigue siendo manual** (orden de encabezados, cambio de
  idioma). Las tres comprobaciones automatizables están automatizadas y el resto **se declara**.
- **El smoke suite no sustituye a los 292**: es el subconjunto que tiene que pasar siempre.

---

## Estructura

```text
F1/
├── data/
│   ├── fia_regulations/2026/     # PDFs + manifest.json con sha256
│   ├── stewards_decisions/       # 45 PDFs + manifest + _discovered_urls.json
│   ├── f1_cache/                 # caché FastF1 (obligatoria: 5,8× más rápido)
│   ├── processed/                # chunks.jsonl, decisions.jsonl, eval_set.jsonl
│   └── threads.sqlite            # memoria del agente (runtime, no versionado)
├── docs/
│   ├── roadmap.md                    # EL PLAN del proyecto y su estado (fuente de verdad)
│   ├── hallazgos_*.md                # lo medido en cada investigacion: corpus, evaluacion,
│   │                                 # fiabilidad de vision, video, posiciones, cortes, HITL
│   ├── elegir_modelos.md             # proveedor y modelo por rol, y sus trampas
│   ├── comparativa_observabilidad.md # LangSmith vs Langfuse
│   ├── sincronizacion_video.md       # el desfase video<->telemetria y como se mide
│   ├── configurar_claves.md
│   └── qa/                           # pack de QA (ver docs/qa/README.md)
├── deploy/langfuse/              # Langfuse self-hosted (docker compose)
├── scripts/                      # descargas, spike, benchmark, evaluacion, analisis
├── src/
│   ├── project1_virtual_steward/     # ingest, hybrid_retriever, rag_chain,
│   │                                 # query_translation, observability, evaluate
│   ├── project2_race_engineer/       # telemetry, tools, strategy, graph, api
│   └── project3_forensic_steward/    # frames, vision, taxonomy, incidents,
│                                     # reconstruccion, case_file, informe_pdf, pruebas
├── .github/workflows/ci.yml      # lint + suite + smoke en cada push
└── tests/                        # 545 tests (30 de humo, 8 de contrato de API, 14 de gateway, 13 de citas/presupuesto, 10 de límites)
```

---

## Hallazgos clave

**Del corpus y el RAG** (detalle en [`docs/hallazgos_corpus.md`](docs/hallazgos_corpus.md)):

1. **La FIA cambió la numeración en 2026**: `Art 33.3` (esquema clásico, decisiones de 2025)
   equivale a `B1.8.6`. El corpus contiene ambos esquemas a la vez.
2. **La cabecera de los PDFs de la FIA lleva la letra de la sección + el número de página**
   (`B10` en la página 10). El chunker lo leía como número de artículo y generaba **279 chunks
   falsos (18 % del corpus)**, que además desplazaban a los correctos. Arreglarlo subió el acierto
   de recuperación del 47 % al **60 %**. Lo destapó la evaluación, no las pruebas manuales.
3. **El acierto falla por vocabulario, no por el modelo**: los 6 casos sin acierto son incidentes
   donde la decisión dice *"unnecessarily impeded"* o *"unsafe release"* y el reglamento los
   formula de otra manera. En pit lane speeding, donde el texto coincide literalmente, acierta 6 de 7.
4. **La telemetría cruda nunca entra en el prompt**: de ~5.000 números a 13.
5. **La caché de FastF1 no es una optimización, es un requisito**: 5,8× de diferencia.
6. **El archivo de decisiones de la FIA no es paginable por HTTP** (listado servido por JS):
   ampliar el corpus = añadir URLs a `_discovered_urls.json`.

**De la evaluación** (detalle en [`docs/hallazgos_evaluacion.md`](docs/hallazgos_evaluacion.md)):

7. **El ground truth no hace falta generarlo con un LLM**: las decisiones reales ya citan el
   artículo infringido. De 45, **15 citan artículos que existen en el corpus**; las otras 29 citan
   el Código Deportivo Internacional, que no está en el corpus y por eso no son casos válidos.
8. **Una métrica puede fallar por cómo la diseñas tú, no por el sistema**: `context_recall` marcaba
   0,02 porque la referencia incluía la sanción concreta, que vive en el documento de la decisión y
   no en el corpus. Era imposible de satisfacer por construcción.
9. **Ragas no funciona completo con el plan gratuito de Groq**: (a) `ragas 0.4.3` no importa con
   LangChain 1.x — pide un módulo que `langchain-community 0.4` eliminó, arreglado con un shim de
   4 líneas; (b) Groq rechaza `n > 1`, así que `answer_relevancy` y `context_precision` devuelven
   `nan`; (c) **el límite de 200.000 tokens/día** se agota con una sola suite completa, y
   `context_recall` no llegó a dar ni un valor. **Es un límite del proveedor, no del sistema**.
10. **Cuando Ragas no puede, el ground truth real es mejor juez**: comparar identificadores de
    artículo contra lo que dictaminaron los comisarios es determinista y no tiene margen de
    interpretación.

**Del agente** (código en `src/project2_race_engineer/`):

10. **Los loggers de FastF1 están anidados**: el logger de `fastf1/events.py` se llama
    `fastf1.fastf1.events`. Silenciar `fastf1.events` no hace nada (hay que usar
    `fastf1.set_log_level`). Eso mismo rompió mi detector de correcciones de GP hasta que
    enganché el handler al logger padre.
11. **`session.drivers` devuelve números de coche, no códigos de 3 letras.** Usarlo tal cual hacía
    que `list_drivers` devolviera `"16"`, `"81"`.
12. **La caché de sesiones se puede "envenenar"**: si una consulta barata (sin telemetría) deja la
    sesión cacheada, la siguiente comparación de telemetría falla con `DataNotLoadedError`. La clave
    de caché tiene que incluir si la telemetría está cargada.
13. **FastF1 sustituye un GP mal escrito por otro sin avisar** (`'GP Inventado' → 'British Grand
    Prix'`). Se detecta capturando su propio log; comparar cadenas de texto daba falsos positivos
    con `'Monza'` vs `'Italian Grand Prix'`.
14. **La degradación cruda por vuelta puede salir negativa**: el coche se aligera ~1,5-2 kg por
    vuelta y eso regala ~0,05 s/vuelta, más que la degradación del neumático. Se mide por regresión
    y se corrige el efecto del combustible (documentado y ajustable).
15. **El "modo de uso" importa**: en una carrera ya terminada quedan 0 vueltas, así que calcular
    estrategia "ahora" no significa nada. El agente sitúa el análisis en una vuelta concreta
    (`at_lap`), que es el caso realista al no haber telemetría en vivo.

---

## Limitaciones (dichas claramente)

1. **El conjunto de evaluación es pequeño y sesgado**: 15 casos, y 11 sobre solo dos artículos
   (pit lane y límites de pista). Es lo que contienen las 45 decisiones descargadas.
2. **Ragas funciona, pero hay que ganárselo.** Exige a la vez: modelo que acepte el parámetro `n`
   (no vale la API de Responses), presupuesto de tokens amplio (`RAGAS_JUDGE_MAX_TOKENS=12000`) y
   paciencia (~30 s por caso). Las métricas deterministas siguen siendo la base.
3. **La comparativa LangChain vs LlamaIndex está hecha** (D-6): port completo sobre los mismos 1672
   chunks y los mismos 15 casos. LlamaIndex puro 0,73 (11/15) frente a LangChain puro 0,60 (9/15), pero
   **los fallos se cruzan** — no gana nadie de forma concluyente. Detalle en
   [`docs/hallazgos_comparativa_frameworks.md`](docs/hallazgos_comparativa_frameworks.md). La comparativa
   LangSmith vs Langfuse también está hecha: [`docs/comparativa_observabilidad.md`](docs/comparativa_observabilidad.md).
4. **El pit loss ya no es un valor fijo (22 s): está medido por circuito** (Mejora nº 4 —
   [`docs/hallazgos_pit_loss.md`](docs/hallazgos_pit_loss.md)). Mediana global **23,49 s** (n=143
   paradas), rango **21,9–26,6 s** entre circuitos estables. Y al medir su efecto se **desmintió** la
   afirmación de que "es el parámetro que más mueve el resultado": moverlo ±2 s cambia la recomendación
   en **3 de 2506 escenarios (0,12 %)**, y solo en una carrera. Lo que gobierna la decisión es la
   degradación estimada — y esa es casi nula (mediana 0,035 s/vuelta).
5. **No hay telemetría en vivo** (los datos de F1 llegan tras la sesión): el agente es un analista
   retrospectivo, y así está diseñado el flujo HITL.

## De dónde salen (y de dónde NO) las imágenes de incidentes

Comprobado antes de diseñar nada, porque condiciona todo el Proyecto 3:

| Comprobación | Resultado |
|---|---|
| ¿Traen imágenes las decisiones de la FIA? | **No**: la única imagen de cada PDF es el logotipo de cabecera (verificado abriéndola) |
| ¿Se puede usar vídeo de F1? | **No**: F1 TV y YouTube están protegidos por derechos de autor |
| ¿Traen diagramas los reglamentos técnicos? | **Sí**: 13 figuras reales con contenido normativo (medidas, definiciones) — aprovechables para RAG multimodal |

Las tres vías limpias para las demos (grabación propia en simulador, **reconstrucción desde datos de
posición** de FastF1, e imágenes CC con atribución) están desarrolladas en el roadmap:
**[`../roadmap_F1.md`](../roadmap_F1.md) → Fase 2: Proyecto 3**.
