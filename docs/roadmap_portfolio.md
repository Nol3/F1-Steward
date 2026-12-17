# 🏁 Roadmap de portfolio — F1 Steward

> **Qué es este documento.** Plan de portfolio (2026-12-16) que se conserva como registro de las
> fases P0–P2 y de las decisiones de producto. **El estado actual y el handoff para nuevas sesiones
> están en [`roadmap_f1_steward.md`](roadmap_f1_steward.md) (F1-Steward) y en
> `Portfolio_Nol3/docs/roadmap_nol3_portfolio.md` (portfolio).** Fecha de corte original: 2026-12-16;
> actualizado el 2026-12-17 con lo entregado después.
>
> **Relación con el roadmap técnico.** `docs/roadmap.md` **no se borra ni se reescribe**: queda como
> el registro histórico del aprendizaje (Fases 0–4, calendario de 7 semanas, matriz para la oferta de
> QA). Este fichero manda sobre lo que se hace **a partir de hoy**; si hay discrepancia sobre qué
> tocar primero, gana este.
>
> **Regla de intervención (no negociable).** No se cambia el orquestador de agentes. Se conservan
> `RaceEngineerState`, los 6 nodos de P2, el router, el bucle ReAct, `interrupt()` /
> `Command(resume)` y el `SqliteSaver`. Las mejoras de abajo son **periféricas** (API, UI, evals,
> verificación de citas, presupuesto de estado) o **nodos/subgrafos nuevos**; nunca una reescritura
> del grafo existente.

---

## 1 · Estado de partida (medido)

| | |
|---|---|
| Tests | **545 tests recolectados** (16/12/2026) · smoke suite **30/30 en verde, ~4 s** |
| Cobertura | **76,97 %** con umbral declarado de 70 % · `ruff` en 0 avisos |
| Repo | Original privado `github.com/Nol3/F1_steward` (local) + copia pública **`github.com/Nol3/F1-Steward`** (MIT, CI en Actions) |
| Frontend | SPA React/TS/Tailwind con **4 pestañas** (Reglamento, Race Engineer, Steward forense, Triage); demo pública estática en **https://nol3.vercel.app/demos/f1-steward/** con 4 ejemplos de triaje (3 sintéticos + 1 FastF1 real Monza 2024), descarga JSON y contrato de unidades; landing `/f1-steward/` y caso de estudio `/f1-steward/caso-estudio/`; sin backend ni claves expuestas |
| Coste / latencia P3 | **$0,0031–0,0045** por análisis (media $0,0038) · **63–181 s** en frío (media 113 s) · **0,04 s** con caché |
| Acierto P3 | Detección 8/9 · estricta 1/9 · categoría 1/4 · coches 10 % · **n = 9** · control negativo falla |
| Observabilidad | LangSmith + Langfuse · sobrecarga **+2,7 ms (+1,1 %)** |

Notas de honestidad que también hay que llevar al portfolio:

- `docs/qa/coverage_report.md` está regenerado con la foto de hoy (**545 tests, 76,97 %** en clon
  limpio; más tests y mayor cobertura con PDFs/Qdrant/caché FastF1 locales); cuando cambie la suite hay que volver
  a ejecutar `scripts/qa/cobertura_por_modulo.py`.
- El CI público **está en verde en Actions** con jobs `test` y `frontend` (últimos runs: `49936056774`, 3m9s y `49928164758`, 2m30s): `ruff`, suite con cobertura, ramas de `graph.py`, verificador de números, smoke y `npm ci && npm run build`; ffmpeg preinstalado o `apt` con timeout. Los tests de smoke ya no dependen del `.env` local.
- La precisión de P3 es una muestra pequeña y el control negativo falla. En el portfolio se cuenta
  con su `n` y como **triage que se abstiene**, no como oráculo.

---

## 2 · Auditoría de partida (resumen)

| Módulo | Orquestación real hoy | Lo que ya es fuerte | Riesgo principal |
|---|---|---|---|
| **P1 · Virtual Steward (RAG)** | Cadena **LCEL** (no grafo): QueryTranslator → QueryExpander → HybridRetriever → prompt [FUENTE n] → LLM → `verify_citations` | Ground truth de decisiones FIA (15 casos); `citation_precision` 1,00 con el modelo elegido; observabilidad dual; respuesta que se abstiene | `verify_citations` comprueba que el artículo **existe** en las fuentes, no que la fuente **sostiene** la afirmación. `faithfulness` de Ragas no concluyente (0,34 · 11/15). Corpus con esquemas 2025 y 2026 sin guardarraíl de año |
| **P2 · Race Engineer (LangGraph)** | `StateGraph` de 6 nodos: router → telemetry (bucle ReAct, 4 `@tool`) / regulations / strategy (Python) → synthesizer; `interrupt()` + `Command(resume)`; `SqliteSaver` por `thread_id` | La tabla de quién decide qué (LLM / pandas / Python / humano) es la mejor decisión del repo; API `/chat`, `/approve`, `/feedback`; feedback atado al `trace_id` | `messages` crece sin ventana ni resumen y se pasa entero; sin tope de iteraciones ReAct, timeout ni presupuesto por petición; el synthesizer reescribe la respuesta ya citada del RAG. El gateway ya añade auth/CORS/rate-limit/request-id y sirve `/plots` |
| **P3 · Steward forense** | Pipeline CLI de módulos, fuera del LangGraph; `aprobacion.py` es un grafo de 1 nodo para la firma (`interrupt()` + SQLite) | Expediente md+json+PDF desde el **mismo markdown**; prueba por afirmación; doble opinión de visión; caché con modelo y pregunta; techo $0,05; reconstrucción sintética y sincronización vídeo↔telemetría | Sigue fuera del LangGraph (la API ya expone casos, PDF/tira, firma y jobs SSE); latencia en frío; n=9 y control negativo; clips de retransmisión con marca de agua no publicables |
| **Transversal** | Dos grafos + una cadena LCEL + un CLI; sin estado ni `thread_id` compartidos | Patrón HITL reutilizado; checkpointer SQLite; cada pieza es testeable sin LLM; gateway común con CORS, auth opcional, rate limit, request-id y errores saneados | Sigue sin gateway de estado/traza compartidos entre módulos. `_get_steward()` carga el índice dentro de la primera petición (~30 s) salvo warm-up. `project1_llamaindex` añade superficie fuera del relato |

**Lo que ya vende y no hay que tocar:** el LLM no ve el dato crudo (telemetría → agregados pandas;
tools con schema Pydantic; la identidad del coche la pone FastF1); citas que bloquean artículos
inventados; HITL con `interrupt()`/`Command(resume)` y checkpointer; ground truth de la FIA (15 casos
RAG, 45 decisiones, 9 incidentes); observabilidad dual medida; y un benchmark de visión que documenta
que qwen inventa 4/4 y deepseek 0/6, de donde sale la segunda opinión y el «no concluyente».

---

## 3 · Producto visual: el Workbench

Hay un **esqueleto de UI** en `frontend/` que consume el gateway; antes lo visual eran solo un GIF de
telemetría en el README, JSON de FastAPI, PDFs de expediente y trazas. Para un puesto **Junior AI
Engineer (Full-Stack)** ya hay una primera mitad Full-Stack que enseñar; falta el deploy, los casos
demo y el pulido para que la demo pública aguante 3 minutos sin instalar nada.

**Hecho:** SPA Vite + React + TS + Tailwind v4 en `frontend/` (build verificado). No se cambia el
grafo; el gateway de `src/api_gateway/` añade CORS, auth opcional, rate limit, request-id, errores sin
filtrar excepciones, `/plots`, `/regulations/ask`, casos/firma de P3 y jobs SSE.

| Pestaña | Qué se ve | Endpoint / gancho |
|---|---|---|
| **Reglamento** | Respuesta en español; chips de cita clicables (Art., sección, año, página); fragmento fuente al lado; citas inválidas en rojo; panel de recuperación dense/BM25/rerank | `POST /regulations/ask` → `RegulationAnswer` |
| **Race Engineer** | Chat con `thread_id`; badge de intención; timeline router→tools→synthesizer; tarjeta de aprobación si `pending_approval`; gráfica servida por URL; enlace `trace_id` a Langfuse | `/chat`, `/approve`, `/feedback` ya existían; nuevo `GET /plots/{id}` |
| **Steward forense** | Selector de casos precargados; progreso SSE con coste/tokens; tira de fotogramas anotada; «no concluyente» visible; formulario approve/edit/reject; PDF descargable | nuevos `POST /incidents/analyze` (job), `GET /incidents/jobs/{id}/stream`, `POST /incidents/{id}/sign`; pipeline completo por `thread_id` con `POST /incidents/pipeline/run`, `GET /incidents/pipeline/{thread_id}`, `POST /incidents/pipeline/{thread_id}/sign` |

---

## 4 · Página del proyecto en el portfolio

Narrativa: **problema → arquitectura y orquestación → decisiones clave → demo/evidencia → aprendizajes**.

| Sección | Mensaje | Prueba |
|---|---|---|
| **Hero** | «Un steward de IA que cita el reglamento, calcula con datos y firma expedientes»; el LLM nunca ve el dato crudo | 3 KPIs + vídeo 60–90 s silenciado + botón «Abrir demo» |
| **Problema** | Reglamentos densos, telemetría cruda y revisión de incidentes lenta: tres preguntas reales de un comisario | 3 preguntas con su resultado antes/después |
| **Arquitectura** | Un solo diagrama: FastAPI → router → 3 ramas → synthesizer, con estado, checkpointer y HITL. Leyenda de color: aquí decide pandas/Python/humano | Diagrama estático + versión viva en P1 |
| **Decisiones clave** | 3 tarjetas: citas verificadas (existe ≠ respalda, se dice), contratos `@tool` Pydantic, HITL real con `interrupt()`; abstención y doble opinión | Fragmento de código, test y captura del expediente |
| **Evidencia** | Workbench, caso forense firmado, costes/latencia, 545 tests, cobertura y CI | Enlaces a demo, PDF, repo y badge |
| **Límites y aprendizaje** | n=9, control negativo falla, 113 s en frío; qué harías con más datos | Tabla de límites y siguiente medición |

**Reglas visuales:** un solo código de color (azul = dato, ámbar = LLM, verde = verificado, rojo =
bloqueado); nada de logos F1 ni clips de TV (reconstrucción sintética o simulador); cada número con su
`n` y su fecha; la demo no finge tiempo real (caché 0,04 s, contador real si analiza en vivo); en móvil
el diagrama se convierte en tres tarjetas, una por módulo.

---

## 5 · Roadmap P0 / P1 / P2

Criterio de orden: lo que un reclutador técnico puede ver en 3 minutos y lo que sostiene la promesa
técnica. **Se para de añadir producto**; se invierte en enseñarlo, endurecer la API y cerrar los
huecos de fidelidad. **El grafo P2 no se toca.**

### P0 — Lo que desbloquea el portfolio

- [ ] **P0·1 · Repo público y CI visible.**
  Copia curada (sin clips de TV ni material no redistribuible), licencia + `asset policy`, README corto
  con screenshot y enlace a la demo; desde la publicación, commits atómicos.
  **Salida:** badge de CI verde y `git clone` + `uv sync` < 5 min en una máquina limpia.
  **Requiere persona:** decidir visibilidad y validar qué material es publicable.
  **Progreso 16/12:** repo público **https://github.com/Nol3/F1-Steward** creado con copia curada
  (MIT, sin rutas personales ni material no publicable; escaneo de secretos limpio). Tests de smoke
  desacoplados del `.env` local; los tests de vídeo ya no fallan si falta `ffmpeg` (se saltan).
  CI en Actions **verde** sobre el push (run 49891913531, 3m20s, con ffmpeg instalado); falta añadir
  el badge al README y cronometrar `git clone` + `uv sync` en una máquina limpia.
- [ ] **P0·2 · Workbench web + URL pública.**
  SPA React/TS/Tailwind con 3 pestañas; deploy frontend + API; casos forenses precargados y un hilo
  demo; sin claves en cliente.
  **Salida:** un desconocido pregunta, aprueba y descarga un PDF en 3 min sin instalar.
  **Progreso 16/12:** SPA en `frontend/` con las 3 pestañas y `npm run build` OK. **Demo pública
  estática desplegada en Vercel: https://nol3.vercel.app/demos/f1-steward/** (build con
  `VITE_DEMO_MODE=1` bajo `public/demos/f1-steward/` del portfolio; GitHub Pages de la cuenta
  redirige a un dominio antiguo sin DNS, así que no se usa), con fixtures precargados (consulta real
  de 2026 FIA Regs, comparativa real VER vs NOR Monza 2024 y expediente sintético con tira propia) y
  aviso visible de modo demo. No se exponen claves ni el backend FastAPI; falta el deploy con API
  viva/BFF (requiere cuenta de hosting y decidir presupuesto de claves) y pulido visual.
- [x] **P0·3 · API de producto.**
  CORS, API key, rate limit, request-id, errores sin filtrar excepciones; `GET /plots/{id}`; jobs
  async + SSE para visión; presupuesto por petición; warm-up del RAG.
  **Salida:** `/docs` completo + tests de contrato; ninguna ruta local en respuestas.
  **Hecho 16/12:** gateway en `src/api_gateway/` con CORS, API key opcional, rate limit, request-id,
  errores saneados, `/plots`, `/regulations/ask`, casos/firma P3, jobs SSE y warm-up opcional (14
  tests). Presupuesto de coste por petición con `F1_REQUEST_BUDGET_USD`: callback que aborta al
  superar el techo en `/chat`, `/approve`, `/regulations/ask` y `--max-usd` en visión; respuesta 402
  (7 tests).
- [x] **P0·4 · Citas end-to-end.**
  P2 devuelve las citas verificadas del P1 sin que el synthesizer las reescriba; `verify_citations`
  sobre la respuesta final; verificación por afirmación (cita textual/entailment) y objeto
  `citations[]` en la API.
  **Salida:** test que bloquea una cita inventada; caso con cita válida visible en UI.
  **Hecho 16/12:** `src/project2_race_engineer/citations.py` extrae artículos del texto final, marca
  `invalid`/`verified=False` lo que no está en las fuentes y adjunta fuente, página, cita textual y
  `support` léxico para las válidas. En `regulations` el synthesizer devuelve la respuesta del
  Virtual Steward sin segunda pasada al LLM; `ChatResponse.citations[]` lo expone en `/chat` y
  `/approve`; chips verdes/rojos en el workbench. 6 tests (incluida la cita inventada bloqueada).
- [x] **P0·5 · Presupuesto de memoria y coste del grafo.**
  Ventana + resumen de mensajes al entrar al synthesizer; tope de iteraciones ReAct, timeout y
  tokens/€ por thread; no cargar el índice dentro de la primera request.
  **Salida:** conversación de 20 turnos con contexto y coste acotados; test de regresión.
  **Hecho 16/12:** ventana de últimos N turnos (`AGENT_HISTORY_MAX_TURNS`, `AGENT_HISTORY_MAX_CHARS`)
  cortada por turnos completos para no romper pares tool_call/ToolMessage en `telemetry` y
  `synthesizer`; `recursion_limit` explícito (`AGENT_RECURSION_LIMIT`, default 20) con 409 si se
  supera; timeout por llamada LLM (`AGENT_LLM_TIMEOUT_S`) y timeout total por petición
  (`F1_REQUEST_TIMEOUT_S`, 504); warm-up del RAG ya existía. 10 tests nuevos. El resumen semántico
  de turnos antiguos queda como mejora futura (hoy se recortan turnos completos).

### P1 — Lo que da profundidad técnica

- [x] **P1·6 · P3 como subgrafo + firma por API.**
  Envolver el pipeline existente en un `StateGraph` (frames→visión→taxonomía→expediente→firma)
  reutilizando `aprobacion.py`; el grafo P2 no cambia.
  **Salida:** un `thread_id` sigue el expediente de principio a firma.
  **Hecho 16/12:** `src/project3_forensic_steward/grafo.py` define `EstadoSteward` serializable
  (JSON/msgpack para el checkpointer SQLite) y el grafo `fotogramas → vision → taxonomia →
  expediente → firma → persistir_firma`. El nodo `firma` es el `revision_node` real de
  `aprobacion.py` (`interrupt()` + `Command(resume)`); al reanudar se actualiza JSON, markdown y
  PDF del expediente firmado. API nueva: `POST /incidents/pipeline/run` (video relativo a
  `data/incidentes/`, corre en hilo), `GET /incidents/pipeline/{thread_id}` (estado y
  `pending_approval`) y `POST /incidents/pipeline/{thread_id}/sign` (approve/reject/edit; 409 si
  ya firmado o sin firma pendiente). 3 tests nuevos, incluido el flujo API completo. El grafo P2
  queda intacto.
- [x] **P1·7 · Evals de P2/P3 + coste por rol.**
  Router accuracy, éxito de tools, caminos HITL; conversaciones guionizadas; panel de coste/latencia
  por rol desde Langfuse; set de clips propios.
  **Salida:** informe reproducible; métricas publicadas con n.
  **Hecho 16/12:** `scripts/qa/evaluar_p2_p3.py` (offline) y `docs/evals_p2_p3.md` con n:
  router heurístico 11/12 (92 %) y router LLM real 12/12 (100 %, `gpt-6-luna`, 0 errores); 6
  conversaciones P2 guionizadas **6/6** (tool, chat, reglamentos con cita B1.6.3, HITL approve,
  HITL reject y multi-turno con memoria); P3 resumido desde el snapshot de 9 clips (detección 8/9,
  estricta 1/9, categoría 1/4, coches 10,4 % n=8); panel de roles medido con llamadas reales
  (`scripts/qa/medir_roles.py`, n=1 por rol; `judge` falló por proveedor y se declara). Langfuse
  local no estaba levantado (`localhost:3000`), así que el panel es medición local reproducible y
  no consulta agregada; el set de clips propios sigue pendiente de persona (para P1·9 hay ya uno
  sintético).
- [x] **P1·8 · Cobertura del agente y ramas.**
  Test multi-turno guionizado; branch coverage; mantener `docs/qa/coverage_report.md` regenerado
  (actualizado hoy: 545 tests y 76,97 % en CI limpio; `graph.py` **87,6 %** y `api.py` 72,6 %;
  ramas de `graph.py`: 49/74 = 66,2 %, línea+rama **77,6 %**).
  **Salida:** `graph.py` ≥ 70 %, informe al día.
  **Hecho 16/12:** test multi-turno guionizado en `tests/test_race_engineer.py` (segundo turno
  hereda GP y pilotos sin repetirlos; checkpointer SQLite real); paso de CI
  `Cobertura de ramas del agente (P1.8)` con `--cov-branch --cov-fail-under=70` sobre
  `graph.py`; 3 tests para evals y clip sintético; informe regenerado (45 módulos, media 83,9 %;
  **545 tests, 76,97 %** en clon limpio; nuevos módulos `incident_triage/*` 80–100 % y `fts_store` 95 %).
- [x] **P1·9 · Vídeo y expediente publicable.**
  Clip propio en simulador o reconstrucción sintética ya existente; expediente firmado; guion 2–3 min
  con la corrección humana visible.
  **Salida:** vídeo sin copyright + caso reproducible.
  **Hecho 16/12:** `scripts/generar_caso_sintetico.py` crea un clip 100 % sintético (4 s, 640×360,
  Pillow+ffmpeg, sin TV ni logos) en `docs/demo/caso_sintetico/incidente_sintetico.mp4`; el modelo
  de visión no ve el contacto (fotogramas t≤2,11 s; contacto en t=2,4 s) y el pipeline se abstiene
  («No concluyente…»); el comisario corrige a 10 s y firma (`edit`, visible en
  `expediente_firmado.pdf/.md/.json` y `tira.png`). Guion de 2–3 min en `docs/guion_video_demo.md`
  e informe en `docs/hallazgos_caso_sintetico.md`. El montaje locutado de 2–3 min no se ha grabado
  (requiere voz/edición humana); el clip y el caso son reproducibles y redistribuibles (MIT).

### 5.bis · Auditoría competitiva y salto de producto (2026-12-16)

Se auditó el repo competidor `kolyakr/f1-steward` (MIT; FastAPI + Next.js; sin datos de muestra en
git, sin demo desplegada, 1 estrella, 0 topics, 0 homepage) para localizar capacidades que nuestro
portfolio no tenía y mejorarlas en vez de copiarlas:

| Idea del competidor | Nuestra versión mejorada | Archivos / pruebas |
|---|---|---|
| RAG léxico FTS5/BM25 con seeds desde predicados y filtro por año/doc_type | `fts_store.py` stdlib + cobertura mínima de tokens (no cita un artículo que solo comparte una palabra) + endpoint `GET /regulations/search` + seeds desde el triaje; si el corpus no tiene Apéndice L devuelve vacío con nota, no inventa | `src/project1_virtual_steward/fts_store.py`, `tests/test_fts_triage.py` |
| Cinemática/predicados/reglas simbólicas deterministas | Paquete `incident_triage` con procedencia por predicado, reglas versionadas con referencias legibles, `DATA.missing_kinematics → REVIEW`, panel de 3 determinista (2/3, empate/fallo → REVIEW), vecinos por coseno 8-d, `pack_hash` sin `truth` | `src/incident_triage/*`, `tests/test_incident_triage.py` |
| Panel de 3 personas LLM sobre Groq | Mismo concepto sin coste ni red: Strict / LetThemRace / Data deterministas; `llm_voter` opcional inyectable; un voto inválido o una excepción se convierte en REVIEW | `src/incident_triage/panel.py` |
| Ablación de título y scoreboard | `use_title_prior=false` por defecto; benchmark sintético reproducible n=8 con `full` 8/8, `telemetry_only` 5/8, `title_prior` 6/8; se declara que es sintético (no se copian sus 727 packs porque no se publican) | `scripts/qa/evaluar_triage.py`, `docs/triage_eval.md`, `docs/qa/triage_benchmark.json` |
| UI de tablero con votos y galería | Cuarta pestaña `Triage` en el workbench React (mismo pack demo en modo estático y API viva), reglas, votos, citas y seeds; build 545 tests/76.97 % | `frontend/src/components/TriagePanel.tsx`, `frontend/src/demo/triage.json` |
| SEO/README orientado a «F1-Steward» | README con nombre canónico desde la primera línea, badges, tabla comparativa de capacidades, landing `/f1-steward/`, JSON-LD `SoftwareApplication`+`FAQPage`, OG 1200×630, sitemap con demo y landing; temas/descripción/release en GitHub | `frontend/index.html`, `docs/seo_landing.md`, `scripts/qa/generar_og_image.py`, `Portfolio_Nol3` |

**Lo que no se copió:** su Next.js/parquet ni sus packs (no están en el repo); su panel LLM como
camino por defecto (peor coste/reproducibilidad); sus 727 casos reales (no disponibles). La
comparativa de `docs/triage_eval.md` deja claro qué es sintético y qué no.

**SEO:** se optimizan todos los factores controlables (nombre exacto, descripción, topics,
homepage, sitemap, JSON-LD, backlinks propios, demo pública, release). El puesto #1 orgánico en
Google **no se puede garantizar desde el código**; requiere indexación y autoridad, y la solicitud
de indexación en Search Console es un paso humano documentado en `docs/seo_landing.md`.

### P2 — Estacionado a propósito

- [ ] **P2·10 · Decir que no (por ahora).**
  Corpus 45→cientos, Ragas faithfulness, OCR de sincronización, benchmark de modelos de visión,
  streaming token a token, docker compose completo.
  **Salida:** documentado en «trabajo futuro»; no bloquea el portfolio.

---

## 6 · Qué se actualiza o elimina del roadmap técnico

`docs/roadmap.md` se conserva como histórico; esta tabla deja constancia de lo que deja de regir.
Cuando alguien lea los dos, manda este fichero.

| Ítem actual de `docs/roadmap.md` | Decisión | Motivo |
|---|---|---|
| Calendario de 7 semanas y checklists de Fase 0–4 | Archivar como histórico | Ya cumplió su función; ocupa la cabecera y compite con el plan de portfolio |
| Sección «PLAN DE DEMO — F1/FIA» y mapeo con la oferta de QA (Testmo, TestFlight, Firebase) | Eliminar del roadmap principal; mover a nota interna | Está atada a una oferta concreta de QA; el objetivo ahora es Junior AI Engineer (Full-Stack) |
| B-1 «no hay remoto» / P-3 badge bloqueado | Actualizar | El remoto ya existe (privado, 1 commit). El bloqueo real es la visibilidad y comprobar que el CI corre |
| P-1 material publicable y P-2 vídeo de demo | Mantener, con opción sintética por defecto | Siguen siendo el mayor hueco visual; la reconstrucción sintética ya existe y desbloquea sin copyright |
| «No hace falta más producto; hace falta que se vea» | Promover a regla permanente | Es la conclusión correcta de la auditoría y el orden de este roadmap |
| P1 LlamaIndex / comparativa de frameworks | Congelar como apéndice | Es aprendizaje y benchmark; en la puerta del portfolio solo añade superficie |
| Mejoras 3 (corpus), 4 (Ragas), 11 (OCR), 12/13 (benchmark visión) | Bajar a P2 | Alto coste y retorno indirecto; ya hay números suficientes para contar la historia |
| RAGAS faithfulness como métrica principal | Sustituir por verificación por afirmación + set propio | Está declarado no concluyente; no defiende una demo |
| README de 35,7 KB / 599 líneas | Partir en README corto + case study | Un reclutador no lee 599 líneas; el detalle debe estar en docs, no en la puerta |

---

## 7 · Definición de «hecho» del portfolio

- [ ] Repo público (o copia curada) con licencia, asset policy y CI verde.
- [ ] URL de demo que responde en < 2 s con casos precargados.
- [ ] Workbench: preguntar, aprobar y descargar PDF en < 3 min.
- [ ] Cita verificada visible y cita inventada bloqueada en pantalla.
- [ ] HITL: approve/edit/reject con diff de lo que cambió.
- [ ] Case study con diagrama, decisiones, KPIs, límites y aprendizajes.
- [ ] Vídeo 60–90 s con la corrección humana visible.
- [ ] README de la raíz < 5 min de lectura + enlace a todo lo anterior.

**Bottom line.** No toques el orquestador: ya es la historia. Para un puesto Junior AI Engineer
(Full-Stack), lo que falta es una entrada única, una UI que enseñe citas/HITL/firma y un repo público
con CI. Eso sube más el portfolio en dos semanas que añadir casos al corpus o perseguir Ragas.

---

## 8 · Dónde retomar

**Próximo lote recomendado:** P0·1 (repo público + CI comprobado) y, en paralelo, P0·3 → P0·2
(API de producto y workbench). P0·4 y P0·5 son deuda técnica que también se ve en la demo, pero no
bloquean la primera publicación.

**Lo que necesita una persona (no se puede resolver solo):**

1. Decidir la **visibilidad** del repositorio y revisar la **asset policy** (qué clips/PDFs se pueden
   redistribuir; usar reconstrucción sintética o grabación propia en simulador).
2. Cuentas/dominio de **deploy** del frontend y de la API si no se usan las del usuario.
3. Un **clip propio** de incidente (simulador o iRacing/Assetto) para P1·9 y para ampliar el set
   etiquetado; el material actual de retransmisión no es publicable.

**Si se interrumpe aquí:** el estado de partida está en la sección 1; el siguiente paso es P0·1, y la
primera tarea técnica sin esperar a nadie es el gateway de P0·3 (CORS, auth, request-id, `/plots` y
warm-up del RAG) junto al esqueleto de la SPA de P0·2.


---

## 9 · Actualización 2026-12-17 (lo entregado después del plan)

Este bloque resume lo que ya está hecho y remite al roadmap activo; no repetir el trabajo:

- [x] Copia pública **https://github.com/Nol3/F1-Steward** (MIT) con CI verde y snapshot sincronizado.
- [x] Workbench con 4 pestañas, demo pública estática y caso de estudio en
      **https://nol3.vercel.app/f1-steward/caso-estudio/** (`Article` + `FAQPage` +
      `BreadcrumbList`, cifras y límites).
- [x] Triaje determinista, FTS5/BM25, adaptador FastF1 real, contrato de unidades/desconocidos y
      benchmark real n=5 (2/5 honesto, Singapur y Azerbaiyán) documentado en `docs/triage_eval.md` y
      `docs/api_triage.md`.
- [x] 545 tests / 76,97 % de cobertura en clon limpio; `ruff` limpio; CI con frontend.
- [x] Google Search Console: propiedad verificada, sitemap enviado con 4 URLs, home indexada;
      quedan solicitar indexación de landing, demo y caso de estudio (cuota diaria) y publicar
      LinkedIn/dev.to desde `Linkedin_MOMENTO/`.
- [x] Roadmap activo y handoff: **`docs/roadmap_f1_steward.md`** y
      `Portfolio_Nol3/docs/roadmap_nol3_portfolio.md`.
- [x] Artefactos, informes y campaña: `RAG_F1/` y `Linkedin_MOMENTO/`.

**Para retomar:** usar `docs/roadmap_f1_steward.md` §0 y §9; las secciones 1–8 de este documento
son el plan histórico y las decisiones de diseño que siguen vigentes (no reescribir el orquestador).
