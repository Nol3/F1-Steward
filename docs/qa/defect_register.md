# Defect Register — F1 LLM Lab

**Format:** Jira-shaped. Every entry carries the fields a real tracker would, so the work transfers
directly. IDs are stable and referenced from the test suite and from `docs/hallazgos_*.md`.

**Totals:** 43 defects raised · 43 closed · 0 open
**Severity split:** 6 Critical · 18 High · 17 Medium · 2 Low

> **Why this register is the most useful artefact in the pack.** Every entry is a defect that
> **actually happened** during development, with the evidence that found it and the fix verified in the
> code. Nothing here is a hypothetical example.
>
> **On regression tests, honestly:** most entries carry one, and it is named. Where a defect has no
> test — because the fix is structural (the model is no longer asked for that fact), or because the
> failure was in the *measurement* rather than in the code — **the entry says so** instead of implying a
> guard that does not exist. A register that claims a test for every entry is claiming something a
> reader cannot check, which is the opposite of what this file is for.
>
> **The counts are checked, not typed.** `scripts/qa/verificar_numeros.py` reads this file and fails if
> the totals below stop matching the entries.

---

## Summary

| ID | Title | Severity | Type | Found by |
|---|---|---|---|---|
| [BUG-001](#bug-001) | Empty model response read as "no findings" | **Critical** | Silent failure | Fault injection |
| [BUG-002](#bug-002) | Page header parsed as an article number → 279 false chunks | **Critical** | Data | Metric anomaly |
| [BUG-003](#bug-003) | Vision model describes an incident that is not in the footage | **Critical** | Fabrication | Exploratory |
| [BUG-004](#bug-004) | Sanction proposal can never return a penalty | **Critical** | Logic / design | Acceptance vs ground truth |
| [BUG-005](#bug-005) | "No incident" reported when there were clear signs of one | **Critical** | Logic / design | Acceptance vs ground truth |
| [BUG-006](#bug-006) | Silent fallback to the *least* reliable model | **Critical** | Silent failure | Log reading |
| [BUG-007](#bug-007) | Frozen position samples → 2,431 false "contact" hits | High | Data | Boundary / distribution |
| [BUG-008](#bug-008) | Negation read as an accusation ("without an impact" → "causing a collision") | High | Logic | Decision table |
| [BUG-009](#bug-009) | Frame window covered 2 s of an 18 s clip → 2 real incidents missed | High | Logic | Acceptance vs ground truth |
| [BUG-010](#bug-010) | Motion peak used as the contact anchor — it is 0.72 s *before* it | High | Logic | Measurement |
| [BUG-011](#bug-011) | Frame window exceeded the video duration | High | Boundary | Boundary value analysis |
| [BUG-012](#bug-012) | Car list parsed as a single car | High | Parsing | Acceptance vs ground truth |
| [BUG-013](#bug-013) | Position units assumed metres; they are decimetres | High | Data | Measurement |
| [BUG-014](#bug-014) | Prefix matching accepted unrelated articles as valid citations | High | Logic | Equivalence partitioning |
| [BUG-015](#bug-015) | Local time mixed with UTC → 0 KB clips | High | Data | Output inspection |
| [BUG-016](#bug-016) | Cache keyed on filename, not on video timestamp | High | Test data | Reasoning about reruns |
| [BUG-017](#bug-017) | Failed reads cached as permanent results | High | Test data | Rerun behaviour |
| [BUG-018](#bug-018) | Model invented the contact instant (0.9 s vs 1.4 s real) | Medium | Fabrication | Acceptance vs ground truth |
| [BUG-019](#bug-019) | Model invented driver identities | Medium | Fabrication | Exploratory |
| [BUG-020](#bug-020) | `.gitignore` patterns did not cover subdirectories → 3 MB of video committed | Medium | Process | Review |
| [BUG-021](#bug-021) | Benchmark printed the saving inverted (99 % when it was 1 %) | Medium | Reporting | Output inspection |
| [BUG-022](#bug-022) | Discard warning claimed "identical coordinates" for frozen samples | Medium | Reporting | Output inspection |
| [BUG-023](#bug-023) | Quality experiment reported "no difference" when every run had failed | Medium | Reporting | Log reading |
| [BUG-024](#bug-024) | `zip()` without `strict` in 9 places | Medium | Robustness | Static analysis |
| [BUG-025](#bug-025) | Test doubles were physically impossible (1 m/s car, wrong units) | Medium | Test quality | Suite review |
| [BUG-026](#bug-026) | Variable shadowing crashed report generation | Low | Implementation | System test |
| [BUG-027](#bug-027) | Report skipped section numbers (3 → 6) | Low | Reporting | Output inspection |
| [BUG-028](#bug-028) | `track_status` has no `SessionTime` column | Low | API misuse | Integration test |
| [BUG-029](#bug-029) | Improvement measurement overstated (0.60 → 0.76 with N=3) | Medium | Measurement | Re-measurement |
| [BUG-030](#bug-030) | API accepted an empty message and spent a provider call on it | Medium | Validation | API contract test |
| [BUG-031](#bug-031) | HITL decision was a free-form string; a typo left the graph in an undefined state | Medium | Validation | API contract test |
| [BUG-032](#bug-032) | Feedback value unbounded; out-of-range scores reached the dashboard | Medium | Validation | API contract test |
| [BUG-033](#bug-033) | Regenerating a report into its own folder crashed on `SameFileError` | Medium | Usability | Accessibility test (accidentally) |
| [BUG-034](#bug-034) | The PDF silently replaced its evidence image with a placeholder | High | Data integrity | PDF test |
| [BUG-035](#bug-035) | The evaluation reported 0 % car coverage because it only searched the summary | Medium | Measurement | Re-reading the real output |
| [BUG-036](#bug-036) | The evidence check blamed the model for claims it never made | Medium | Reporting | Reading the rendered report |
| [BUG-037](#bug-037) | The spending ceiling did not bound spending: one call could exceed it 4.8× | High | Cost control | Writing the cost regression test |
| [BUG-038](#bug-038) | 3 of 4 tools analysed a different race than requested, silently | High | Data integrity | Writing the coverage-debt tests |
| [BUG-039](#bug-039) | **390 of 1581 chunks shared a `chunk_id`** — the retrieval dropped them silently | **High** | Data integrity | Tracing why a drawing was missing |
| [BUG-040](#bug-040) | The glossary's definitions were **unretrievable** (1 of 12 topics per chunk) | **High** | Retrieval quality | Measuring where the defining chunk ranked |
| [BUG-041](#bug-041) | **40 appendix chunks carried a false sub-article** — the citation named the wrong article | **High** | Data integrity / false id | Reading the chunk ids of the glossary |
| [BUG-042](#bug-042) | The taxonomy **claimed a bilingual vocabulary and only had one** — 9 % on the real input | **High** | Coverage / silent miss | Measuring classification on 45 real decisions |
| [BUG-043](#bug-043) | `detectar_incidentes.py` **crashed at the end on a relative path**, report already written | Medium | Usability / misleading | Running it against the Singapore sprint |

---

## Detailed entries

The ten below are written out in full because they show the diagnostic reasoning. The rest follow the
same shape in `docs/hallazgos_*.md`.

---

<a id="bug-001"></a>
### BUG-001 — Empty model response read as "no findings"

| Field | Value |
|---|---|
| **Severity / Priority** | Critical / P1 |
| **Type** | Silent failure (correctness disguised as "no result") |
| **Found by** | Fault injection — reasoning about what an empty answer means |
| **Environment** | Vision analysis, `deepseek-v4-flash-vision-exp`, any clip |
| **Status** | Closed |

**Steps to reproduce**
1. Send N frames to the vision model with a token budget that is too small.
2. The model is a *reasoning* model: it spends the whole budget in `reasoning_content`.
3. Observe the HTTP response.

**Expected:** an error — the model never produced an observation.
**Actual:** `HTTP 200`, `finish_reason = "length"`, `content = ""`. The pipeline stored this as a
valid observation, so the report said *"no impact observed"*.

**Evidence:** measured consumption of 1,500 / 4,000 / 8,000 tokens entirely in reasoning with **zero
characters** of answer. One run burned **46,194 characters** of reasoning without replying.

**Root cause:** `finish_reason == "length"` with empty content was treated as a successful call with
an empty result. The system had no concept of "the model did not answer".

**Fix**
- `FalloVision` exception: empty content is an **error**, never a result.
- Retry once with the budget doubled.
- Per-model starting budget, measured (the reasoning model needs 12,000–16,000 tokens).
- **No fallback model by default** — see BUG-006.

**Regression test:** `tests/test_forensic_steward.py` — the silent-failure tests assert that empty
content raises and that a raised failure is never rendered as "no findings".

---

<a id="bug-002"></a>
### BUG-002 — Page header parsed as an article number → 279 false chunks

| Field | Value |
|---|---|
| **Severity / Priority** | Critical / P1 |
| **Type** | Data / ingestion |
| **Found by** | **Metric anomaly** — retrieval hit rate was suspiciously low |
| **Environment** | Corpus ingestion, FIA regulation PDFs |
| **Status** | Closed |

**Steps to reproduce**
1. Ingest the FIA regulations with the hierarchical chunker.
2. Inspect the chunk IDs produced.

**Expected:** chunk IDs derived only from real article numbers (`B1.6.3`, `B1.6.3a`).
**Actual:** the running header of each page is *section letter + page number* (`B10` = section B,
page 10). The chunker read `B10` as article `B1.0` and produced **279 false chunks — 18 % of the
corpus** — which also displaced correct chunks in retrieval.

**Evidence:** retrieval hit rate **47 %**. After the fix: **60 %**. Invalid sub-articles: **279 → 0**.

**Root cause:** a sub-article always contains a dot (`B1.6.3`); a bare `B10` never does. The parser
did not enforce that invariant.

**Fix:** require the dot in the sub-article pattern. Two regression tests added.

**Regression test:** `tests/test_ingest.py` — asserts zero invalid sub-article identifiers and that a
page-header-shaped token is rejected.

> **Lesson carried into the plan:** the bug was found by a *metric*, not by a test. That is why the
> test plan mandates deterministic, ground-truth metrics (§9) rather than relying on the suite alone.

---

<a id="bug-003"></a>
### BUG-003 — Vision model describes an incident that is not in the footage

| Field | Value |
|---|---|
| **Severity / Priority** | Critical / P1 |
| **Type** | Fabrication (the worst possible failure for a forensic system) |
| **Found by** | **Exploratory testing** — no requirement predicted it |
| **Environment** | Vision analysis over a verified clip where all cars circulate normally |
| **Status** | Closed (mitigated, not eliminated) |

**Steps to reproduce**
1. Take a clip where the cars are verified to be circulating normally (frame-by-frame check).
2. Run the forensic analysis.

**Expected:** "no visible incident".
**Actual, `minimax-m3`:** *"a serious incident: cars stopped mid-corner, debris on track and smoke, a
multi-car accident"* — **none of which was in the images.**
**Actual, `qwen3.8-flash`:** the same fabrication, in **4 out of 4** runs.

**Evidence:** `scripts/benchmark_vision_fiabilidad.py` — a controlled benchmark against a known
ground truth. Measured fabrication rate: `qwen3.8-flash` **4/4**, `minimax-m3` **1/2**,
`deepseek-v4-flash-vision-exp` **0**.

**Root cause:** the initial model choice was made on **speed and price**, not on measured reliability.
The prompt also never forbade inferring an incident from context (a yellow flag on screen was being
read as evidence of a crash).

**Fix**
- Model selected by **measured reliability** (the discarded model turned out to be the honest one).
- Prompt states explicitly that "nothing is visible" is a valid and valuable result, and that
  inventing is the worst possible error.
- **Mandatory second opinion:** if two readings disagree, the report is marked **NOT CONCLUSIVE**
  rather than picking one.
- An honest failure is preferred to a fabrication: no fallback model by default.

**Regression test:** the benchmark script is the test (it measures a rate, not a boolean).

---

<a id="bug-004"></a>
### BUG-004 — Sanction proposal can never return a penalty

| Field | Value |
|---|---|
| **Severity / Priority** | Critical / P1 |
| **Type** | Logic / design ceiling |
| **Found by** | **Acceptance testing against the FIA's real decision** |
| **Environment** | Forensic analysis of the Colapinto incident |
| **Status** | Closed |

**Steps to reproduce**
1. Analyse a real collision clip.
2. Compare the proposed sanction with the FIA's published decision.

**Expected:** a proposal consistent with the real outcome.
**Actual:** *"no penalty applies"*. The FIA gave a **5-place grid penalty**.

**Evidence:** the corpus distribution for "causing a collision" is **82 % no penalty (9 of 11)**. The
system returned **the most frequent sanction of the corpus**, so it could **never** propose a penalty
for a collision. It was predicting the base rate, not the case.

**Root cause:** a design error, not a model error. The proposal logic was "most frequent outcome",
which is only correct when the case carries no information — and here it does.

**Fix:** the system no longer asserts a sanction. It reports the **distribution** and states that the
decision is not derivable from the video alone (real decisions depend on damage, whether the driver
continued, and prior record).

**Regression test:** `tests/test_forensic_steward.py` — asserts the output contains the distribution
and the explicit "not decidable" marker.

---

<a id="bug-005"></a>
### BUG-005 — "No incident" reported when there were clear signs of one

| Field | Value |
|---|---|
| **Severity / Priority** | Critical / P1 |
| **Type** | Logic / design |
| **Found by** | Acceptance testing (the report contradicted itself) |
| **Environment** | Forensic analysis, real clip |
| **Status** | Closed |

**Steps to reproduce**
1. Analyse a clip of an incident where the *contact* is not visible from that camera angle.
2. Read the observation and the conclusion.

**Expected:** the report acknowledges the evidence it can see.
**Actual:** the observation said *"a dark car crossed/stopped on the left, and the blue car passes to
its right"* — and the conclusion was **"no incident"**, with "no penalty applies".

**Evidence:** the same run, on a clip whose FIA decision records a **10-second penalty**.

**Root cause:** the system had no concept of *consequence without contact*. It treated "I did not see
the impact" as "nothing happened" — the opposite of what a steward does: a steward looks at the
consequences precisely when the impact is not visible.

**Fix:** a separate `indicios` field (signs of an incident without visible contact: a car crossed or
stopped, debris, dust, off-track). When `contacto` is false but `indicios` is not empty, the report
**cannot** conclude "no incident", and a consequence detector also scans the model's prose for the
same signals (a `"spins or crosses"` description was being left in the narrative and discarded).

**Regression test:** `tests/test_forensic_steward.py` — the consequence detector tests, including the
negation case ("no dust or debris visible" must return an empty list).

---

<a id="bug-006"></a>
### BUG-006 — Silent fallback to the *least* reliable model

| Field | Value |
|---|---|
| **Severity / Priority** | Critical / P1 |
| **Type** | Silent failure / misattribution |
| **Found by** | **Reading the execution log in full** |
| **Environment** | Forensic pipeline, degraded provider conditions |
| **Status** | Closed |

**Steps to reproduce**
1. Run the analysis with the primary model failing (budget exhausted).
2. Read the output.

**Expected:** either a successful analysis by a reliable model, or an explicit failure.
**Actual:** a fabricated incident was reported. It was initially attributed to the primary model.

**Evidence:** the log line `modelo: qwen3.8-flash | intentos: 3` proved the **fallback** had answered
— the model measured as fabricating **4/4**. The primary had failed both attempts.

**Root cause:** the degradation chain ("if the good one does not answer, try another") silently
introduced the least reliable model in the pool. **A fallback that fabricates is more dangerous than
no fallback.**

**Fix:** no fallback by default. If the primary fails after the budget retry, the system **fails and
says so**. When a fallback is configured, it must be chosen by measured reliability.

**Regression test:** the pipeline test asserts that a configured-fallback failure is surfaced, not
silently substituted.

> **Lesson carried into the plan:** a defect report must include the **full execution log**. The
> decisive evidence (`intentos: 3`) was three lines above the output I first read, and I attributed
> the defect to the wrong component because of it.

---

<a id="bug-007"></a>
### BUG-007 — Frozen position samples → 2,431 false "contact" hits

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Data / artefact |
| **Found by** | Distribution analysis (boundary and outlier reasoning) |
| **Environment** | Position-based incident detector, Monza 2024 |
| **Status** | Closed |

**Steps to reproduce**
1. Run the incident detector over a full race's position data.
2. Inspect the candidates flagged as "two cars at 0.00 m".

**Expected:** a handful of genuine proximity events.
**Actual:** **2,431 false positives** — and *every* car pair showed "contact at 0.00 m" at the same
instant, which is physically impossible.

**Evidence:** the position feed repeats the last known position when data is missing. Measured:
**1,812 seconds (half an hour) at an implicit speed of 0 km/h**. The naive dispersion metrics failed
because a few real jumps inflated the range (**IQR = 0.00 m**) — the signature was in the
*distribution*, not in the extremes.

**Root cause:** missing data was not distinguishable from a stationary car by position alone.

**Fix:** an implicit-speed diagnostic; samples below 5 km/h are classified as frozen and discarded
**with their reason recorded**. Result: **274 candidates, 247 artefacts discarded** (241 frozen,
5 duplicate, 1 other).

**Regression test:** `tests/test_incidents.py` — 15 tests, including a frozen-sample double built
with physically correct units and speeds.

---

<a id="bug-008"></a>
### BUG-008 — Negation read as an accusation

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Logic / text classification |
| **Found by** | Decision table review of the classifier's rules |
| **Environment** | Incident categorisation |
| **Status** | Closed |

**Steps to reproduce**
1. Feed the classifier the text *"the cars circulate normally, without an apparent impact"*.
2. Read the category.

**Expected:** no category (or "not determined").
**Actual:** **"Causing a collision"** — in a report whose own observation said there was **no**
contact. The system contradicted itself in the same document.

**Evidence:** the word "impact" was matched regardless of the negation preceding it. A second
variant, `"spins or crosses the track"`, lost half its signal because the pattern only matched the
adjective (`crossed`) and not the verb (`crosses`).

**Root cause:** keyword classification without negation handling. The model frequently lists what it
does **not** see, so its own list of absences became evidence of presence.

**Fix:** a negation stripper with verb **stems** (the real text said *"aprecie"*, the pattern expected
*"aprecia"*), applied before classification; the structured `contacto` field takes precedence over
prose keywords; and the same negation filter is applied to the consequence detector.

**Regression test:** 7 tests, including the exact real strings, plus a positive case to prove the
filter does not break genuine accusations.

---

<a id="bug-009"></a>
### BUG-009 — Frame window covered 2 s of an 18 s clip

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Logic |
| **Found by** | Acceptance testing — 0 of 2 real incidents detected |
| **Environment** | Forensic pipeline, real incident clips |
| **Status** | Closed |

**Steps to reproduce**
1. Analyse an 18-second clip containing a known incident.
2. Compare the frames sent with the moment of the incident.

**Expected:** the frames include the incident.
**Actual:** *"no contact observed"* on **both** real incidents, whose FIA decisions record penalties.

**Evidence:** the frames covered **2.1 s** of an 18 s clip. The window was anchored on the motion
peak, and in an onboard camera high motion means **speed**, not incident — so the impact fell outside
the analysed window.

**Root cause:** the frame budget was tied to the *window size* rather than to the clip length, and the
coverage was never validated against a real incident.

**Fix:** when the clip is longer than twice the frame coverage, **context frames are added spread
across the whole clip**. The window gives detail, the spread gives coverage; sending only one of them
fails. Verified: 1 of 2 incidents then detected with the correct category.

**Regression test:** frame-selection tests assert the coverage note and the added context frames.

---

<a id="bug-010"></a>
### BUG-010 — Motion peak used as the contact anchor — it is 0.72 s *before* it

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Logic / wrong assumption |
| **Found by** | **Re-reading my own earlier measurement** before changing the code |
| **Environment** | Frame selection |
| **Status** | Closed |

**Steps to reproduce**
1. Anchor the frames on the motion peak.
2. Compare with the real contact instant.

**Expected:** the peak marks the incident.
**Actual:** the peak is the **approach** (cars moving fast), not the impact. Measured: peak at
`t = 0.68 s`, real contact at `t = 1.40 s` — **+0.72 s after the peak**.

**Evidence:** documented in `docs/hallazgos_video.md` from an earlier experiment — *"centring the
window on the peak also failed"* — which I initially contradicted when implementing the fix.

**Root cause:** a plausible mechanism ("the incident is where the pixels change most") that had
**already been measured as false** and was re-adopted anyway.

**Fix:** frames are placed **from the peak forwards**, with a fixed 0.7 s step (a temporal
resolution, independent of the window size). Coverage table now documented:

| Frames | Coverage around the peak | Covers the measured contact (+0.72 s)? |
|---|---|---|
| 2 | −0.35 to +0.35 s | **No** |
| 3 | −0.35 to +1.05 s | Marginal |
| **4 (default)** | **−0.35 to +1.75 s** | **Yes** |

**Regression test:** the frame tests assert the forward placement and the coverage span.

> **Lesson carried into the plan:** re-measure before re-implementing. A previous conclusion is a
> constraint, not a suggestion.

---

<a id="bug-011"></a>
### BUG-011 — Frame window exceeded the video duration

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Boundary |
| **Found by** | **Boundary value analysis** — the first real clip supplied by the user |
| **Environment** | Frame extraction, 9.59 s clip |
| **Status** | Closed |

**Steps to reproduce**
1. Run the pipeline on a clip where the incident sits near the end.
2. The incident window is extended forward by design (the aftermath matters).

**Expected:** the request is clamped to the video duration.
**Actual:** `ffmpeg` was asked for frame `t = 10.21 s` in a `9.59 s` video and **failed**, aborting
the run.

**Evidence:** `RuntimeError: ffmpeg could not extract the frame near t=10.21s`.

**Root cause:** the forward margin was applied without checking the video duration. Every previous
test used a synthetic clip where the incident was in the middle — the boundary was never exercised.

**Fix:** frames are clamped to the usable range and the adjustment is **reported in the output**
("2 frames adjusted: the window reached t=11.91s and the video ends at t=9.59s").

**Regression test:** frame tests assert that clamping happens and that the note is emitted.

> Found by the user's own clip, not by the suite. That is why the plan treats real data as an
> acceptance-level activity.

---

<a id="bug-012"></a>
### BUG-012 — Car list parsed as a single car

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Parsing |
| **Found by** | Acceptance testing against the FIA's message text |
| **Environment** | Race-control message parsing |
| **Status** | Closed |

**Steps to reproduce**
1. Parse the message
   `UPDATE: TURN 1 INCIDENT INVOLVING CARS 1 (NOR), 10 (GAS) AND 43 (COL) NOTED`.
2. Read the extracted car list.

**Expected:** `['1', '10', '43']`
**Actual:** `['1']` — only the first car.

**Evidence:** the pattern was `CAR[S]?\s+(\d+)`, which matches `CARS 1` and then finds nothing,
because the remaining cars follow a comma without repeating the word "car".

**Root cause:** the regex was written against a single-car example and never tested against a
multi-car message, which is the common case for a collision.

**Fix:** parse the whole list after `CARS`, stopping at the next sentence keyword, and strip the
timestamp first (otherwise `16:11:31` yields cars 16, 11 and 31).

**Regression test:** 7 parametrised tests using **real message strings** from the session.

> This defect had already been published in an earlier analysis as *"cars 1 and 43"* — an incomplete
> figure presented as fact. Correcting it is part of the entry.

---

<a id="bug-013"></a>
### BUG-013 — Position units assumed metres; they are decimetres

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Data / units |
| **Found by** | Measurement of a known circuit's scale |
| **Environment** | Position data |
| **Status** | Closed |

**Steps to reproduce**
1. Take the position channel and compute the distance between two consecutive samples.
2. Compare with the known circuit length.

**Expected:** metres, as documented.
**Actual:** the scale factor is **9.94** — the coordinates are in **decimetres**. Effective
resolution: **11.8 m per sample step**.

**Root cause:** the unit was assumed from the field name. Five of six initial assumptions about this
data source turned out to be wrong (see the test plan's risk table).

**Fix:** explicit unit conversion, and — more importantly — **the limitation is declared**: with
11.8 m between samples and a 5.6 m car, **a contact is not detectable** from position data. The
detector proposes candidates; only video can confirm.

**Regression test:** `tests/test_incidents.py` uses distances expressed in the correct units, and the
report states the resolution limit.

---

<a id="bug-014"></a>
### BUG-014 — Prefix matching accepted unrelated articles as valid citations

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Logic |
| **Found by** | **Equivalence partitioning** of the corpus's two numbering schemes |
| **Environment** | Citation verification |
| **Status** | Closed |

**Steps to reproduce**
1. Cite `B1` and check it against a chunk from a different branch, e.g. `B1.6.3`.
2. Check whether the citation is accepted as valid.

**Expected:** no match — `B1.6.3` is not what the model cited.
**Actual:** a **string prefix comparison** was used, and `"b1.6.3".startswith("b1")` is `True`, so
**every B1 chunk** was accepted as an exact match for a citation of `B1`. The anti-hallucination check
(`verify_citations`) could therefore pass while citing the wrong article — the check looked like it
was working because it reported "valid".

**Evidence:** the retrieval results were full of B1 noise whenever a question mentioned a B1 article.

**Root cause:** the corpus contains **two numbering schemes** — 85 classic citations (`33.3`) from
2025 and earlier, and 16 new-scheme citations (`B1.6.3a`) from 2026 — and they were being compared as
plain text.

**Fix:** `citation_matches()` compares **hierarchical components**, not prefixes.

**Regression test:** `tests/test_smoke.py::test_el_contrato_de_las_citas` pins the full contract as a
parametrised table.

> **A correction worth recording.** This entry originally described the defect as *"`B1.6.3a` and
> `B1.6.3` were treated as the same article"*. That is **wrong, and it matters**: the source chunk
> `B1.6.3` genuinely **does** cover a citation of `B1.6.3a`, because the letter is a paragraph
> *inside* that chunk. Treating it as a defect would have meant "fixing" correct behaviour. The real
> defect was the prefix comparison being **too permissive at the parent level**. The mistake was
> caught by writing the smoke test and having it fail: the code was right and my description was
> wrong — the same lesson as BUG-025, arriving from the opposite direction.

---

<a id="bug-015"></a>
### BUG-015 — Local time mixed with UTC → 0 KB clips

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Data / timezone |
| **Found by** | Output inspection (the clips were 0 KB) |
| **Environment** | Clip cutting from a race recording |
| **Status** | Closed |

**Steps to reproduce**
1. Convert an incident's local timestamp to a video second.
2. Cut the clip.

**Expected:** a ~7 MB clip around the incident.
**Actual:** **0 KB**. The tool was requesting second 19,000 of a 7,804-second video.

**Evidence:** `OFFSET_LOCAL` was `-36,418` but should be `-50,818` — a difference of exactly
**14,400 s (UTC+4)**. The broadcast clock is local track time; the session clock is not.

**Root cause:** the two clocks were mixed. A four-hour error, and the only symptom was an empty file.

**Fix:** correct constant with an explicit "WARNING" comment in the code, derived and independently
validated (a yellow flag visible at `t = 4596 s` matched the FIA record 14 s earlier).

**Regression test:** `tests/test_cortar_incidentes.py` — the conversion chains both offsets and is
asserted numerically.

---

<a id="bug-016"></a>
### BUG-016 — Cache keyed on filename, not on video timestamp

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Test data / correctness |
| **Found by** | Reasoning about reruns before a long job |
| **Environment** | Video-to-telemetry synchronisation |
| **Status** | Closed |

**Steps to reproduce**
1. Run the synchroniser over a 700 s segment.
2. Run it again over the whole 2-hour video.

**Expected:** the second run reads the frames it actually extracted.
**Actual:** extracted frames are numbered from zero in **each** extraction, so `f_000001.png` is
`t = 0` in the full run and `t = 3000` in the segment run. The cached readings would be reused for
the **wrong frames** — and the result would look plausible.

**Root cause:** the cache key was the filename instead of the video instant.

**Fix:** the key is the **video timestamp** (`<video>@<seconds>`).

**Regression test:** covered by the cache-behaviour tests; the defect is documented because it is the
kind that produces a wrong answer with no error at all.

---

<a id="bug-017"></a>
### BUG-017 — Failed reads cached as permanent results

| Field | Value |
|---|---|
| **Severity / Priority** | High / P2 |
| **Type** | Test data |
| **Found by** | Rerun behaviour (the second run reproduced the first run's failures) |
| **Environment** | Video-to-telemetry synchronisation |
| **Status** | Closed |

**Steps to reproduce**
1. Run the synchroniser while the API call is broken.
2. Fix the API call and run again.

**Expected:** the second run succeeds.
**Actual:** it failed identically. The first run had cached every failure as `null`, and the second
run read them back as valid "no reading" results.

**Root cause:** the cache stored both successes and failures with the same lifetime. A transient error
became permanent.

**Fix:** only successful reads are cached; a failure is retried on the next pass.

**Regression test:** cache tests assert that a failed read is not persisted.

---

## Shorter entries

<a id="bug-018"></a>
**BUG-018 — Model invented the contact instant.** Reported "contact at t=0.9 s" when the real contact
was at `t=1.4 s`. **Cause:** the frame timestamps were not included in the request, so the model
inferred them. **Fix:** instants are sent explicitly in the prompt text. **Test:** observation tests
assert the instants appear in the request payload.

<a id="bug-019"></a>
**BUG-019 — Model invented driver identities.** Reported "car 1, Verstappen" when car 1 in 2026 is
NOR, and produced "Monaco 2023 / Williams / Sargeant" for a 2026 Baku clip. **Cause:** identities
were being requested from a model that cannot read them reliably. **Fix:** identities come from the
**data** (FIA messages) or from **on-screen captions** read literally; the prompt forbids inferring
them. **Test:** prompt assertions plus the `rotulos` field tests.

<a id="bug-020"></a>
**BUG-020 — `.gitignore` patterns did not cover subdirectories.** `data/incidents/*.mp4` does not
match `data/incidents/sub/x.mp4`, so **3 MB of video were committed** — against the project's own
rule. **Cause:** the verification used a top-level file, which passed. **Fix:** `**` patterns, tracked
files removed from the index, verified with `git check-ignore`. **Test:** the verification command is
part of the release checklist.

<a id="bug-021"></a>
**BUG-021 — Benchmark printed the saving inverted.** Reported "saving: 99 %" when the true figure was
1 %. **Cause:** the comparison was expressed backwards. **Fix:** "the cheapest option costs 99 % of
the original (1 % saving)". **Test:** output-inspection during review.

<a id="bug-022"></a>
**BUG-022 — Discard warning claimed the wrong reason.** The warning said "identical coordinates" when
**241 of 247** discards were frozen positions. **Cause:** a single hard-coded message. **Fix:**
discards are grouped by artefact class and reported with counts. **Test:** the warning-content test.

<a id="bug-023"></a>
**BUG-023 — Quality experiment reported "no difference" when every run had failed.** With all 6
calls failing, the script printed *"no measurable difference in this sample"* — turning an outage into
a scientific result. **Cause:** the comparison ran before checking that data existed. **Fix:** an
explicit `NO DATA` outcome; partial results are flagged as partial. **Test:** run with an invalid
model name and assert the `NO DATA` path.

<a id="bug-024"></a>
**BUG-024 — `zip()` without `strict` in 9 places.** If the lists differ in length, `zip` truncates
**silently** and pairs the wrong items. **Cause:** the default behaviour. **Fix:** `strict=True`
everywhere; the suite passing proved all lengths did match. **Test:** the existing suite is the guard.

<a id="bug-025"></a>
**BUG-025 — Test doubles were physically impossible.** Seven tests failed because the fake data was
unrealistic: 1 m/s car speed (flagged as "frozen"), confused units, frozen samples 500 m apart, and a
track line sampled every 10 m creating an impossible 2 m threshold. **Cause:** the doubles were
written to make the code pass rather than to model the system. **Fix:** doubles rebuilt with correct
physics and units; in one case the **production code was right and the double was wrong**.
**Lesson:** a failing test is not automatically a code defect.

<a id="bug-026"></a>
**BUG-026 — Variable shadowing crashed report generation.** A local variable `d` used for the
race-data dict overwrote the `d` holding the observation data; the report crashed with
`'dict' object has no attribute 'no_determinable'` **at save time**, after a full analysis had been
paid for. **Fix:** renamed, with a comment explaining why. **Test:** the report-generation tests.

<a id="bug-027"></a>
**BUG-027 — Report skipped section numbers.** Sections went 3 → 6 when an optional section was
absent, because the numbers were hard-coded. **Fix:** a dynamic section counter.

<a id="bug-028"></a>
**BUG-028 — `track_status` has no `SessionTime` column.** The flag-timing feature assumed a column
that does not exist in that dataframe. **Fix:** use `Time`. **Test:** an integration test against a
session fixture.

<a id="bug-029"></a>
**BUG-029 — Improvement measurement overstated.** A retrieval improvement was reported as
"0.60 → 0.76" from a single run. Re-measurement across N=3 runs showed the effect is **not
monotonic**. **Fix:** the figure is published with its N and the non-monotonic behaviour is stated.
**Lesson:** a single measurement is not a metric. This is the defect that justifies the plan's rule
that metrics are re-measured, never estimated.

---

<a id="bug-030"></a>
### BUG-018 — The vision model invented the contact instant

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Fabrication |
| **Found by** | Acceptance vs ground truth |
| **Status** | Closed |

**What happened.** Asked when the contact occurred inside an incident clip, the model returned
**0.9 s**; the contact is at **1.4 s**. It answered with a number it could not have known rather than
declining.

**Why it matters.** A timestamp is the most reusable part of an observation: it is what a reader checks
against the footage, and what any later step would anchor to. A wrong instant is not a vague answer, it
is a **precise** wrong answer.

**Fix.** The report carries the instants the frames actually came from, and every claim has to name the
frame that supports it (`pruebas.verify_frame_claims`). The model is no longer the source of *when*.

**Regression test.** None specific to this case. Covered in spirit by the frame-claim verification
(`tests/test_pruebas.py`), which would flag a claim about an instant no frame shows.

---

### BUG-019 — The model invented driver identities

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Fabrication |
| **Found by** | Exploratory session |
| **Status** | Closed |

**What happened.** Given incident footage, the model named drivers. Identities are **not readable from
the pixels** at that resolution — it produced plausible names.

**Why it matters.** A named driver carries far more authority than "car 43", and a wrong one makes the
whole report unusable as evidence.

**Fix.** Identities come from the **FIA's own messages** (car numbers), never from the model. The
observation schema exposes car numbers as structured fields, and the report states the source of each
identity.

**Regression test.** None. The rule is structural (the model is not asked for identities), not asserted.

---

### BUG-020 — `.gitignore` patterns did not cover subdirectories

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Process / repository hygiene |
| **Found by** | Review |
| **Status** | Closed |

**What happened.** The globs were single-level (`data/incidentes/*.mp4`), so a file one directory down
was **not** ignored and **3 MB of video got committed**. Found by review, not by a tool.

**Fix, verified in the repository today.** The patterns carry the subdirectory wildcard:
`data/incidentes/**/*.mp4` (`.gitignore:46`). A single-level glob silently lets nested files in.

**Regression test.** None at the time. See `tests/test_repo_hygiene.py`, added in the 2026-10-13 audit,
which asserts that every media glob is recursive.

---

### BUG-021 — A benchmark printed the saving inverted

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Reporting |
| **Found by** | Output inspection |
| **Status** | Closed |

**What happened.** The script printed a **99 %** saving where the real figure was **1 %** — the
operands were the right way round but the sense was inverted.

**Why it matters.** It is a number nobody would question: it says the optimisation works spectacularly,
which is exactly what the author expected to see.

**Fix.** The comparison is computed once and both figures are printed (`A → B`), so an inverted ratio
cannot hide.

**Regression test.** None.

---

### BUG-022 — A discard warning claimed "identical coordinates" for frozen samples

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Reporting |
| **Found by** | Output inspection |
| **Status** | Closed |

**What happened.** Samples dropped for being stale were reported as *"identical coordinates"*. They were
not identical — the channel simply repeats its last known value, so the coordinates are **out of date**,
not equal.

**Why it matters.** The message is the evidence a reader uses to judge the discard. Saying "identical"
sends them looking for a sensor fault that does not exist.

**Fix.** The wording now names the real condition (a repeated value from an earlier instant).

**Regression test.** None.

---

### BUG-023 — A quality experiment reported "no difference" when every run had failed

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Reporting / measurement |
| **Found by** | Log reading |
| **Status** | Closed |

**What happened.** A comparison printed *"no measurable difference"* while **every call in both arms had
failed**. An outage was published as a finding.

**Why it matters.** The wrong conclusion was the *reassuring* one — which is why it survived.

**Fix, verified in the code today.** Count the valid measurements first and abort with a distinct
message when there are none. `tests/test_cache_vision.py` and `cache_vision.py` carry the rule that a
failure is never cached as a result.

**Regression test.** `tests/test_cache_vision.py` — a failure must not become a stored answer.

---

### BUG-024 — `zip()` without `strict` in 9 places

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Robustness |
| **Found by** | Static analysis |
| **Status** | Closed |

**What happened.** Nine `zip()` calls joined sequences that must be the same length. `zip` stops at the
shorter one without a word, so a truncated list silently pairs the wrong values.

**Why it matters.** In a pipeline built on "which frame supports this claim", a mispaired value is a
**wrong attribution**, not a missing one.

**Fix, verified in the code today.** `strict=True` on the pairs that must match (7 call sites in `src/`).

**Regression test.** None. `strict=True` raises at the point of use, which is itself the guard.

---

### BUG-025 — Test doubles were physically impossible

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Test quality |
| **Found by** | Suite review |
| **Status** | Closed |

**What happened.** A fake car travelled at **1 m/s** and some values carried the wrong units. The tests
passed because the double agreed with the code, not with physics.

**Why it matters.** A test double that cannot exist exercises a code path that cannot happen, and gives
the suite a green tick it has not earned.

**Fix.** Doubles were rebuilt to plausible values, and the real object's shape is checked once before
writing a double.

**Regression test.** None.

---

### BUG-026 — Variable shadowing crashed report generation

| Field | Value |
|---|---|
| **Severity / Priority** | Low / P3 |
| **Type** | Implementation |
| **Found by** | System test |
| **Status** | Closed |

**What happened.** An inner binding shadowed an outer variable, and the report generator failed at the
end of a run — after doing all the work.

**Fix.** The binding was renamed.

**Regression test.** The report generation is exercised end to end by `tests/test_informe_pdf.py`.

---

### BUG-027 — The report skipped section numbers (3 → 6)

| Field | Value |
|---|---|
| **Severity / Priority** | Low / P3 |
| **Type** | Reporting |
| **Found by** | Output inspection |
| **Status** | Closed |

**What happened.** Sections were numbered from a fixed list, so when a section was absent the numbering
jumped from **3 to 6**. The document is evidence; broken numbering makes it look careless.

**Fix, verified in the code today.** Dynamic numbering — `case_file.py:219` carries the rule and the
reason: *"si no hay articulos ni precedentes, las secciones no deben saltar del 3 al 6"*.

**Regression test.** `tests/test_smoke.py` asserts the sections are numbered consecutively.

---

### BUG-028 — `track_status` has no `SessionTime` column

| Field | Value |
|---|---|
| **Severity / Priority** | Low / P3 |
| **Type** | API misuse |
| **Found by** | Integration test |
| **Status** | Closed |

**What happened.** Code assumed `SessionTime` on the track-status frame. That frame does not have it, so
the join failed — on a frame that looked like every other one.

**Why it matters.** A library's frames are not uniform; assuming a column exists works until it does not.

**Fix, verified in the code today.** `incidents.py:101` refuses to proceed unless the columns are
present (`"SessionTime" not in d`), instead of failing later on an empty result.

**Regression test.** None specific.

---

### BUG-029 — An improvement was overstated (0.60 → 0.76 with N = 3)

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Measurement |
| **Found by** | Re-measurement |
| **Status** | Closed |

**What happened.** A retrieval improvement was published as *0.60 → 0.76* from a single pass. Re-run over
three fresh passes it gave **0.72–0.80 (mean 0.76)**, and the same change **lost a different case** in
two of the three.

**Why it matters.** A single pass reading is a lucky draw that then becomes the headline.

**Fix.** Metrics with an LLM in the path are reported with **mean, range and N**, and gains and losses
are listed separately instead of one net delta.

**Regression test.** None — it is a reporting convention, documented in `docs/hallazgos_evaluacion.md`.

---

### BUG-030 — API accepted an empty message and spent a provider call on it

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Input validation |
| **Found by** | **Writing the API contract tests** (the Postman collection's negative case) |
| **Environment** | `POST /chat`, any client |
| **Status** | Closed |

**Steps to reproduce**
1. `POST /chat` with `{"message": ""}`.
2. Observe the response.

**Expected:** `422` — the contract rejects it.
**Actual:** `200`, and the request was forwarded to the agent: **a provider call and a trace were
spent on a question nobody asked**. A whitespace-only message (`"   "`) behaved the same way, because
`min_length` would have checked the size, not the content.

**Evidence:** `ChatRequest.message` was declared as a bare `str`.

**Root cause:** the request model was written to describe the *happy path* only. Validation was
implicitly assumed to be the client's job.

**Fix:** `min_length=1` plus a validator that strips and rejects blank content.

**Regression test:** `tests/test_api_contract.py::test_un_mensaje_vacio_no_llega_al_agente` and
`::test_un_mensaje_de_solo_espacios_tampoco`.

---

<a id="bug-031"></a>
### BUG-031 — HITL decision was a free-form string

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Input validation |
| **Found by** | API contract test (boundary on the enum) |
| **Environment** | `POST /approve` |
| **Status** | Closed |

**Steps to reproduce**
1. `POST /approve` with `{"thread_id": "...", "decision": "quizas"}`.
2. Observe the response.

**Expected:** rejected — the endpoint is defined for `approve` / `reject` / `edit`.
**Actual:** accepted as a string. A client typo (`"aprobe"`) would reach the graph, which then had to
decide what to do with an unknown instruction — and the failure would surface **later**, in a resumed
state, far from its cause.

**Root cause:** `decision: str` with the valid values written only in the field **description**, where
nothing enforces them.

**Fix:** `Literal["approve", "reject", "edit"]`, so the error is raised at the door and the OpenAPI
schema documents the enum.

**Regression test:** `tests/test_api_contract.py::test_la_decision_de_aprobacion_tiene_valores_cerrados`.

> **Why this matters more than it looks.** This is the endpoint a human uses to approve an automatic
> verdict. A silent mis-approval here is a *human signature on a machine's conclusion* — the exact
> failure the HITL mechanism exists to prevent.

---

<a id="bug-032"></a>
### BUG-032 — Feedback value unbounded; out-of-range scores reached the dashboard

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Input validation |
| **Found by** | API contract test (range boundary) |
| **Environment** | `POST /feedback` |
| **Status** | Closed |

**Steps to reproduce**
1. `POST /feedback` with `{"trace_id": "...", "value": 7}`.
2. Observe the response, then the Langfuse score.

**Expected:** rejected — the contract is 👍 (1) / 👎 (0).
**Actual:** accepted. The value is written as a `score` against the trace, so a 7 or a −3 **pollutes
any average computed later** — and a quality dashboard that cannot be trusted is worse than no
dashboard.

**Root cause:** `value: float` with no range and no closed set.

**Fix:** a validator accepting only `0` or `1`.

**Regression test:** `tests/test_api_contract.py::test_el_feedback_solo_admite_dos_valores`.

---

<a id="bug-033"></a>
### BUG-033 — Regenerating a report into its own folder crashed on `SameFileError`

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Usability / robustness |
| **Found by** | **An accessibility test, by accident** — the test generated the strip inside the destination folder |
| **Environment** | `guardar(expediente, destino=...)` when `tira` already lives in `destino` |
| **Status** | Closed |

**Steps to reproduce**
1. Generate a report into a folder.
2. Re-run the generation with the frame strip already present in that folder.

**Expected:** the report is rewritten with the new content.
**Actual:** `shutil.SameFileError` — the copy step does not tolerate the source and the destination
being the same file.

**Evidence:** the failure surfaced while writing an *accessibility* test, which is a good reminder
that test types do not respect their own boundaries.

**Root cause:** `shutil.copy2(tira, carpeta / tira.name)` was written assuming the strip always comes
from a temporary path.

**Why it matters:** the scenario is not exotic — it is *regenerating a report you have already
generated*, which is exactly what happens when a defect is fixed and the report is reissued. A report
that can be written once but not rewritten is a report that cannot be corrected.

**Fix:** copy only when the resolved paths differ.

**Regression test:** `tests/test_smoke.py::test_la_prueba_del_informe_tiene_texto_alternativo_que_describe`
generates the strip inside the destination, which exercises the guard.

---

<a id="bug-034"></a>
### BUG-034 — The PDF silently replaced its evidence image with a placeholder

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Data integrity / silent degradation |
| **Found by** | Writing the PDF test (the strip was not in the destination folder yet) |
| **Environment** | `expediente_a_pdf()` when the frame strip lives outside the report folder |
| **Status** | Closed |

**Steps to reproduce**
1. Generate the frame strip outside the report folder.
2. Build the PDF into a folder that does not contain that strip.
3. Open the PDF.

**Expected:** the frame strip is embedded — it is the report's evidence.
**Actual:** the PDF was produced **successfully**, with the sentence
`[falta la imagen: tira de fotogramas]` where the evidence should be. **No error, no warning, a valid
PDF, and a report that no longer proves anything.**

**Evidence:** the image path in the Markdown is relative to the report folder, but the renderer only
looked there. Measured: the same document embedded **1 image** when the strip happened to be in place
and **0** when it was not.

**Root cause:** the renderer resolved the image against a single directory and had a *graceful*
fallback — which is exactly what made it dangerous. A hard failure would have been noticed
immediately; a placeholder in a valid document is invisible.

**Why this is High and not Medium:** the artifact's entire purpose is to carry evidence. A report that
silently drops its own proof while looking complete is the same failure class as BUG-001 (an empty
model response read as "nothing found") — **a defect disguised as a result.**

**Fix:** the renderer accepts fallback locations, and `expediente_a_pdf` copies the strip into the
report folder (reusing the BUG-033 guard, so it does not crash when the strip is already there). The
report and its evidence now travel together.

**Regression test:** `tests/test_informe_pdf.py::test_el_pdf_incluye_la_tira_de_fotogramas`, which
counts embedded images rather than checking that a file exists.

> **A note on how this was found.** The first version of this test passed a manual `/XObject`
> traversal and reported 0 images even when the image *was* embedded — reportlab wraps it in a Form
> XObject. So the test failed, the probe said the image was there, and the disagreement is what
> exposed the real bug underneath: the image was present in one path and missing in another. **A test
> that fails for the wrong reason can still be the reason a real defect is found** — provided the
> discrepancy is investigated instead of the assertion being relaxed.

---

<a id="bug-035"></a>
### BUG-035 — The evaluation reported 0 % car coverage because it only searched the summary

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | **Measurement defect** — a bug in the instrument, not in the product |
| **Found by** | Reading the real model output instead of trusting the number |
| **Environment** | `scripts/evaluar_steward.py`, dimension 3 |
| **Status** | Closed |

**Steps to reproduce**
1. Run the evaluation against the labelled clips.
2. Read the "cars involved" dimension.

**Expected:** the system identifies the cars the FIA named.
**Actual:** **0 % coverage** — reported as a finding about the product.

**What was really happening:** the system had written
`"Alpine azul/rosa con dorsal 43 (Franco Colapinto), cámara onboard"` — **the number 43 was there**.
The evaluation extracted car numbers from the model's prose summary only, and never from the
structured `coches_implicados` field where the model actually puts them. Measured after the fix:
**42 % coverage**, not 0 %.

**Root cause:** the extractor was written against an assumption about *where* the model puts the
numbers, rather than against the model's real output.

**Why this one matters more than its severity suggests:** a defect in the product makes the product
wrong. A defect in the *evaluation* makes every future decision wrong, and it does so **while looking
like data**. This one would have been published as "the system cannot identify cars" — a false
weakness, which is the mirror image of the false confidence this project spends its time hunting.

**Fix:** extract from the structured field *and* the prose. The test that pins it
(`test_los_coches_tambien_se_leen_del_resumen`) already existed for the prose case; the structured
case was the one nobody had thought about.

**Regression test:** `tests/test_evaluar_steward.py` (car coverage from both sources).

> **The general lesson, and it is the same one as BUG-025 and BUG-014 from the other side.** Every
> defect in this register that was about *the product* was found by testing the product. This one was
> found by **checking the checker** — reading the raw output instead of the computed table. A number
> that agrees with your expectation gets accepted; a number that surprises you is the only one worth
> opening the file for.

---

<a id="bug-036"></a>
### BUG-036 — The evidence check blamed the model for claims it never made

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P2 |
| **Type** | Reporting / attribution |
| **Found by** | **Reading the rendered report**, not the code |
| **Environment** | `verify_frame_claims`, first run against a real expediente |
| **Status** | Closed |

**Steps to reproduce**
1. Run the evidence check on a real case.
2. Read the "one proof per claim" table in the report.

**Expected:** the table lists what the model claimed and whether a frame supports it.
**Actual:** **6 of 9 rows were not claims at all.** They read `trompo o giro`, `polvo o humo`,
`cruzado en pista` — labels that `taxonomy.consecuencias()` derives from the model's prose and that
`vision.py` appends to the same `indicios` list. The report presented them as **"no supportable
claims"**, attributing to the model six assertions it had never made.

**Root cause:** two different kinds of thing share one field. The model's own indications and the
signals derived from its prose both live in `indicios`, and the new check treated every entry as a
claim.

**Why it is worth an entry.** The report was not wrong about the frames — it was wrong about **who
said what**. In a forensic document, misattributing a statement is a serious defect on its own: the
reviewer would go looking for six claims to disprove, and none of them exist. It is the same family as
BUG-008 (the report contradicting itself) — the document saying something the system does not mean.

**Fix:** the check recomputes the derived labels and excludes them, so only the model's own claims are
tested.

**Regression test:** `test_pruebas.py::test_las_etiquetas_derivadas_no_cuentan_como_afirmaciones_del_modelo`,
which uses a **real label** from the taxonomy vocabulary — if the vocabulary changes, the test fails
so someone has to look.

> **How it was found, because it matters.** The code was correct by its own logic and all its tests
> passed. It took **reading the generated table** to see that the rows were labels. The lesson is the
> same as BUG-035 from the other direction: test the output a human will read, not only the function
> you just wrote.

---

<a id="bug-037"></a>
### BUG-037 — The spending ceiling did not bound spending: one call could exceed it 4.8×

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Cost control / silent overspend |
| **Found by** | Writing the cost regression test (the roadmap's D-3 item) |
| **Environment** | `Presupuesto` in `vision.py`, any analysis |
| **Status** | Closed |

**Steps to reproduce**
1. Run an analysis with the default ceiling of `$0.05`.
2. Let a single call consume its full output budget (`max_tokens_salida = 16 000`).

**Expected:** the ceiling of `$0.05` bounds the analysis.
**Actual:** the ceiling was checked **before** each call, but it only looked at **what had already been
spent** — never at what the next call *could* spend. A single call producing its full 16 000 output
tokens costs, at the model's prices:

| Model | One call, worst case | vs the `$0.05` ceiling |
|---|---|---|
| `kimi-k3` | **$0.2400** | **4.8×** |
| `grok-4.7`, `qwen3.8-max` | $0.0960 | 1.9× |
| `glm-5.3` | $0.0704 | 1.4× |

**Measured over the whole price table: one single call could exceed the ceiling with 13 of the 31
models.** The mechanism was called a spending ceiling and did not bound spending.

**Evidence:** `agotado()` was `if self.gastado_usd >= self.max_usd`. With `gastado_usd = 0` on the
first call, it always returned `None` — the guard could not fire before the first (and most expensive)
call under any circumstances.

**Root cause:** two budgets that were supposed to constrain each other were **independent numbers**.
`max_usd` was in dollars and `max_tokens_salida` was in tokens, and nothing tied one to the other. The
dollar ceiling could not see the token budget, and the token budget did not know what a token cost.

**Why High and not Medium:** the project's own README states the cost per analysis as a measured
figure ($0.0003–$0.0015). With this defect, a change of model or a longer output could multiply the
real cost by **two orders of magnitude** while the guard reported that everything was under control.
A wrong number that a guard certifies is worse than no guard.

**Fix:** two changes, both needed.
1. `agotado(coste_peor_caso)` — the pre-call check now includes the worst case of the call about to be
   made, not only what was already spent.
2. `tokens_asequibles(modelo)` — the token limit is **derived from the money that remains**, so the two
   budgets are linked. It subtracts the estimated input cost as well: counting only the output would
   leave the total slightly over the ceiling — the same error, committed by the fix itself.

**Regression test:** `tests/test_presupuesto.py`, with **one case per model in the price table** (31
parametrised cases). Adding a more expensive model tomorrow shows up as a new failing case rather than
slipping through an example list.

> **How it was found, and the honest note.** The task was "add a cost regression test" — a roadmap item
> that looked like bookkeeping. Writing the assertion (`cost ≤ ceiling`) is what made the defect
> visible: the test failed on the first run, against code that had been in place for weeks and had
> never complained. **The roadmap asked for the test because "a project that watches its cost with a
> test proves it; one that promises it in the README does not"** — and the test found something on day
> one. This is the fourth defect in this register found by building the instrument rather than by
> testing the product (see BUG-035, BUG-036).

---

<a id="bug-038"></a>
### BUG-043 — The detector crashed at the very end when given a relative output path

| Field | Value |
|---|---|
| **Severity / Priority** | Medium / P3 |
| **Type** | Usability / misleading failure |
| **Found by** | Running it against the Singapore sprint with `--salida data/outputs/...` |
| **Environment** | `scripts/detectar_incidentes.py` |
| **Status** | Closed |

**Steps to reproduce**
1. `uv run python scripts/detectar_incidentes.py --year 2026 --gp Singapore --sesion Sprint --salida data/outputs/x.json`
2. Read the end of the output.

**Expected:** the report path, printed.
**Actual:** `ValueError: 'data\outputs\x.json' is not in the subpath of 'C:\...\F1'` — the script dies
**after** writing the report.

**Root cause.** `destino = args.salida or (...)` kept a relative `Path` when `--salida` was relative,
and `destino.relative_to(RAIZ)` compares a relative path against an absolute one.

**Why it matters more than it looks.** The traceback comes *after* the work and *after* the file is on
disk. Anyone reading the run concludes it produced nothing, and re-runs it — or worse, believes the
detector is broken when the output is sitting there. A failure that hides a success is worse than a
clean failure.

**Fix.** Resolve `--salida` to an absolute path, and use `relative_to` only when the destination really
is inside the repo (a path outside is legitimate and must not be able to kill the script over a message).

**Regression test:** covered by the script's own runs; no unit test (it is a CLI path-handling bug, and
the fix is one line with the reason written next to it).

---

### BUG-042 — The classifier's vocabulary was declared bilingual and was, in practice, English-only

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Coverage / silent miss |
| **Found by** | Measuring classification against 45 real decisions (`scripts/evaluar_clasificacion.py`) |
| **Environment** | `taxonomy.CATEGORIAS` — every category the report assigns |
| **Status** | Closed |

**Steps to reproduce**
1. `uv run python scripts/evaluar_clasificacion.py` — classifies the **45 real decisions** in the corpus.
2. The input is a **physical description in Spanish** (what the vision model writes); the label comes
   from the **FIA's own filing title** (`doc_id`), not from the text being classified.
3. Read the accuracy.

**Expected:** the taxonomy's own comment says *"vocabulario en los DOS idiomas: el modelo de vision
responde en espanol"* — so a Spanish description is its designed input.
**Actual: 4 of 45 (9 %).** Only `causing_a_collision` had Spanish aliases; the other **eight**
categories recognised English only.

**Measured, per category (before):**

| Category | Before |
|---|---|
| causing_a_collision | 3/11 (27 %) |
| red_flag_compliance | 1/2 (50 %) |
| pit_lane_speeding, leaving_track_gaining_advantage, ignoring_blue_flags, unsafe_release, impeding, overtaking_under_yellow, pu_elements | **0 %** |

**Root cause.** The aliases were written from the **official English documents**, and the one category
that had Spanish was the one exercised by the three clips. The rest had never met a Spanish input.
The failures are concrete and visible in the output — the description is right and the alias misses it:

| The description said | The alias expected |
|---|---|
| "se **tocaron** las ruedas" | `toc[oó] (las )?rueda` — singular only |
| "entran en **contacto**" | *(deliberately excluded)* |
| "**banderas azules**" | `blue flag` |
| "**carril de boxes** a 85,9 km/h" | `pit lane speeding` |
| "se **salió de la pista** con ventaja" | `off track.*advantage` |
| "se **interpuso**… le **dificultó** el avance" | `impedir`, `obstruir` |

**Fix.** Add the **Spanish term for the same concept the English alias already covered** — not invented
vocabulary, but completing what was declared and never implemented. Plus two real regex bugs: the
singular-only `toc[oó] … rueda`, and excluding `contacto` — an exclusion that is no longer needed
because `NEGACION` strips the negated span *before* classifying.

**Measured, after:** **42/43 (98 %)** on cases with a real observation (42/45 = 93 % counting the two
in which the model replied that it had no information — those are a generation failure, not a
classification one, and are reported separately rather than folded into the score).

> **The after-number is optimistic and is labelled as such.** The aliases were derived from this set.
> It is validated on a **second, independently generated** set (`--conjunto b`, a different prompt),
> measured without touching anything afterwards.

**Regression test:** `tests/test_taxonomy_idiomas.py`.

---

### BUG-041 — 40 appendix chunks carried a false sub-article number, and the answer cited it

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Data integrity / **false identifier** |
| **Found by** | Reading the chunk ids of the glossary while auditing the corpus |
| **Environment** | `ingest.SUB_ARTICLE_RE` → the corpus, every answer that cites those chunks |
| **Status** | Closed |

**Steps to reproduce**
1. Build the corpus and the index.
2. Ask `"Front floor assembly mounting brackets Survival Cell"` — text from Appendix C18.
3. Read the citation printed with the answer.

**Expected:** `Art. C18` — the appendix it actually comes from.
**Actual:** **`Art. C12.2.7 | p. 244`**. The text is the C18 components table; the citation names a
different article, and the page contradicts the article number too.

**Root cause.** Appendix C18 is a **table**: each row carries, in a column, the number of the article
that defines that component, and that number sits **alone on its line**. The sub-article regex
(`^([A-F]\d+(?:\.\d+)+[a-z]?)\s*$`, MULTILINE) reads such a line as a sub-article **header**. So
**40 glossary chunks** were labelled `C12.2.7`, `C13.7.1`, `C10.4`, `C9.5`… — numbers that belong to
other articles entirely.

**Why it mattered — a false id is worse than a missing one.** It is retrievable, so it ranks and
displaces correct chunks, and nothing in the output looks broken. Measured on the query above: the
top two results were both appendix tables wearing another article's name. A reader who checks
"Art. C12.2.7" against the regulation finds different text, and the page number is incoherent with the
article — the one signal that something is wrong, and it only exists because the citation includes the
page.

**Fix.** A sub-article number is only accepted if it **belongs to the article being chunked**:
`m.group(1).startswith(f"{article}.")`. Deterministic, and it does not depend on guessing the shape of
the text — if the number is not the article's own, it is not its sub-article. Measured after: **0 false
sub-articles** (was 40), corpus 1712 → 1672 chunks (those 40 labels were also forcing extra splits),
0 duplicate ids.

**Regression test:** `tests/test_ingest.py::test_ningun_chunk_tiene_un_sub_articulo_que_no_sea_suyo`,
asserted over the real `chunks.jsonl` — the confusion only appears once the splitter runs on the
actual PDFs.

---

### BUG-040 — The regulation's glossary defines its terms, but none of them could be retrieved

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Retrieval quality / unusable content |
| **Found by** | Measuring the *rank* of the chunk that defines the term |
| **Environment** | `ingest.chunk_regulation` → the corpus, `C18` (definitions) |
| **Status** | Closed |

**Steps to reproduce**
1. Build the corpus and the index.
2. Ask `"deck height"` — a term the regulation defines verbatim.
3. Look at where the chunk that **contains that definition** lands.

**Expected:** the definition, near the top. It is a dictionary entry for the exact term asked.
**Actual:** the chunk (`C18:root:p196`, 2664 chars) **did not appear in the top 40.**

**Root cause.** `C18` is a **dictionary**: it defines 138 terms. Chunked by length (2400–3100 chars),
each chunk carried **~2.9 definitions**, and the "Deck Height" chunk also covered **11 other topics**.
The definition was present but diluted to 1 of 12 subjects, so it never ranked.

**Measured, before and after:**

| Query | Defining chunk | Rank before | Chunk after |
|---|---|---|---|
| `journal bearing diameter` | `C18:root:p199` (3131 chars) | 4 of 40 | own 107-char chunk |
| `deck height` | `C18:root:p196` (2664 chars) | **outside the top 40** | own 107-char chunk, with Drawing 6 |

**Fix.** A glossary is chunked **by definition**, not by length (`ingest.split_definitions`). The split
is deterministic — every definition starts with `“Term”:` — and requires the definitions to cover ≥75%
of the text, so ordinary prose that happens to quote something once is left alone. Corpus: 1581 →
**1712 chunks**, **200 standalone C18 definitions**.

**Regression test:** `tests/test_ingest.py` (`test_un_glosario_se_trocea_por_definicion`,
`test_la_prosa_no_se_trocea_por_definicion`, `test_una_sola_definicion_no_basta`,
`test_el_troceado_no_pierde_texto`).

> **This corrects an earlier conclusion of mine.** I had written that indexing the drawings' map
> "adds nothing to retrieval, because the definitions are already in the corpus". The first half was
> true — the text was there. The conclusion was not: **being in the corpus is not the same as being
> retrievable.** What matters is the *rank*, and the measurement is what caught it.

---

### BUG-039 — 390 of 1581 chunks shared a `chunk_id`, and the retrieval dropped them silently

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Data integrity / silent loss |
| **Found by** | Tracing why one query returned a drawing and another did not |
| **Environment** | `ingest.chunk_regulation` → the corpus, and every retrieval on top of it |
| **Status** | Closed |

**Steps to reproduce**
1. Build the corpus: `uv run python -m src.project1_virtual_steward.ingest`.
2. Count the chunk ids: 1581 chunks, **1252 unique ids, 61 ids repeated**.
3. Ask for `"deck height"` and for `"journal bearing diameter"` — the *same* `chunk_id`
   (`reg_2026_C_20:C18:root:1`) comes back in both, once **with** a drawing attached and once
   **without**.

**Expected:** a chunk id identifies one chunk. The same id cannot carry two different payloads.
**Actual:** it can. **390 of 1581 chunks (25%) shared an id with another chunk.** The worst:
`C18:root:1` was **63 different chunks** — the glossary, which spans 63 pages.

**Root cause.** The id was `{doc}:{article}:{sub or 'root'}:{part_idx}`, and the splitting loop is
**per page**: a page that does not repeat the article header is attributed to the last article seen.
So a long article produced one block *per page*, each with `part_idx = 1` and the same label — 63
blocks, one id. Sub-articles whose text runs across pages collided the same way (`B2.5.2` × 3).

**Why it mattered — and it is not cosmetic.** The retrieval de-duplicates by id:

```python
if chunk_id in seen:
    continue      # hybrid_retriever.py
```

**Chunks sharing an id are dropped silently.** The first one wins, and the rest — which may be the
relevant ones — never reach the reranker or the answer. On top of that, an exact-article search
computed `exact_ids = {doc.metadata["chunk_id"] ...}` and then flagged as `exact_match` **every**
chunk sharing that id, so citing `C18` marked all 63 as an exact hit.

**Fix.** The id now carries the page and a per-document sequence:
`{doc}:{article}:{sub or 'root'}:p{page}:{part}:{seq}`. Measured after the fix: **1581 chunks, 1581
unique ids, 0 duplicates.**

**Regression test:** `tests/test_ingest.py::test_los_chunk_id_son_unicos`.

**Note on how this was found.** It was not a search for id hygiene — it was an attempt to explain a
*one-of-three* result in a drawing-retrieval test. The anomaly ("the same id, with and without a
drawing") was the thread that led to the corpus. **The wrong number was the useful signal.**

---

### BUG-038 — 3 of 4 tools analysed a different race than requested, silently

| Field | Value |
|---|---|
| **Severity / Priority** | High / P1 |
| **Type** | Data integrity / wrong subject |
| **Found by** | Writing the telemetry tests (the D-7 coverage debt) |
| **Environment** | `stint_degradation`, `session_results`, `list_drivers` |
| **Status** | Closed |

**Steps to reproduce**
1. Ask any of the three tools above for `gp="Spa"` — the name everyone uses for the **Belgian** GP.
2. Read the result.

**Expected:** the Belgian GP, or an error.
**Actual:** **the Spanish Grand Prix.** `FastF1` does fuzzy matching and does not fail: it logs
`Correcting user input 'Spa' to 'Spanish Grand Prix'` and loads it. The numbers returned are correct
**for that race**, so nothing looks wrong. Only the name correction reveals it.

**Measured, on the real library:**

| Requested | Loaded | Warning emitted? |
|---|---|---|
| `Spa` | **Spanish Grand Prix** | yes |
| `zzz` | **Italian Grand Prix** | yes |
| `Circuito Que No Existe` | **Japanese Grand Prix** | yes |
| `Italy` | Italian Grand Prix *(correct)* | yes |
| `Monza`, `Silverstone`, `Baku` | correct | **no** |

**Scope, stated precisely.** `compare_telemetry` **already handled this** — the warning was built and
surfaced there. The defect is that **the other three tools did not**. Depending on which tool the
model happened to call, it would answer about a race nobody asked for, with no signal.

> **A correction to this entry's own first draft.** The initial investigation searched for
> `_GP_CORRECTIONS` and `aviso_gp` and concluded "the mechanism exists and nobody calls it". That was
> **wrong**: the public function is named `gp_correction`, and `compare_telemetry` calls it. The wrong
> search terms nearly produced a defect report that overstated the bug by 4×. The real scope was found
> by testing each tool and reading what it returned — not by grepping.

**Root cause:** the same fix was applied at one call site and not at the other three. Four tools
sharing a concern, one of them remembering it.

**Why High:** the wrong-subject failure is silent by construction. Every number is internally
consistent; only the race is wrong. A reviewer reading "Verstappen's fastest lap at the Spanish GP"
has no way to know the question was about Spa.

**Fix:** one shared `aviso_de_gp()` helper, used by all four tools (and `compare_telemetry` was
refactored onto it, so there is a single implementation rather than two).

**Design decision, and it is deliberate:** the tools **warn but do not refuse**. The system cannot
distinguish a correct correction (`Italy` → Italian GP) from a wrong one (`Spa` → Spanish GP) — both
emit the same warning. Refusing would break legitimate use; accepting in silence was the defect.
Saying which race was loaded is what can actually be done, and it is what is now done.

**Regression test:** `test_telemetry_sesion.py` asserts that **all four** tools warn for `Spa`, that
the warning names the race actually loaded, and that a correct name (`Monza`) produces **no** warning —
a warning that always fires is noise and gets ignored.

---

## What this register demonstrates

| The role asks for | This register shows |
|---|---|
| Clear, reproducible defects with diagnostic evidence | 29 entries with steps, expected/actual, and the log line or measurement that proved it |
| Defect lifecycle ownership | Every entry has root cause, fix, and a named regression test |
| Triage and prioritisation | Severity and priority assigned separately, with risk-based reasoning in the plan |
| Communicating to technical and non-technical readers | Root cause in engineering terms, impact in product terms |
| Attention to detail | Six of the 29 are **reporting** defects — the system was right and the report lied |
| Testing AI-driven features | The highest-severity defects are AI failure modes: fabrication, silent failure, misattribution |
