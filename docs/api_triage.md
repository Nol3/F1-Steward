# API de triaje determinista y FTS5

Complemento de [`docs/triage_eval.md`](triage_eval.md) y del README. No hay LLM en esta ruta:
la misma entrada produce siempre la misma salida y no gasta claves.

## Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/incidents/triage` | Cinemática + predicados + reglas simbólicas + panel de 3 + vecinos + citas FTS5 opcionales |
| `GET` | `/regulations/search` | Búsqueda BM25/FTS5 sobre el corpus local (`q`, `k`, `year`, `section`, `doc_type`) |
| `GET` | `/health` | Estado del gateway |

Con `F1_API_KEY` configurada hay que enviar `X-API-Key`; el gateway aplica además rate limit,
request-id, CORS y errores sin filtrar excepciones.

## `POST /incidents/triage`

Cuerpo: `{"pack": {...}}`. El pack admite dos formatos de telemetría:

- `rows`: lista de `{t, car, x, y, speed, brake, throttle}` con **t en s, x/y en metros, speed en km/h**.
- `telemetry`: estructura antigua equivalente; ver ejemplos en `docs/demo/triage_packs/`.

Campos del pack: `incident_id`, `cars` (dos etiquetas), `title` (opcional; **no se usa como pista**
salvo `use_title_prior: true` como ablación), `category` (opcional: `collision`, `unsafe_release`, …)
y `truth`/`gold` si es un benchmark (se ignoran en la respuesta).

```bash
curl -s -X POST http://127.0.0.1:8077/incidents/triage \
  -H "Content-Type: application/json" \
  -d '{"pack": '"$(cat docs/demo/triage_packs/syn-001-tight-contact.json)"'}'
```

Respuesta (resumida):

```json
{
  "incident_id": "syn-001-tight-contact",
  "verdict": "PENALTY",
  "symbolic_verdict": "PENALTY",
  "kinematics": {"schema_version": "triage-kinematics-2026.1", "units": {"t": "s", "x": "m", "gap": "m"}, "gap_m": 1.1, "collision_likely": true},
  "rules": {"fired_rules": [{"rule_id": "AL.IV.collision_tight", "severity": "high", "references": ["Appendix L, IV, 2.b"]}]},
  "panel": {"votes": [{"agent": "Strict", "position": "PENALTY"}, {"agent": "LetThemRace", "position": "NFA"}, {"agent": "Data", "position": "PENALTY"}], "consensus": "PENALTY"},
  "citations": [],
  "warnings": [],
  "requires_human_review": false,
  "human_signoff_required": true
}
```

- `null` significa **desconocido**, no `false`: si falta cinemática el veredicto pasa a `REVIEW`.
- `citations` solo se rellenan si existe el índice FTS5 local y hay coincidencia; si no, se explica en
  `citations_note`. No se inventan artículos.
- Errores: `413` pack demasiado grande, `422` esquema inválido, `429` rate limit, `503` índice FTS5
  pedido pero no disponible (el triaje sigue siendo válido sin citas si el cliente no lo pide).

## FastF1 → pack

`src/incident_triage/fastf1_pack.py` convierte telemetría FastF1 (X/Y en decímetros) a metros y
conserva la trazabilidad en `meta`:

```bash
uv run python scripts/extraer_pack_fastf1.py --year 2024 --gp Monza --session R \
  --drivers VER NOR --lap 1 --t-center 10 --half-window 2 \
  --out docs/demo/fastf1_2024_monza_ver_nor_lap1_t10.json
```

El ejemplo real de Monza 2024 (VER/NOR, vuelta 1, t=10 s) está en la demo pública como cuarto pack,
sin etiqueta de incidente y sin citas inventadas: el veredicto es `NFA` con gap medio de 40,66 m.

## Límites conocidos

- El corpus no incluye el Apéndice L ni las DSG; las colisiones quedan sin cita y se indica.
- El benchmark de 8 packs es sintético y de regresión, no una muestra representativa de la FIA.
- El panel es determinista; `llm_voter` es opcional y un fallo suyo degrada a `REVIEW`.
- La decisión final siempre requiere firma humana (`human_signoff_required: true`).
