# Test Plan — F1 LLM Lab

**Document owner:** Alejandro
**Version:** 1.0
**Status:** Living document (updated as the system evolves)
**Last review:** 2026-10-11

> **Note on language.** The project's internal documentation is in Spanish. This QA pack is in
> English on purpose: it is a portfolio artefact aimed at an English-speaking employer, and a defect
> register nobody can read is not a defect register.

---

## 1. Purpose

This plan describes how quality is assured across **F1 LLM Lab**, a system that answers questions on
FIA regulations (RAG), analyses race telemetry with an LLM agent, and produces a **forensic report
from a short incident video**.

The plan exists because the system has an unusual risk profile: **its most dangerous failure mode is
not a crash, it is a confident wrong answer.** A RAG system that cites a non-existent article, or a
vision model that describes a crash that never happened, produces output that *looks* correct. This
shapes every decision below.

## 2. System under test

| Component | What it is | Language / stack |
|---|---|---|
| **P1 — Virtual Steward** | Hybrid RAG over 45 FIA Stewards' Decisions + regulation PDFs, with verified citations | Python, Qdrant + BM25 + FlashRank, LangChain |
| **P2 — Race Engineer** | LangGraph agent: FastF1 telemetry tools, pit strategy, HITL approval, memory | Python, LangGraph, FastAPI, SQLite |
| **P3 — Forensic Steward** | Video incident → structured observation → category → regulation articles → report | Python, ffmpeg, vision LLM |
| **API** | `POST /chat`, `POST /approve`, `POST /feedback`, `GET /health` | FastAPI |
| **Observability** | Traces, tokens, cost, latency per role | LangSmith + Langfuse (self-hosted) |

**Interfaces under test:** Python library API, HTTP API, CLI scripts, generated artefacts
(markdown reports, PNG charts, GIFs).

## 3. Test objectives

1. Verify the system **does not fabricate**: citations, identities, incidents, or sanctions.
2. Verify it **declares what it cannot determine** instead of guessing.
3. Verify deterministic components (taxonomy, strategy, detectors) are correct and stable.
4. Verify the system **degrades honestly**: a failure is reported as a failure, never as an empty
   result.
5. Verify cost and latency stay within measured bounds (they are product requirements here, because
   the analysis is billed per token).

## 4. Scope

**In scope**
- Retrieval accuracy and citation validity (P1)
- Tool correctness, agent routing, memory, HITL interrupt/resume (P2)
- Frame selection, observation schema, taxonomy, report generation (P3)
- HTTP contract, error handling, feedback linkage
- Cost/latency regression

**Out of scope**
- The FIA PDFs themselves (external source, verified by hash)
- FastF1's upstream data quality (third-party; failures are handled, not tested)
- Load/scale testing beyond single-user concurrency (no production traffic model yet)
- Connected TV, mobile apps (not applicable — this system has no such clients)

## 5. Test approach

### 5.1 Test levels

| Level | What it covers | Where it lives | Count |
|---|---|---|---|
| **Unit** | Pure functions: taxonomy, citation matching, frame selection, strategy maths | `tests/test_*.py` | ~180 |
| **Integration** | Retriever + chain, agent + tools, pipeline + RAG, API + graph | same suite, with fakes | ~50 |
| **System** | End-to-end runs against real data (a real race session, a real clip) | `scripts/`, run manually | 6 flows |
| **Acceptance** | Does the forensic report hold up against the FIA's real decision? | `docs/qa/` evidence | 3 cases |

### 5.2 Test types

| Type | How it is applied here |
|---|---|
| **Functional** | Every tool and endpoint has behaviour tests with expected outputs |
| **Regression** | Every defect found gets a test that fails before the fix and passes after |
| **Smoke** | A fast subset (~30 s) that must pass before calling anything "released" |
| **Exploratory** | Time-boxed sessions on the AI components, where requirements are unknown |
| **Negative** | Wrong inputs, missing keys, malformed JSON, unknown drivers, absent graphics |
| **Performance** | Latency and token cost measured per role, with a regression test |
| **API** | Contract tests + a Postman collection for manual exploration |
| **Accessibility** | WCAG 2.1 principles applied to the generated reports |

### 5.3 Test design techniques — with the real defect each one caught

This is not a list of techniques from a book: each row is a technique that **found a real bug here**.

| Technique | Applied to | Defect it caught |
|---|---|---|
| **Boundary value analysis** | Frame extraction window vs video duration | The window asked for frame `t=10.21 s` in a `9.59 s` video → `ffmpeg` failed. The boundary was never tested |
| **Boundary value analysis** | Citation matching `B1.6.3a` vs `B1.6.3` | Prefix comparison made two different articles match. Fixed by comparing hierarchical components |
| **Equivalence partitioning** | Corpus numbering schemes | 2025 decisions cite `33.3`; 2026 decisions cite `B1.6.3a`. Treating them as one class made the RAG answer with the wrong article half the time |
| **Decision table** | Incident classification | The classifier read *"without an apparent impact"* and produced "Causing a collision" — a negation read as an accusation |
| **State transition testing** | HITL interrupt/resume | Verifying that an approved proposal is superseded by the human decision (`human_override`) |
| **Error guessing** | LLM output parsing | Models return JSON inside markdown fences, with trailing prose, or **empty content with HTTP 200** |
| **Exploratory testing** | Vision model reliability | Two models described a multi-car crash **that was not in the footage**. No requirement predicted this |
| **Negative testing** | Input validation | Unknown driver, non-existent GP, missing API key, empty frame list |
| **Robustness / fault injection** | Silent failure detection | HTTP 200 with zero-length content was being read as "nothing found" |

## 6. Environments and test data

| Environment | Purpose | Notes |
|---|---|---|
| **Local (uv)** | All automated tests | No network for unit/integration: FastF1 and LLM calls are faked |
| **Local + cache** | System tests | FastF1 disk cache pre-populated; measured 5.8× faster |
| **Local + API keys** | Exploratory and acceptance | Real provider calls, budget-capped |

**Test data strategy**

- **Ground truth is extracted, not generated.** The Stewards' Decisions state the infringed article
  in their `Infringement` field, and FastF1's race-control messages state the cars and the final
  penalty. Using an LLM to generate expected results would inject the very error being measured.
- **Fakes are explicit and small** (`FakeSession`, ~20 lines) so the suite runs in ~60 s without
  network or cache.
- **No binary media is versioned.** Video clips are excluded via `.gitignore` and verified with
  `git check-ignore`; only the `.md` labels are tracked.

## 7. Entry and exit criteria

**Entry (before a test cycle starts)**
- Code lints clean (`ruff check` = 0 findings)
- The suite runs green on the previous commit
- Test data (cache, corpus index) is present

**Exit (before calling a build releasable)**
- 100 % of the automated suite passes (currently **240 tests**)
- `ruff check` reports **zero** findings
- Smoke subset passes in under 60 s
- No open **Critical** or **High** defects without an explicit, written acceptance
- Cost and latency within the measured envelope (§9)

## 8. Risk-based prioritisation

| Risk | Likelihood | Impact | Priority | Mitigation in place |
|---|---|---|---|---|
| The system invents a regulation article | Medium | **High** — legal-looking output | **P1** | `verify_citations()`: every cited article is checked against retrieved sources |
| The system invents an incident in the video | **High** (measured 4/4 for one model) | **High** | **P1** | Model chosen by measured reliability; second-opinion check; disagreement is reported as "not conclusive" |
| A silent failure is read as "no findings" | Medium | **High** | **P1** | `FalloVision`; empty content is an error, never a result |
| Wrong penalty proposed | High | Medium | P2 | The system reports the corpus **distribution** and states it is not decidable from video alone |
| Retrieval returns the wrong article | Medium | Medium | P2 | Hybrid retrieval + measured hit rate, tracked as a metric |
| Cost overrun on video analysis | Medium | Medium | P3 | Budget cap checked before each call |
| Latency too slow for live use | **High** (63–181 s measured, mean 113 s) | Medium | P2 | Cached by video hash; documented as a known limitation |

## 9. Metrics and reporting

| Metric | Current value | Where it comes from |
|---|---|---|
| Automated tests | **240 passing** | `pytest` |
| Lint findings | **0** | `ruff` |
| Retrieval hit rate | **0.76** (N=3 improvement runs; 0.60 baseline) | Deterministic, vs FIA ground truth |
| Citation precision | **1.00** | Deterministic |
| Defects found and closed | **29** (see defect register) | This pack |
| Cost per forensic analysis | **$0.0004 – $0.004** | Measured, provider billing |
| Analysis latency | **47 – 150 s** | Measured, depends on model reasoning |

**Reporting cadence:** the defect register and this plan are updated on every change that alters
behaviour. Metrics are re-measured, never estimated.

## 10. Tools

| Purpose | Tool | Notes |
|---|---|---|
| Test runner | `pytest` | 240 tests, ~60 s |
| Lint / static analysis | `ruff` | 0 findings, line length 120 |
| Test case management | **Markdown catalogue** (`test_cases.md`) | Testmo/TestRail not used in a solo project; the catalogue follows the same fields (ID, preconditions, steps, expected) so it can be imported |
| Defect tracking | **Markdown register** (`defect_register.md`) | Jira-shaped fields: ID, severity, priority, environment, steps, expected/actual, evidence, root cause, fix, regression test |
| API exploration | **Postman collection** (`scripts/qa/api_collection.json`) | Plus `pytest` contract tests |
| Observability | Langfuse + LangSmith | Latency, tokens, cost, user feedback per trace |

> **On not using Jira/Testmo.** This is a solo portfolio project; standing up Jira would add no
> information. What matters is that the artefacts carry the **same fields** a real tool would, so the
> work transfers. Every defect below is written the way it would be written in Jira.
