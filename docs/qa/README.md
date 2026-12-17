# QA Pack — F1 LLM Lab

A software testing portfolio built on a real system, not a tutorial. Everything here was produced by
testing an actual multi-component application — and every defect in the register is one that really
happened, with its cause and the test that now prevents it.

**Why this exists:** the F1 Junior Software Tester role asks for test design and execution, requirements
traceability, exploratory testing, defect lifecycle management, UAT and accessibility. This folder is
the evidence for each of those, applied to a system with a failure mode that makes the work matter:
**its worst outcome is not a crash, it is a confident wrong answer.**

---

## Contents

| Document | What it is | Read it for |
|---|---|---|
| [`test_plan.md`](test_plan.md) | Test plan: system under test, scope, risk profile, strategy, entry/exit criteria | **Start here.** How the testing was planned and why |
| [`user_journeys.md`](user_journeys.md) | **6 core user journeys** end to end, each with its acceptance criterion and **the silent failure it guards** | Regression testing that protects what a person actually does |
| [`defect_register.md`](defect_register.md) | **43 defects**, all closed, in Jira-style format with root cause and regression test | The defect lifecycle: log, triage, fix, verify, prevent |
| [`traceability_matrix.md`](traceability_matrix.md) | **35 requirements** → acceptance criteria → tests, **including the gaps** | Requirements traceability, and an honest coverage claim |
| [`exploratory_sessions.md`](exploratory_sessions.md) | 5 charter-based exploratory sessions, with what was **disproved** | Where ~40 % of the defects were actually found |
| [`accessibility_review.md`](accessibility_review.md) | WCAG 2.1 review with **measured** contrast ratios | Accessibility testing against a standard |
| [`accesibilidad_documental.md`](accesibilidad_documental.md) | Auditoría automática del PDF del expediente (texto, metadatos, `/Lang`, etiquetado) y límites PDF/UA | Qué se puede medir y qué sigue siendo manual |
| [`load_test.md`](load_test.md) | Prueba de carga reproducible de `POST /incidents/triage` (p50/p95/p99, throughput, errores) | Línea base de latencia, sin disfrazarla de SLA |
| [`api_collection.json`](api_collection.json) | Postman collection: 8 requests, contract + negative + state-transition | API testing, ready to import and run |
| [`coverage_report.md`](coverage_report.md) | **76.97 %** measured coverage, per module, with the gaps named | Why the lowest module is not the riskiest one |
| [`numeros.json`](numeros.json) + [`../../scripts/qa/verificar_numeros.py`](../../scripts/qa/verificar_numeros.py) | The measured numbers, and a checker that **fails CI** when a document asserts a number the project does not have | How a claim in a document stays true |

---

## The system under test

Three components, tested as one product:

| Component | What it does | Failure mode that matters |
|---|---|---|
| **Virtual Steward** | RAG over 45 FIA regulation PDFs and real stewards' decisions, with citation verification | Citing an article that does not exist |
| **Race Engineer** | LangGraph agent over FastF1 telemetry, with human-in-the-loop approval | Acting on telemetry it misread |
| **Forensic Steward** | Turns a short incident video into a report with evidence and a proposed verdict | **Declaring an incident that did not happen** |

---

## The numbers

| | |
|---|---|
| Test cases | **545**, all passing |
| Smoke suite | **30 cases in ~4 s** — the gate before a release |
| Defects | **43 raised, 43 closed, 0 open** |
| Defect types | Logic, validation, data, usability, measurement, performance, integration |
| Exploratory sessions | 5 charters, ~40 % of defects |
| API coverage | API + gateway: contract, CORS/auth/rate-limit, errores sanitizados, HITL y triaje determinista |
| Accessibility | 4 automated WCAG checks |
| Code coverage | **76.97 %** measured · threshold 70 % declared · reproducible with one command |
| CI | GitHub Actions: `ruff` + suite con cobertura + cobertura de ramas de `graph.py` + verificador de números + job `frontend` (`npm ci && npm run build`) |

---

## How to run it

```bash
# The full suite
uv run pytest

# The smoke suite — the gate before calling anything "released"
uv run pytest tests/test_smoke.py -q

# Lint (kept at zero findings)
uv run ruff check src scripts tests
```

**The API collection** needs the API running:

```bash
uv run python -m uvicorn src.project2_race_engineer.api:app --port 8077
```

Then import `api_collection.json` into Postman and run the folder. **Run it in order** — the chat
request captures the `trace_id` that the feedback request consumes, and that ordering is deliberate:
feedback without a trace is useless.

---

## What makes this a QA portfolio rather than a project README

**1. The defects are real, and they are the interesting kind.** Not "the button is the wrong colour".
The register contains a model that invented a multi-car accident, a report that accused a driver of
the collision it had just said did not happen, a check that reported "valid" while citing the wrong
article, and a cache that turned a transient failure into a permanent one.

**2. Every high-severity defect has a test that would catch it again.** The smoke suite references
defect IDs. Coverage here is measured against **history**, not against imagination — a suite that
does not protect the failures that already happened is decoration.

**3. The register records a mistake of its own.** BUG-014 originally described correct behaviour as a
defect. That correction is kept in the entry, because a defect register that has never been wrong is a
register nobody is reading carefully.

**4. The gaps are declared.** Accessibility automation was a gap; it was then closed. Load testing
now has a reproducible local harness (`scripts/qa/carga_api.py`, baseline in `load_test.md`) and the
PDF has a partial automated audit (`revisar_pdf_accesible.py`, `accesibilidad_documental.md`); they
are still manual QA tools outside CI, and tagged PDF/PDF-UA remains an open gap — not quietly dropped.

**5. The testing changed the product.** The safeguard against fabricated observations, the separate
"signs without contact" field, the negation filter, the frame-window anchoring and the removal of the
fallback model all exist *because* of testing. That is the difference between testing a product and
performing tests on one.

---

## What this pack does not claim

- **It is not a substitute for a test management tool.** Test cases live in the code and in this
  register, not in Testmo. The tooling would change; the practice is the same.
- **CI cubre backend y build del frontend.** El workflow ejecuta `ruff`, la suite con cobertura,
  la cobertura de ramas de `graph.py`, el verificador de números y un job `frontend` con
  `npm ci && npm run build`. Siguen fuera de CI las pruebas de carga y la revisión de accesibilidad a
  nivel de documento; el smoke suite de 30 casos es la puerta rápida antes de publicar.
- **No load or concurrency testing.** There is no production traffic model to test against; testing a
  fiction would produce fictional confidence.
- **No mobile or Connected TV testing.** This system has no such clients. Listed in the traceability
  matrix so the omission is explicit.
