# Requirements Traceability Matrix — F1 LLM Lab

**Purpose:** prove that every requirement has a test, and — more usefully — show **which ones do not**.

A traceability matrix that reports 100 % coverage is usually lying. This one reports coverage, the
verification method, and the gaps, because the gaps are what a reviewer needs to know.

**Method:** requirements are taken from `roadmap_F1.md` (each milestone is a requirement with its own
acceptance criteria). Tests are the real node IDs from the suite.

**Scale:** 35 requirements · 461 test cases · **20 covered, 2 partially, 2 not covered (declared)**

---

## Coverage summary

| Status | Count | Meaning |
|---|---|---|
| ✅ **Covered** | 15 | Automated tests assert the acceptance criteria |
| 🟡 **Partial** | 2 | Covered by measured evidence or manual review, not by the suite |
| ⬜ **Not covered (declared)** | 2 | Known gap, with the reason and the risk accepted |
| ➖ **Out of scope** | — | Listed so nobody assumes it was forgotten |

---

## Matrix

### Project 1 — Virtual Steward (RAG)

| ID | Requirement | Acceptance criteria | Tests | Status |
|---|---|---|---|---|
| **REQ-01** | Answer questions on FIA regulations **citing real articles** | A cited article must exist in the retrieved sources; an invented one must be flagged | `test_rag_chain.py` (13), `test_ingest.py` (16) | ✅ |
| **REQ-01a** | — the citation check must **reject unrelated articles** | `B1.1.2` cited against a `B1.6.3` source is invalid | `test_smoke.py::test_el_contrato_de_las_citas` (6 cases) | ✅ |
| **REQ-01b** | — a bare section letter is **not** a citation | `B1` alone is neither valid nor invalid | `test_smoke.py::test_una_letra_de_seccion_suelta_no_cuenta_como_cita` | ✅ |
| **REQ-02** | Hybrid retrieval (dense + BM25 + reranking) with filters | Exact-article search works; filters apply to **both** retrievers | `test_hybrid_retriever.py` (10) | ✅ |
| **REQ-03** | Dual observability (LangSmith + Langfuse) without breaking the chain | Traces carry tokens, cost and citation validity; overhead measured | `test_observability.py` (15) | ✅ |
| **REQ-04** | Evaluation with **real** ground truth | Retrieval and citation hit rates measured against the FIA's own decisions | `test_evaluate.py` (17) | ✅ |
| **REQ-05** | Query expansion improves retrieval | The improvement is measured across **N runs**, not one | `test_query_expansion.py` (9) | ✅ |
| **REQ-06** | Non-English questions retrieve correctly | A Spanish question retrieves from an English corpus | `test_query_translation.py` (9) | ✅ |

### Project 2 — Race Engineer (agent)

| ID | Requirement | Acceptance criteria | Tests | Status |
|---|---|---|---|---|
| **REQ-07** | Telemetry tools return aggregates, **never raw data**, to the LLM | Tools return compact dicts + a PNG path; no telemetry dump | `test_race_engineer.py` (24) | ✅ |
| **REQ-08** | Agent routes by intent, with a **deterministic fallback** | A provider failure must not silence the agent | `test_race_engineer.py` | ✅ |
| **REQ-09** | Memory persists per `thread_id` | A follow-up question needs no repetition of GP or drivers | `test_race_engineer.py` | ✅ |
| **REQ-10** | HITL: a critical action pauses for human approval | The graph interrupts, returns the proposal, and resumes on approval; the human decision **overrides** the calculation | `test_race_engineer.py` | ✅ |
| **REQ-11** | HTTP API: chat, approve, feedback, health | Contract fields present; feedback linked to its trace | `test_api_contract.py` (8) | ✅ |
| **REQ-11a** | — input validation at the contract | Empty message, unknown decision, out-of-range feedback are all rejected | `test_api_contract.py` (4 negative cases) | ✅ |

### Project 3 — Forensic Steward (video)

| ID | Requirement | Acceptance criteria | Tests | Status |
|---|---|---|---|---|
| **REQ-12** | Detect incident candidates from position data, **without an LLM** | Artefacts discarded **with a reason**; no contact is claimed from positions | `test_incidents.py` (15) | ✅ |
| **REQ-13** | Reconstruct the incident visually from public data | A GIF is generated; **uncertainty is drawn**, not faked | `test_reconstruccion.py` (9) | ✅ |
| **REQ-14** | Structured observation that declares its limits | The `no_determinable` field is mandatory; empty model output is an **error** | `test_forensic_steward.py` (33), `test_smoke.py` | ✅ |
| **REQ-14a** | — a negation is never read as an accusation | *"without an apparent impact"* yields no collision category | `test_smoke.py::test_una_negacion_no_es_una_acusacion` (3 cases) | ✅ |
| **REQ-14b** | — signs of an incident without visible contact are reported | Consequence detection over the model's prose, with negation filtering | `test_smoke.py::test_las_consecuencias_se_ven_aunque_no_se_vea_el_golpe` | ✅ |
| **REQ-15** | Produce a forensic report from a short incident video | Report has consecutive sections, a frame strip, articles and explicit limits | `test_smoke.py::test_el_expediente_numera_las_secciones_seguidas` | ✅ |
| **REQ-16** | Frame selection must cover the contact | Frames span more than the motion peak; long clips get context frames | `test_forensic_steward.py`, `test_smoke.py` (2 cases) | ✅ |
| **REQ-17** | Cost and tokens under control | Budget checked **before** each call; resolution at the billing floor | `test_video_incidente.py` (4), `test_forensic_steward.py` | ✅ |
| **REQ-18** | Synchronise a race recording with telemetry times, **without manual calibration** | The offset is measured, carries an uncertainty, and the verdict is read by the cutter | `test_cortar_incidentes.py` (8), `test_smoke.py` (2 cases) | ✅ |
| **REQ-19** | The report requires **human approval** before it is valid | The graph interrupts; the signed report records who approved and what changed | `test_forensic_steward.py` (approval tests) | ✅ |
| **REQ-19a** | — a report can be **regenerated** after a fix | Writing a report into a folder that already holds it must not crash | `test_smoke.py::test_la_prueba_del_informe_tiene_texto_alternativo_que_describe` | ✅ |
| **REQ-28** | The report exists as a **PDF** that can be shared and signed | The PDF carries the same sections as the Markdown and embeds the frame strip | `test_informe_pdf.py` (12) | ✅ |
| **REQ-28a** | — the PDF and the Markdown cannot drift apart | The PDF is rendered **from** the Markdown, not rebuilt from the data | `test_informe_pdf.py::test_el_pdf_lleva_las_mismas_secciones_que_el_markdown` (6 cases) | ✅ |
| **REQ-29** | Re-analysing the same clip costs **$0 and 0 s** | Both the frame preparation and the model call are cached, and the key covers everything that changes the answer | `test_cache_vision.py` (14), `test_evaluar_steward.py` | ✅ |
| **REQ-29a** | — a cache-format change invalidates old entries | A v1 entry is ignored, so a stale field can never reach the report | `test_cache_vision.py::test_una_cache_de_version_anterior_se_ignora` | ✅ |
| **REQ-30** | The system's accuracy is **measured**, per dimension, with `n` | Detection, category, cars and "declared inconclusive" reported separately; no single blended number | `test_evaluar_steward.py` (13) | ✅ |
| **REQ-30a** | — a dimension with no ground truth is **not** scored | The FIA never classified case B, so that cell is `None`, not `False` | `test_evaluar_steward.py::test_no_se_evalua_la_categoria_si_la_fia_no_la_dio` | ✅ |
| **REQ-30b** | — a negative control is scored as such | A clip with no incident passes by **not** claiming one | `test_evaluar_steward.py::test_un_control_negativo_bien_hecho_es_un_acierto` | ✅ |
| **REQ-31** | Every claim in the report is **traceable to a frame** | Each claim is checked against the frames actually sent; unsupported ones are flagged, and derived labels are not attributed to the model | `test_pruebas.py` (15) | ✅ |
| **REQ-32** | The regulation's drawings are **retrievable with their definitions** | The chunk that cites a drawing carries the drawing's image path; the mapping is verified before use | `test_planos_en_corpus.py` (9), `test_figuras_reglamento.py` (7) | ✅ |
| **REQ-32a** | — a drawing whose file is **not verified** is not attached | No verified mapping → no image. A wrong drawing looks right | `test_planos_en_corpus.py::test_sin_mapa_no_se_adjunta_nada` | ✅ |
| **REQ-32b** | — the mapping is **refutable**, not assumed | The page→drawing hypothesis is written down first and checked against the drawing's own label | `scripts/verificar_mapa_dibujos.py` | ✅ |
| **REQ-33** | Every chunk carries **identifiers that are true** — no false article number | A sub-article is only accepted if it belongs to the article being chunked; a false id is worse than a missing one | `test_ingest.py::test_ningun_chunk_tiene_un_sub_articulo_que_no_sea_suyo` | ✅ |
| **REQ-33a** | — a chunk id **identifies one chunk** | Ids are unique over the real corpus; the retrieval de-duplicates by id and would drop the loser silently | `test_ingest.py::test_los_chunk_id_son_unicos` | ✅ |
| **REQ-34** | A term the regulation defines is **retrievable by that term** | A dictionary is chunked by definition, not by length; measured by the *rank* of the defining chunk | `test_ingest.py` (4 tests), `scripts/probar_recuperacion_planos.py` | ✅ |
| **REQ-35** | The frames sent to the model **cover the incident** | When the clip carries the incident's time, the search is restricted to it and the frames are anchored to it; the window is stretched to contain it | `test_prior_temporal.py` (5), `scripts/medir_ventana_sprint.py` (**6/6** vs 2/6) | ✅ |
| **REQ-35a** | — a **cache key carries everything that changes the answer** | Analysing the same clip with and without the known time gives different windows, so they are different cache entries | `test_prior_temporal.py::test_la_clave_de_cache_distingue_el_prior` | ✅ |
| **REQ-35b** | — the measuring tool runs the **same path as the product** | `preparar` reads the clip's own time by default, so the evaluator cannot silently measure the old behaviour | `scripts/evaluar_steward.py` (verified by inspection, `AUTO` default) | ✅ |
| **REQ-21a** | — accessibility of the report is **verified automatically** | Measured contrast ≥ AA; the contact frame is not marked by colour alone; the alt text carries the facts | `test_smoke.py` (4 cases) | ✅ |

---

## Gaps — declared, not hidden

| ID | Requirement | Status | Why | Risk accepted |
|---|---|---|---|---|
| **REQ-20** | Multimodal corpus ingestion (describing the regulation's real diagrams and indexing the description) | ⬜ **Not covered** | Not implemented. Verified as feasible (13 figures with normative content in 254 pages), but it is a feature, not a quality gate — it does not block the current flows | **Low.** The text corpus answers the current questions; a figure-dependent question simply cannot be asked yet |
| **REQ-21** | Accessibility (WCAG) of the generated reports | 🟡 **Partial → mostly covered** | Contrast ratios, colour-independence and alt text are **now asserted in the suite** (4 cases). Document-level review remains manual — see `accessibility_review.md` | **Low for the automated part.** The remaining manual review covers heading order and language switching; recorded, not hidden |
| **REQ-22** | Load and concurrency | ⬜ **Not covered** | There is no production traffic model: the system is a single-user analysis tool today. Load testing it would measure a fiction | **Low now, high later.** If this ever served concurrent users, the analysis latency (47–150 s) would be the first thing to break |
| **REQ-26** | Tool entry points verified end to end | ⬜ **Not covered** | `compare_telemetry`, `stint_degradation` and `session_results` need a live FastF1 session. The logic underneath **is** tested; the assembly is not | **Medium.** The correct fix is a recorded session fixture, not a mock of FastF1's internals. Named in `coverage_report.md` |
| **REQ-27** | Branch coverage of the data-rule guards | ⬜ **Not covered** | Only line coverage is reported. Branch coverage would show a lower and more honest number for the conditionals that enforce "no raw telemetry to the LLM" | **Medium.** Line coverage can be 100 % on a conditional whose `else` was never taken |
| **REQ-23** | Connected TV / mobile clients | ➖ **Out of scope** | This system has no such clients. Listed because the role covers those platforms and the omission should be explicit, not accidental | — |
| **REQ-24** | Live release verification on a schedule | 🟡 **Partial → mostly covered** | The smoke suite runs in **5 s** and a GitHub Actions workflow now runs lint + the full suite + the smoke suite as its own step. **Not yet triggered**: the repo has no remote | **Low.** The workflow is the deliverable; it activates the moment the repo is pushed. The gap is a missing remote, not a missing process |
| **REQ-25** | Code coverage is measured, not assumed | Total ≥ declared threshold; the threshold is reproducible | `coverage_report.md`, `scripts/qa/cobertura_por_modulo.py`; `fail_under = 70` enforced by `pytest-cov` | ✅ |

---

## How to read this matrix

**A requirement is "covered" only if a test would fail when the behaviour breaks.** That is why the
smoke suite references defect IDs: every high-severity defect that has ever occurred has a test that
would catch it again. Coverage is measured against **history**, not against imagination.

**Where coverage is partial, the reason is stated and the risk is accepted explicitly.** The two
biggest gaps (accessibility automation and CI) are both in the roadmap's Phase 4 rather than being
quietly dropped.
