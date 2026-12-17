# Triaje determinista — reglas, panel de 3, FTS5 y ablaciones (n=8 sintético)

Fecha: 2026-12-16. Código: `src/incident_triage/` y `src/api_gateway/triage.py`.
Reproducir:

```bash
uv run python scripts/generar_packs_triage.py
uv run python scripts/qa/evaluar_triage.py
```

Salida JSON: `docs/qa/triage_benchmark.json`. Set: 8 packs sintéticos en
`docs/demo/triage_packs/` (2 NFA, 6 PENALTY) que cubren contacto estrecho, frenada mutua,
cierre duro, límites de pista, salida insegura, forzar fuera de pista, control negativo y
un control de fuga de etiqueta (título «Offence» sin contacto).

> **Honestidad sobre el `n`:** esto es un banco de **regresión sintético**, diseñado para
> comprobar que las reglas y el panel hacen lo que dicen; **no** es una muestra
> representativa de decisiones reales de la FIA. El arnés `scripts/qa/evaluar_triage.py`
> acepta cualquier directorio de packs con `truth` para repetir la medición con packs
> reales; publica siempre el `n` y la procedencia.

## Resultado (medido)

| Modo | Aciertos / n | Agreement | REVIEW | Qué mide |
|---|---|---|---|---|
| `full` (reglas + panel, sin título) | **8/8** | **100 %** | 0 | Camino de producto: categoría explícita permitida + cinemática + reglas + panel 2/3 |
| `rules_only` | **8/8** | **100 %** | 0 | Capa simbólica sola; el panel no cambia el veredicto en este set |
| `telemetry_only` | **5/8** | **62,5 %** | 0 | Sin categoría explícita ni título: los 3 casos de procedimiento (límites, salida insegura, forzar) caen a NFA; la telemetría sola no los ve |
| `title_prior` (ablación) | **6/8** | **75 %** | 2 | Usar el título «Offence/Decision» como pista cambia votos y empeora la agreement: fuga de etiqueta |

## Adaptador FastF1 y contrato de unidades

`src/incident_triage/fastf1_pack.py` convierte telemetría FastF1 (`X`/`Y` en decímetros) a un pack
con `x`/`y` en **metros** (`FASTF1_XY_SCALE=0.1`), `t` en segundos relativos al contacto y `meta`
con año/GP/sesión/pilotos/ventana/muestras/warnings. `compute_kinematics` expone además
`schema_version="triage-kinematics-2026.1"` y `units` explícitas; los campos ausentes siguen siendo
`null` (nunca se convierten en `false`). Uso: `scripts/extraer_pack_fastf1.py` (requiere FastF1;
no se ejecuta en CI). Tests propios: `tests/test_fastf1_pack.py`.

## Benchmark real (n=5, FastF1 + etiquetas FIA)

`docs/qa/triage_benchmark_reales.json` y `docs/demo/triage_packs_reales/` contienen un set
**real** extraído con `scripts/generar_packs_reales_triaje.py` de la sprint de Singapur 2026 y de
la carrera de Azerbaiyán 2026 (FastF1, coches reales) y etiquetado con mensajes de race control de
la FIA (`data/processed/casos_evaluacion.jsonl`). Solo entran los casos con dos coches y una
referencia temporal o de vuelta en la fuente: S1 (PER/STR, `causing_a_collision`), S3 (BOR/ALB,
`causing_a_collision`), S5 (GAS/HUL, `revisado, sin mas investigacion`) y S6 (NOR/PIA,
`causing_a_collision`) de Singapur, más B (LIN/LAW, vuelta 40, `no further action`) de Azerbaiyán.
S2 y S4 quedan fuera porque la FIA solo nombra un coche; A queda fuera porque implica tres coches y
el triaje de cinemática es de dos.

| Caso | Etiqueta FIA (`truth`) | Predicción `full` | ¿Acierto? |
|---|---|---|---|
| S1 | PENALTY | PENALTY | sí |
| S3 | PENALTY | NFA | no |
| S5 | NFA | PENALTY | no |
| S6 | PENALTY | NFA | no |
| B | NFA | NFA | sí |

Resultado honesto: **2/5 (40 %)** en todos los modos (full, rules_only, telemetry_only y
title_prior; sin abstenciones). No se ha maquillado: el set real saca a la luz los límites de la
telemetría pública:

- La etiqueta es la categoría/disposición FIA (`causing_a_collision` → `PENALTY`;
  `revisado, sin más investigación` / `no further action` → `NFA`), **no una sanción final**; se
  guarda en `label_basis`.
- El instante del mensaje FIA no es el del contacto; el script elige el mínimo de distancia en la
  ventana previa al mensaje (o en la vuelta FIA cuando la fuente solo da `vuelta N`). En S3 la
  telemetría no muestra acercamiento (9,34 m en unidades escaladas) y en S6 el mínimo queda a
  2,38 m con resolución ~11,8 m: ambos acaban en `NFA` cuando la FIA los etiqueta como colisión.
- En S5 la telemetría sí ve contacto (gap ~0,1 m) y el sistema propone `PENALTY`, pero la FIA lo
  revisó y dijo «sin más investigación». Es un falso positivo real, no un fallo del arnés.
- En B (Azerbaiyán, vuelta 40) la ventana de la vuelta da un hueco mínimo de 49,13 m, sin contacto
  apreciable; el sistema propone `NFA`, que coincide con el `no further action` de la FIA.
- `n=5` es pequeño y de dos sesiones; sirve de **regresión real y aviso de dominios**, no de
  muestra representativa. Ampliar a ≥30 casos reales con etiquetas revisadas por personas sigue
  como P1 en `docs/roadmap_f1_steward.md`.

## Cómo se calcula

1. **Cinemática** (`kinematics.py`): hueco mínimo en `[t-1,5 s, t+1,5 s]` (no solo en `t=0`),
   `overlap_proxy = clamp(1 - gap/8)`, frenada mutua, cierre duro (`gap_pre - gap_min >= 5 m` o
   dispersión >= 8 m con hueco <= 3,5 m), `delta_v_a`, `delta_v_ab`, plausibilidad de frenada.
   Campos ausentes → `None` + `warnings`; no se inventan.
2. **Predicados** (`predicates.py`): booleanos con `provenance` (`kinematics`, `explicit_category`,
   `title` si y solo si `use_title_prior=true`, `vlm` si se aporta). Por defecto el título se ignora.
3. **Reglas** (`rules.py`, `triage-rules-2026.1`): cada regla que dispara lleva `rule_id`,
   severidad (`high`/`medium`/`low`), razón y referencia normativa legible (Apéndice L Cap. IV,
   DSG, Art. 33.3, Art. 34, Safety Car). Sin cinemática suficiente → `DATA.missing_kinematics` →
   `REVIEW`. Sin citas → `RAG.missing_cites` (no altera el veredicto; se dice).
4. **Panel** (`panel.py`): Strict, LetThemRace y Data votan de forma determinista; mayoría 2/3;
   1-1-1 o empate → `REVIEW`; se puede inyectar un `llm_voter`; si falla o devuelve una posición
   inválida, su voto es `REVIEW` (probado).
5. **Vecinos** (`similar.py`): coseno sobre 8 rasgos normalizados; sin embeddings; excluye el
   propio `incident_id`.
6. **FTS5/BM25** (`fts_store.py`): índice SQLite stdlib; las `query_seeds` salen de los predicados
   (categoría, contacto, solapamiento, frenada mutua, etc.). Se exige cobertura mínima de tokens
   para no devolver un artículo que solo coincide en una palabra; si el Apéndice L no está en el
   corpus local, la lista de citas queda vacía y se indica con `citations_note` (no se inventa).

## Qué añade frente al enfoque típico de panel LLM

- **Cero coste y cero latencia de red** en el camino de triaje; el resultado es reproducible bit a
  bit para el mismo pack (`pack_hash` ignora `truth`).
- **Procedencia por predicado** y **referencias por regla**; el veredicto se puede auditar.
- **Ablación de título integrada** y **control de fuga** en el set (pack `syn-008`).
- **Panel opcional con LLM**: se puede enchufar un votante LLM sin cambiar la API ni el consenso;
  un fallo no se convierte en voto silencioso.
- **FTS5 sin Qdrant** para citar artículos exactos en un clon limpio; la búsqueda híbrida del
  Proyecto 1 sigue siendo la principal para preguntas abiertas.

## Límites declarados

- n=8 sintético; no sustituye a una evaluación con decisiones reales etiquetadas.
- La categoría de procedimiento se pasa explícitamente (`category`): la telemetría no puede
  inferir por sí sola una salida insegura de boxes o unos límites de pista; el modo
  `telemetry_only` lo demuestra (5/8).
- El corpus local de reglamentos no incluye el Apéndice L ni las DSG; las citas de colisión
  quedan vacías en local. Al ingerir esos documentos en `chunks.jsonl` y reconstruir FTS5,
  `search_predicates` las recupera (los tests usan un fixture con `section="L"`).
- El triaje **no firma**: devuelve `requires_human_review` y `human_signoff_required=true`; la
  firma y el expediente PDF viven en el flujo forense P3.
