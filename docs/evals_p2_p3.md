# Evals de P2 y P3 + coste/latencia por rol (P1.7)

Fecha: 2026-12-16. Reproducible con:

```bash
uv run python scripts/qa/evaluar_p2_p3.py                 # offline (router heurístico + P2 guionizado)
uv run python scripts/qa/evaluar_p2_p3.py --live-router   # mide además el router LLM real
uv run python scripts/qa/medir_roles.py --n 1             # panel de coste/latencia por rol
```

Salida JSON: `docs/qa/evals_p2_p3.json` (y `docs/qa/costes_roles.json`).

## 1. Router — accuracy con n = 12

Set etiquetado de 12 preguntas (3 por intención: telemetry / regulations / strategy / chat):

| Router | Aciertos | n | Accuracy | Nota |
|---|---|---|---|---|
| Heurístico (respaldo determinista) | 11 | 12 | **92 %** | sin red ni tokens; se usa si el LLM falla |
| LLM real (`gpt-6-luna`) | 12 | 12 | **100 %** | 0 errores; coste ~$0,00004 por las 12 llamadas |

El router LLM se midió una vez el 2026-12-16 con `--live-router`; el set no cambia y cualquier
persona con claves puede repetirlo. El fallback heurístico falla en una pregunta de estrategia:
es el precio de no depender de la red.

## 2. P2 — conversaciones guionizadas (n = 6)

Grafo real (`build_graph`), checkpointer SQLite real, router heurístico de respaldo y LLM/ToolNode
**simulados** con un guion fijo (sin red, sin coste). Cada escenario comprueba intención, camino
de tools, HITL y memoria:

| Escenario | Intención | Tool | HITL | Memoria | Éxito |
|---|---|---|---|---|---|
| telemetry_tool | telemetry | sí | — | — | ✅ |
| chat_sin_datos | chat | no | — | — | ✅ |
| regulations_cita | regulations | no | — | — | ✅ (cita B1.6.3) |
| strategy_hitl_approve | strategy | — | approve | — | ✅ |
| strategy_hitl_reject | strategy | — | reject | — | ✅ |
| multiturno_memoria | telemetry | sí | — | ✅ | ✅ |

**Resultado: 6/6 (100 %), n = 6.** Mide que el cableado del grafo (rutas, tools, HITL y memoria
entre turnos) hace lo que promete; **no** mide la calidad del LLM, que se mide en los puntos 1 y 3.

## 3. P3 — evaluación forense (n = 9, snapshot)

Fuente: `docs/qa/evaluacion_steward_n9.json` (resultado medido con los clips locales; los clips no
se distribuyen). Se resume sin recomputar:

| Dimensión | Resultado | n |
|---|---|---|
| Detección (incluye indicios) | **8/9 (89 %)** | 9 |
| Detección estricta (solo contacto afirmado) | **1/9 (11 %)** | 9 |
| Categoría | **1/4 (25 %)** | 4 |
| Cobertura de coches | **10,4 %** | 8 |
| «No concluyente» bien usado | 1 caso | 9 |

Límites: n = 9, un caso etiquetado como no incide sale `no_concluyente` (el control negativo
falla) y la categoría solo es evaluable en 4 casos. No se evalúa la sanción: el sistema devuelve
reparto de precedentes, no una predicción.

## 4. Coste y latencia por rol (medido con llamadas reales)

Medido con `scripts/qa/medir_roles.py --n 1` (una llamada mínima por rol, prompt de 14 tokens in /
5 out; `gpt-6-luna`; n = 1, no es una distribución). Visión: resumen de 3 expedientes locales
guardados (no se llamó a visión en este panel).

| Rol | Modelo | n | Errores | Latencia media | Coste medio | Nota |
|---|---|---|---|---|---|---|
| `rag_answer` | gpt-6-luna | 1 | 0 | 1 137 ms | $0,0000039 | — |
| `router` | gpt-6-luna | 1 | 0 | 888 ms | $0,0000039 | — |
| `translation` | gpt-6-luna | 1 | 0 | 692 ms | $0,0000039 | — |
| `agent` | gpt-6-luna | 1 | 0 | 1 100 ms | $0,0000094 | — |
| `judge` | deepseek-v4-flash | 0 | 1 | — | — | **error del proveedor**: modelo no incluido en OpenCode Go |
| `vision` | varios locales | 3 | 0 | 168 180 ms | $0,0039 | expedientes locales; incluye reintentos internos |

**Honestidad:** el panel de Langfuse no está disponible en esta máquina (`LANGFUSE_HOST` apunta a
`localhost:3000` y no hay servidor). Por eso se publica esta medición local reproducible; el
`judge` falló por configuración del proveedor y no se inventa su número. Para un panel agregado
desde Langfuse basta consultar sus trazas cuando el servidor esté levantado; el script deja el
formato de snapshot listo para sustituirlo.
