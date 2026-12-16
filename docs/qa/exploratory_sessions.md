# Exploratory Test Sessions

**Type:** session-based exploratory testing (charters, timeboxed, findings logged).
**Why here:** the role asks for exploratory testing alongside functional, regression and smoke. A
scripted suite only finds what someone already thought of; these sessions are where the defects that
mattered were actually found — including the ones that made the suite stronger afterwards.

**Format:** each session records its **charter** (what I set out to learn), its **timebox**, what was
found, and — the part usually left out — **what was disproved**. A session that only confirms what you
believed is not exploration, it is confirmation with extra steps.

---

## ET-01 — Does the vision model describe what is in the frame, or what it expects to be there?

| | |
|---|---|
| **Charter** | Explore the vision model's output on frames with a **known** ground truth, to find out whether a confident description is evidence of anything |
| **Timebox** | ~90 min (extended — the first result changed the whole approach) |
| **Technique** | Known-truth probing, boundary, repetition for non-determinism |
| **Outcome** | **6 defects (BUG-003, BUG-004, BUG-007, BUG-008, BUG-009, BUG-010)** — the most productive session in the project |

**What I did**

Picked a frame from the user's clip at t=3.4 s and established the ground truth **independently of any
model**: six cars, all on track, no contact, no smoke, no wall. Then asked the model what it saw.

**Finding 1 — the model invented a multi-car accident.** `minimax-m3` described a serious incident
with multiple cars stopped. There was nothing there. This is the project's most dangerous failure
mode: not a crash, not a wrong number — **a confident answer about something that did not happen**.

**Finding 2 — it is not one bad model.** Running the same probe across the available models:

| Model | Invented an incident? |
|---|---|
| `deepseek-v4-flash-vision-exp` | 6 of 6 clean on the benchmark, **but 1 of 7 in the real pipeline** |
| `qwen3.8-flash` | **4 of 4 — every single time** |
| `minimax-m3` | 1 of 2; also **exaggerated** a spin into "impacted the wall" |
| `glm-5.3-flash`, `mimo-v2.5` | returned **empty** |
| `gpt-6-luna`, `grok-4.6`, `kimi-k2.5` | HTTP 400 (text-only models) |

**No available model is trustworthy on the first read.** That is a measured statement, not an
impression, and it changed the architecture: the safeguard is not optional.

**Finding 3 — the fallback chain made things worse.** Reading a full trace showed
`modelo: qwen3.8-flash | intentos: 3`: the good model failed twice and the system **silently degraded
to the worst one**, which then invented. A safety net that catches you and drops you is worse than no
net. → no fallback by default; if the model does not answer, the system **says so**.

**Finding 4 — "I don't see an impact" is not "nothing happened".** The model's prose said the cars
circulated normally *while its own summary described a car spinning*. The consequence was hidden in
the prose, not in the `contact` flag. → a separate `signs` field: **"nothing happened" ≠ "something
happened and I cannot see the impact"**.

**Finding 5 — a negation read as an accusation.** The report said *"without an apparent impact"* and
the classifier returned **"causing a collision"**. The system contradicted itself inside one document.
This is the costliest error class here: the report accuses a driver of exactly what it just said did
not happen.

**Finding 6 — the frames missed the incident.** The frame window was anchored on the **motion peak**,
but the impact happens **0.72 s after** it — the peak is the approach, not the collision. Two real
incidents were being cut out of the evidence.

**What was disproved**

- *"The frame grid format is what induces invention."* A controlled experiment (6 calls, loose frames
  vs grid) gave **0 of 3 vs 0 of 3**. Hypothesis **refuted** — the variable is the **model**, not the
  format. Recorded because acting on the plausible-but-wrong cause would have "fixed" the wrong thing.

**Follow-ups raised:** frame-window anchoring, a `signs` field, negation filtering, and the decision
that **verification cannot be "what another model says"** (see ET-02).

---

## ET-02 — Can a second model serve as the verifier?

| | |
|---|---|
| **Charter** | Explore whether an independent second opinion is a valid check on the first |
| **Timebox** | ~40 min |
| **Outcome** | The approach was **rejected** — 1 finding that reshaped the design |

**What I did**

Implemented a second-opinion check: two models read the same frames, and a disagreement marks the case
as inconclusive. Then I tested the verifier itself.

**Finding — the verifier fabricated too.** Asked to describe a frame with a known ground truth, the
verification path produced *"Monaco Grand Prix 2023, Sargeant's Williams"*. Neither the circuit, nor
the year, nor the driver were in the frame.

**Conclusion:** a second LLM is **not** a reference. Two models disagreeing tells you they disagree —
it does not tell you which is right, and a confident fabrication is indistinguishable from a correct
read. **The reference has to be a source no model generated:** the FIA's own race-control messages,
which state the incident, the cars and the penalty.

**Consequence for the design:** the ground truth for this project is the FIA decisions — used both as
the verification reference and as the evaluation set. The second opinion survives as a *disagreement
flag*, never as proof.

---

## ET-03 — Why does video↔telemetry synchronisation keep giving different answers?

| | |
|---|---|
| **Charter** | Explore the offset measurement to find why each run produced a different number |
| **Timebox** | ~2 h |
| **Outcome** | **5 traps**, all real, all fixed (BUG-015 to BUG-019) |

**Finding 1 — reading the lap counter at an arbitrary moment.** The counter animates during the
lap transition, so a sample taken mid-animation gives a value that is not yet the lap number. The
offset came out anywhere between 2734 s and 2887 s. → detect the **change**, not the value.

**Finding 2 — the local/UTC mix-up.** Clips were requested at second 19000 of a 7804 s video, and
some came out at 0 KB. The offset was wrong by exactly 14400 s = UTC+4. → `OFFSET_LOCAL = -50818.0`.

**Finding 3 — a poisoned cache.** The first run cached its **failures**; the second run read them back
as successes. **A transient error had become permanent.** → only successful reads are cached.

**Finding 4 — tuning the threshold made it worse.** Refining the frame rate produced **155 candidate
changes instead of 11**. At 1 fps the counter is static, the median frame difference collapses to ~0,
and a relative threshold divides by nothing. → grouping runs + an absolute floor.

**Finding 5 — least squares with six points.** With 6–8 points and one outlier, the fit gave slopes of
0.92 and 1.09 with residuals of 20–170 s. → the **median** of the offset, which does not move. Final:
**2902.7 s ± 9 s, and it refuses to estimate a slope with only 641 s of baseline.** Declining to
answer was the correct result.

**What was disproved**

- *"A higher frame rate gives a better measurement."* Measured: it gave a **worse** one. Recorded
  because the intuition is strong and wrong.

---

## ET-04 — What is actually in the regulation corpus?

| | |
|---|---|
| **Charter** | Explore the corpus for structures that would break retrieval or citation checking |
| **Timebox** | ~50 min |
| **Outcome** | 2 defects (BUG-002, BUG-014) |

**Finding 1 — page headers became 279 fake chunks.** Every page of the PDFs repeats the same header
line. Those lines were being ingested as content, so a query could "retrieve" a page header as if it
were a regulation. → header stripping at ingestion.

**Finding 2 — two numbering schemes in one corpus.** 85 citations from 2025 and earlier use the
classic scheme (`33.3`); 16 from 2026 use the new one (`B1.6.3a`). Comparing them as text is wrong in
both directions — and one of those directions was severe: a **prefix comparison** meant citing `B1`
matched *every* B1 chunk, so the anti-hallucination check reported "valid" while citing the wrong
article.

**What was disproved**

- *"`B1.6.3a` and `B1.6.3` being treated as the same article is a defect."* It is **not**: the letter
  is a paragraph *inside* that chunk, so the source genuinely covers the citation. Recorded in
  BUG-014 because treating correct behaviour as a defect leads to "fixing" it.

---

## ET-05 — Does the agent leak raw telemetry into its answers?

| | |
|---|---|
| **Charter** | Explore the agent's responses for violations of the project's core data rule |
| **Timebox** | ~30 min |
| **Outcome** | Rule holds; now asserted automatically |

**Finding —** the rule "raw telemetry never enters the LLM's context" is an **architectural** claim,
so the risk is not that it fails loudly but that it **erodes**: someone adds a convenience tool that
dumps a DataFrame into the prompt, and nothing complains.

Exploratory probing found no violations. The useful output was turning the probe into a **standing
assertion** in the Postman collection — a heuristic that the answer contains no long runs of decimal
numbers, which is what a telemetry dump looks like.

---

## Session summary

| Session | Charter | Defects | Disproved |
|---|---|---|---|
| ET-01 | Does the vision model describe or invent? | 6 | The grid-format hypothesis |
| ET-02 | Can a second model verify the first? | — (design rejected) | Second-opinion-as-proof |
| ET-03 | Why does synchronisation keep changing? | 5 | Higher frame rate = better |
| ET-04 | What is in the corpus? | 2 | `B1.6.3a` vs `B1.6.3` as a defect |
| ET-05 | Does the agent leak raw telemetry? | — (rule holds) | — |

**13 of the 33 defects came from these five sessions** — roughly 40 %, none of which a scripted suite
would have found, because none of them were in anyone's list of things to check.

**The pattern worth naming:** in every session, the most valuable output was not a defect but a
**wrong belief**, disproved by measurement. The vision models were not "sometimes wrong" — they were
*reliably* wrong in a specific, measurable way. The higher frame rate did not help. The second model
was not a reference. Those four findings changed the architecture more than the thirteen defects did.
