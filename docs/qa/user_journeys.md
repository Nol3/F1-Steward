# Core User Journeys — F1 LLM Lab

**Why this file exists.** The job description names *Core User Journeys* as one of the responsibilities:
the end-to-end paths a user actually takes, which is what regression testing is supposed to protect.
A matrix of requirements says what the system must do; a journey says **what a person does with it, in
order, and what they expect at the end of each step**.

Each journey below has: the steps, the **acceptance criterion** (what makes it pass, stated so it can be
checked), the failure mode that would make it silently wrong, and the tests that cover it.

**How to read it.** The journeys are ordered by what a newcomer would do first. The `Tests` column
points at the suite; `Automated` says whether the criterion is asserted by a test or verified by hand.

---

## UJ-1 — Ask the regulation a question and get an answer you can check

**Who.** A steward, an engineer, or anyone who needs the rule and not a paraphrase of it.

| # | Step | What they expect |
|---|---|---|
| 1 | Ask a question in Spanish, in their own words | The system understands it without being taught the vocabulary |
| 2 | Get an answer **in Spanish** | The corpus is English; the answer is not |
| 3 | See the article each part comes from | `Art. B1.6.3a`, with the year of the regulation applied |
| 4 | Check a citation against the source | The cited text is the text the system used |

**Acceptance criterion.** Every article the answer mentions is present in the retrieved sources; an
article the corpus does not contain is **flagged as invented**, not printed as a fact.

**The silent failure it guards.** A model invents a plausible article number and the answer reads
perfectly. Nothing about the output looks broken, which is why the check exists.

**Tests.** `test_rag_chain.py`, `test_hybrid_retriever.py`, `test_smoke.py` (`test_una_letra_de_seccion…`,
citation matching). `Automated`: ✅

---

## UJ-2 — Get a lap of telemetry analysed without the data entering the prompt

**Who.** A race engineer asking "how much did the tyres degrade between lap 12 and 20?".

| # | Step | What they expect |
|---|---|---|
| 1 | Ask in natural language | A tool is chosen for them |
| 2 | The tool computes in pandas | Numbers from the real session, not from the model |
| 3 | Read the answer **with the aggregates and the chart** | A figure in the answer, not a description of one |
| 4 | Ask "as of lap N" about a past point | The answer is retrospective, not the final classification |

**Acceptance criterion.** Every number in the answer appears in the tool's own output; the model never
sees raw telemetry samples.

**The silent failure it guards.** The model producing plausible lap times. Measured: asked for a session
it did not have, it invented one.

**Tests.** `test_telemetry_sesion.py` (13), `test_race_engineer.py`, `test_api_contract.py` (8).
`Automated`: ✅

---

## UJ-3 — Turn an incident clip into a case file a human can sign

**Who.** A steward reviewing an incident after a race.

| # | Step | What they expect |
|---|---|---|
| 1 | Hand the system a clip | It finds the incident inside it, not a camera cut |
| 2 | Read what the model observed | Cars, contact, track area — **and what it could not see** |
| 3 | See the rule the incident maps to | Articles cited and **verified against the corpus** |
| 4 | See the sanction **as a distribution** | "N of M similar cases got 10 s", never a prediction |
| 5 | Every claim points at a frame | The reader can check it |
| 6 | Nothing is published until a human approves | The case file carries the signature |

**Acceptance criterion.** Every claim in the report names the frame that supports it; a claim no frame
supports is flagged; the sanction is a distribution with its N.

**The silent failures it guards.** (a) A fluent description of footage that shows nothing — the model
fabricates incidents, measured at rates that differ by an order of magnitude between models.
(b) A confident verdict from pixels: the observation informs, the regulation decides.

**Tests.** `test_pruebas.py` (15), `test_prior_temporal.py` (5), `test_taxonomy_idiomas.py` (13),
`test_smoke.py`. `Automated`: ✅ (the end-to-end run on a real clip is `scripts/analizar_incidente.py`)

---

## UJ-4 — Find the incidents in a full race recording

**Who.** Someone with a 2-hour recording and no idea where anything happened.

| # | Step | What they expect |
|---|---|---|
| 1 | Point at the recording | The system syncs it with the session data **without hand calibration** |
| 2 | Ask what the FIA flagged | The incident list, with lap and cars |
| 3 | Get the clips | Around each incident, with the incident **inside** the frames sent to the model |

**Acceptance criterion.** The sync reports its uncertainty and refuses to be used when the fit is bad
(slope away from 1, or residuals too large).

**The silent failure it guards.** A sync that looks calibrated and is not — every clip cut at the wrong
place, and nothing in the output says so.

**Tests.** `test_cortar_incidentes.py` (16), `test_prior_temporal.py`,
`scripts/medir_deriva_sync.py`. `Automated`: ✅ for the pieces; the fit is reported, not asserted.

---

## UJ-5 — Change the corpus without silently breaking the answers

**Who.** Whoever adds a regulation PDF, or fixes a chunking rule.

| # | Step | What they expect |
|---|---|---|
| 1 | Re-ingest | The corpus rebuilds |
| 2 | Re-index | Retrieval uses the new chunks |
| 3 | Ask the same questions | The answers do not get worse **without anyone noticing** |

**Acceptance criterion.** The corpus keeps its invariants after a rebuild: every chunk id unique, every
identifier true, every definition retrievable by its own term.

**The silent failures it guards.** All three happened, and all three were **invisible** in the output:
390 chunks sharing an id (the retrieval dropped the losers), 40 appendix chunks carrying another
article's number (the citation named the wrong article), and a glossary whose definitions could not be
retrieved at all.

**Tests.** `test_ingest.py` (23), `test_planos_en_corpus.py` (9), `scripts/probar_recuperacion_planos.py`.
`Automated`: ✅

---

## UJ-6 — Check that the numbers the project publishes are the numbers it has

**Who.** A reviewer, or the author before publishing.

| # | Step | What they expect |
|---|---|---|
| 1 | Read the README | The headline numbers |
| 2 | Run the checker | Either a pass, or the exact lines that disagree |

**Acceptance criterion.** Every number the documentation asserts equals the measured value.

**The silent failure it guards.** This is the one that motivated the journey: an audit found **17 stale
numbers across 5 files**, including two different defect counts **in the same file**. A reader who finds
one wrong number stops trusting the rest — including the true ones.

**Tests.** `scripts/qa/verificar_numeros.py` (19 assertions), run in CI. `Automated`: ✅

---

## What these journeys deliberately do NOT claim

- **No journey ends in a verdict.** The last automated step is always a draft that a person approves.
  The system is triage; the steward decides. This is a product decision, and it is also why there is no
  "the system got the penalty right" journey — it does not predict penalties.
- **No journey assumes the footage shows the contact.** When it does not, the correct output is
  *inconclusive*, and that is a pass, not a failure. Measured on real clips: the on-board camera of one
  of the two cars involved does not show the impact.
- **`UJ-6` is not about the product.** It is about the project telling the truth about itself, which for a
  portfolio piece is a feature.
