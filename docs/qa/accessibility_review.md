# Accessibility Review — F1 LLM Lab reports

**Standard:** WCAG 2.1 (A / AA), applied to the artefacts this system produces.
**Scope:** the forensic report (`expediente.md` + `tira.png`), the reconstructed animation, and the
text output of the API.
**Method:** inspection of the generated artefacts plus **measured** contrast ratios (no estimates).
**Reviewer:** QA pass, 2026-10-11. **Status:** findings closed, one gap declared.

---

## Why this document exists

The role covers accessibility testing against WCAG standards. This project has no web front end —
so a generic "our app passes WCAG" claim would be meaningless. What it *does* have is
**generated artefacts that a human has to read and act on**: a report, a frame strip, an animation.

That is where accessibility is real here, and where the failures are not cosmetic. **The frame strip
is the evidence of the report.** If a reviewer who cannot see it receives nothing, the report has no
evidence — it has a picture nobody described.

---

## 1. Text contrast in the frame strip — PASS (measured)

The strip draws light text on a dark background (`#18181c`). Ratios are computed with the WCAG
relative-luminance formula, not eyeballed:

| Element | Colour | Ratio vs background | WCAG 1.4.3 (text, AA ≥ 4.5:1) | AAA (≥ 7:1) |
|---|---|---|---|---|
| Frame label (`#2 t=0.20s`) | `#e6e6e6` | **14.18:1** | ✅ Pass | ✅ Pass |
| "contacto" label | `#ff7d7d` | **7.15:1** | ✅ Pass | ✅ Pass |
| Contact frame outline | `#ff5050` | 5.49:1 | ✅ Pass (1.4.11 needs ≥ 3:1 for graphics) | — |
| Movement bar (added with the timeline) | `#78aaff` | **7.58:1** | ✅ Pass | ✅ Pass |
| Peak bar and its "pico" label | `#ffc85a` | **11.52:1** | ✅ Pass | ✅ Pass |

**Finding (fixed):** the contact label was `#ff7878` at **6.92:1** — it passed AA but missed AAA by
**0.08**. The correction is a five-value change (`120 → 125` in the green and blue channels).
Trivial to fix, invisible to notice, and exactly the kind of thing that never gets found by looking.

**Now automated.** These ratios are asserted in
`tests/test_smoke.py::test_el_contraste_de_las_anotaciones_pasa_wcag_aa`, so a future colour change
that breaks AA fails the build rather than shipping.

**The check applies to new annotation too.** When the movement timeline was added (Hito 3.12), its
two colours were **measured before being committed** — blue at 7.58:1, amber at 11.52:1 — and both
were added to the parametrised test. The rule that keeps this honest: **if it is drawn in the image,
it is in the contrast test**. An annotation nobody checks is the one that ends up unreadable.

---

## 2. Colour is not the only carrier of meaning — PASS

**WCAG 1.4.1 (Use of Color).** The contact frame is marked with a **red outline**, which is the most
important mark in the report. Colour alone would make it invisible to a reviewer with red-green colour
vision deficiency — a common condition, and this is safety-adjacent content.

The frame also carries the **text label** "contacto declarado". So the meaning survives without
colour. Asserted in `test_el_fotograma_de_contacto_no_se_marca_solo_con_color`, which fails if the
label is ever dropped in favour of a colour-only cue.

---

## 3. Alternative text for the evidence — FIXED

**WCAG 1.1.1 (Non-text Content).**

| | |
|---|---|
| **Before** | `![tira de fotogramas](tira.png)` |
| **Problem** | The alt text **named** the image. It did not convey a single fact the image contains. A screen-reader user received "frame strip" and no evidence at all — no timestamps, no count, no indication of which frame was declared the contact. |
| **After** | `Tira de 3 fotogramas del clip, de t=0.00s a t=0.20s, con sus instantes rotulados. El fotograma declarado como contacto (t=0.20s) va marcado con un recuadro rojo.` |

The alt text is now generated from the data: frame count, time span, and which frame was declared as
the contact. **It says what the image proves**, which is the test the standard actually applies.

**Honest limit:** an alt text cannot replace looking at a frame. What it can do is give the reviewer
the *same facts the image was included to establish* — and this one now does.

---

## 4. Report structure — PASS, with one improvement noted

| Check | Result |
|---|---|
| Heading hierarchy | ✅ 1 `h1`, 10 `h2`, no skipped levels |
| Section numbering | ✅ Consecutive (BUG-027 fixed) |
| Tables | ✅ Markdown tables with a header row — a reader can announce column names |
| Language of the document | ⚠️ **Mixed** — Spanish prose, English identifiers |

**Note on language:** the report is written in Spanish (the analyst's language) while the code
identifiers, categories and article numbers are English. This is deliberate, but it means a
screen reader switches language mid-sentence without being told, which it would read with the wrong
pronunciation rules.

**Recommendation (not implemented):** declare `lang="es"` on the document and mark the English
fragments inline. **Not done** because the report is currently consumed as Markdown, where there is
no established way to carry that annotation. Recording it as a known limitation is more honest than
claiming the check passed.

---

## 5. Document-level review — partially automated (2026-12-17)

The contrast, the colour-independence and the alt text are asserted in the suite. For the report
*as a document*, `scripts/qa/revisar_pdf_accesible.py` now audits the PDF automatically: text layer,
metadata, `/Lang` (the generator sets `lang="es"`), document title in the viewer
(`/DisplayDocTitle`) and whether it is tagged (`StructTreeRoot`/`MarkInfo`). Results and limits are
in [`accesibilidad_documental.md`](accesibilidad_documental.md).

**Still manual / open:** tagged PDF (PDF/UA), per-image `/Alt`, heading/table semantics and the
inline language switching above. The automated audit says so explicitly instead of calling the PDF
"accessible"; the Markdown/HTML report remains the accessible reading version.

---

## What this review demonstrates

1. **Accessibility testing is possible without a web front end** — the question is not "does it pass
   WCAG", it is "what does a person who cannot see this artefact fail to receive".
2. **Measured, not estimated.** The 6.92:1 finding would never have surfaced by looking at the image;
   it needed a formula.
3. **A finding worth 5 values of colour, found and fixed in minutes, would otherwise have shipped
   forever** — which is the case for automating it rather than reviewing it by hand.
4. **The gap is declared.** Three checks are automated; the document-level review is manual and says
   so.
