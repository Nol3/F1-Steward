# Code Coverage Report — F1 LLM Lab

**Measured:** 2026-12-16 · **Tool:** `pytest-cov` · **Threshold declared:** 70 % (CI fails below it)
**Reproduce with:** `uv run python scripts/qa/cobertura_por_modulo.py`

> Medido en CI limpio (sin PDFs de la FIA, índice Qdrant ni caché FastF1 locales): 545 tests y
> 76,97 %. En la máquina con esos recursos locales el mismo código mide más tests y mayor cobertura; los
> números publicados aquí son los reproducibles por cualquiera que clone el repo.

| | |
|---|---|
| **Total coverage** | **76.97 %** (5948 statements, 1370 not covered) |
| **Simple mean across 45 modules** | 83.9 % |
| **Test cases** | **545**, all passing |
| **Modules at 100 %** | `api_gateway/errors.py`, `incident_triage/triage.py`, `aprobacion.py`, `cache_vision.py` |
| **Nuevo** | `triage.py` 100 % · `fts_store.py` 95.0 % · `triage` API 89.4 % · `rules.py` 80.0 % · `panel.py` 89.9 % · `kinematics.py` 87.8 % · `fastf1_pack.py` 77.8 % · `grafo.py` 93.2 % · `graph.py` 87.6 % |

---

## Coverage by module

| Cobertura | Modulo | Sentencias | Sin cubrir |
|---|---|---|---|
| 🔴 **35.9%** | `src/project1_virtual_steward/hybrid_retriever.py` | 259 | 166 |
| 🔴 **44.2%** | `src/project1_virtual_steward/evaluate.py` | 274 | 153 |
| 🔴 **50.5%** | `src/project1_virtual_steward/ingest.py` | 299 | 148 |
| 🔴 **53.5%** | `src/project2_race_engineer/telemetry.py` | 271 | 126 |
| 🔴 **58.2%** | `src/project1_virtual_steward/rag_chain.py` | 170 | 71 |
| 🔴 **59.4%** | `src/project2_race_engineer/tools.py` | 64 | 26 |
| 🟡 **67.3%** | `src/api_gateway/incidents.py` | 382 | 125 |
| 🟡 **72.2%** | `src/project1_virtual_steward/observability.py` | 151 | 42 |
| 🟡 **72.6%** | `src/project2_race_engineer/api.py` | 168 | 46 |
| 🟡 **74.4%** | `src/project3_forensic_steward/case_file.py` | 305 | 78 |
| 🟡 **77.8%** | `src/incident_triage/fastf1_pack.py` | 90 | 20 |
| 🟢 **80.0%** | `src/incident_triage/rules.py` | 100 | 20 |
| 🟢 **81.3%** | `src/project3_forensic_steward/vision.py` | 225 | 42 |
| 🟢 **83.1%** | `src/project3_forensic_steward/incidents.py` | 266 | 45 |
| 🟢 **83.4%** | `src/project3_forensic_steward/frames.py` | 223 | 37 |
| 🟢 **86.8%** | `src/api_gateway/regulations.py` | 91 | 12 |
| 🟢 **87.2%** | `src/common/budget.py` | 78 | 10 |
| 🟢 **87.6%** | `src/project2_race_engineer/graph.py` | 234 | 29 |
| 🟢 **87.8%** | `src/incident_triage/kinematics.py` | 180 | 22 |
| 🟢 **88.2%** | `src/project3_forensic_steward/taxonomy.py` | 136 | 16 |
| 🟢 **88.5%** | `src/common/llm.py` | 156 | 18 |
| 🟢 **88.6%** | `src/api_gateway/settings.py` | 35 | 4 |
| 🟢 **88.9%** | `src/project1_virtual_steward/ragas_compat.py` | 18 | 2 |
| 🟢 **89.0%** | `src/incident_triage/predicates.py` | 155 | 17 |
| 🟢 **89.4%** | `src/api_gateway/triage.py` | 85 | 9 |
| 🟢 **89.9%** | `src/incident_triage/panel.py` | 148 | 15 |
| 🟢 **91.7%** | `src/project2_race_engineer/citations.py` | 60 | 5 |
| 🟢 **91.7%** | `src/project2_race_engineer/config.py` | 24 | 2 |
| 🟢 **92.0%** | `src/api_gateway/gateway.py` | 25 | 2 |
| 🟢 **92.4%** | `src/project2_race_engineer/strategy.py` | 79 | 6 |
| 🟢 **93.0%** | `src/project1_virtual_steward/query_expansion.py` | 71 | 5 |
| 🟢 **93.1%** | `src/project3_forensic_steward/reconstruccion.py` | 145 | 10 |
| 🟢 **93.2%** | `src/project3_forensic_steward/grafo.py` | 190 | 13 |
| 🟢 **94.0%** | `src/project1_llamaindex/retriever.py` | 83 | 5 |
| 🟢 **94.4%** | `src/api_gateway/plots.py` | 18 | 1 |
| 🟢 **95.0%** | `src/project1_virtual_steward/fts_store.py` | 202 | 10 |
| 🟢 **95.1%** | `src/incident_triage/similar.py` | 41 | 2 |
| 🟢 **95.3%** | `src/project3_forensic_steward/informe_pdf.py` | 107 | 5 |
| 🟢 **95.6%** | `src/project1_virtual_steward/query_translation.py` | 45 | 2 |
| 🟢 **96.6%** | `src/project3_forensic_steward/pruebas.py` | 58 | 2 |
| 🟢 **98.5%** | `src/api_gateway/middleware.py` | 65 | 1 |
| 🟢 **100.0%** | `src/api_gateway/errors.py` | 18 | 0 |
| 🟢 **100.0%** | `src/incident_triage/triage.py` | 33 | 0 |
| 🟢 **100.0%** | `src/project3_forensic_steward/aprobacion.py` | 70 | 0 |
| 🟢 **100.0%** | `src/project3_forensic_steward/cache_vision.py` | 26 | 0 |

---

## The number that matters is not the total

**A single coverage percentage hides the only question worth asking: which module is low, and is
that low module holding something that matters?**

### That question was asked, and the debt was paid

This report previously flagged `telemetry.py` at **38 %** — the lowest module in the project, and the
one enforcing its central architectural rule: *raw telemetry never enters the LLM's context.* The
investigation at the time found the uncovered code was **the FastF1 boundary, not the logic**: the
pure functions that implement the rule (`aggregate_telemetry`, `segment_deltas`) were already tested.

**That was a correct reading of the risk, and it was also a debt.** It is now paid:

| | Before | After |
|---|---|---|
| `telemetry.py` | **38 %** | **90.4 %** |
| Total coverage | 73.71 % | **78.18 %** |
| Test cases | 331 | **399** |

The fix was the one named here as correct at the time — **not** mocks of FastF1's internals, but a
**real recorded session** (`tests/test_telemetry_sesion.py`, 13 tests, loading Monza 2024 from the
FastF1 cache in 4.7 s, no network). The tests **skip rather than fail** when the cache is absent: it
is 196 MB and not versioned, and a test that fails for a data file that cannot be committed ends up
disabled — and a disabled test protects nothing.

> **And it paid for itself immediately.** Those tests found **BUG-038**: three of the four telemetry
> tools silently analysed a *different race* than the one requested (`Spa` → Spanish Grand Prix). The
> module with the lowest coverage turned out to hold a live High-severity defect. **Coverage numbers
> do not find bugs; reading what the code returns does — but the number is what said where to look.**

### What remains low, and why

The same pattern repeats in the other red modules: `evaluate.py` (44 %) needs a live judge model,
`rag_chain.py` (58 %) and `graph.py` (64 %) need a provider, `api.py` (57 %) needs a running graph.
`graph.py` is the one critical module still under 70 % — the agent's routing is tested, its
interrupt/resume paths are only partly, and the fix there is a **scripted multi-turn conversation**,
not a mock.

---

## Branch coverage (P1.8)

`graph.py` (el agente P2), medido con `--cov-branch`:

| Métrica | Resultado |
|---|---|
| Líneas | 190 / 234 (81,2 %) |
| Ramas | 49 / 74 (66,2 %) |
| Línea + rama (umbral 70 %) | **77,6 %** |
| Reproducir | `uv run pytest tests/test_race_engineer.py tests/test_graph_limits.py tests/test_api_contract.py tests/test_smoke.py -q --cov=src.project2_race_engineer.graph --cov-branch --cov-fail-under=70` |

El test multi-turno guionizado (`tests/test_race_engineer.py`) añade la memoria entre turnos; el
paso de CI `Cobertura de ramas del agente (P1.8)` falla si `graph.py` baja del 70 % línea+rama.

## Why the threshold is 70 % and not 72 %

The measured value is 74.33 %. The threshold is set at **70**, deliberately below it.

**A threshold pinned to the current value turns any refactor into a CI failure**, and a CI that fails
for a reason nobody believes gets disabled — after which there is no threshold at all. The purpose of
`fail_under` here is to catch a **real drop**, not to chase a round number.

---

## The real gaps, named

| Gap | Risk | Why it is accepted for now |
|---|---|---|
| ~~Tool entry points not tested end to end~~ | — | ✅ **Closed.** `test_telemetry_sesion.py` tests all four against a real cached session — and found BUG-038 |
| **`api.py` handlers below the validation layer** | **Low–Medium.** Contract and validation are tested; the request-to-graph path is not | Covered by the Postman collection, which needs a running server — so it is manual, not automatic |
| **`graph.py` at 64 %** | **Medium.** The agent's routing is tested, but its interrupt/resume paths are only partly | HITL is tested where it matters (approval overrides the calculation); the remaining branches need a scripted multi-turn conversation |
| **No branch coverage** | — | Line coverage is what is reported. Branch coverage would show a lower, more honest number for the conditionals that guard the data rule |

**None of these are hidden.** They are the reason the traceability matrix reports two requirements as
partially covered rather than claiming full coverage.

---

## What this report demonstrates

1. **Coverage was measured, not claimed.** The number is 72.38 %, reproducible with one command.
2. **The low module was investigated instead of explained away.** "38 %" would have been an alarming
   headline; reading the missing lines showed the boundary, not the logic.
3. **The threshold is declared and deliberately slack** — the difference between a gate that works and
   a gate that gets switched off.
4. **The gaps are specific and actionable** (a recorded FastF1 session fixture, a scripted multi-turn
   conversation) rather than "improve coverage".
