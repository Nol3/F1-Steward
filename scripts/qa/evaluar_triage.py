"""Evalua el triaje determinista sobre los packs sinteticos, con ablaciones.

Uso:
    uv run python scripts/qa/evaluar_triage.py
    uv run python scripts/qa/evaluar_triage.py --packs docs/demo/triage_packs --out docs/qa/triage_benchmark.json

Metricas: agreement (veredicto == truth), abstencion (REVIEW), n; por modo:
`full` (reglas + panel, sin prior de titulo), `rules_only`, `telemetry_only`
(sin categoria explicita ni titulo) y `title_prior` (ablacion que demuestra la fuga).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
DEFAULT_PACKS = ROOT / "docs" / "demo" / "triage_packs"
DEFAULT_OUT = ROOT / "docs" / "qa" / "triage_benchmark.json"


def _load_packs(path: Path) -> list[dict[str, Any]]:
    packs: list[dict[str, Any]] = []
    for file in sorted(path.glob("*.json")):
        packs.append(json.loads(file.read_text(encoding="utf-8")))
    return packs


def _strip_truth(pack: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in pack.items() if k not in {"truth", "gold", "label"}}


def evaluar(packs: list[dict[str, Any]], *, mode: str) -> dict[str, Any]:
    from src.incident_triage.rules import evaluate_rules
    from src.incident_triage.triage import analyze_pack

    rows: list[dict[str, Any]] = []
    for raw in packs:
        truth = raw.get("truth")
        clean = _strip_truth(raw)
        if mode == "telemetry_only":
            clean.pop("category", None)
            clean.pop("title", None)
            result = analyze_pack(clean, category=None, use_title_prior=False)
            prediction = result["verdict"]
        elif mode == "title_prior":
            result = analyze_pack(clean, use_title_prior=True)
            prediction = result["verdict"]
        elif mode == "rules_only":
            result = analyze_pack(clean, use_title_prior=False)
            prediction = result["symbolic_verdict"]
        elif mode == "full":
            result = analyze_pack(clean, use_title_prior=False)
            prediction = result["verdict"]
        else:
            raise ValueError(f"modo desconocido: {mode}")
        rows.append(
            {
                "incident_id": result["incident_id"],
                "truth": truth,
                "prediction": prediction,
                "ok": prediction == truth,
                "symbolic_verdict": result["symbolic_verdict"] if mode == "full" else None,
            }
        )
        if mode == "rules_only":
            # Compila y ejercita la capa simbolica tambien en modo rules_only.
            evaluate_rules(result["predicates"], cited_articles=result.get("citations") or [])
    n = len(rows)
    ok = sum(1 for row in rows if row["ok"])
    review = sum(1 for row in rows if row["prediction"] == "REVIEW")
    return {
        "mode": mode,
        "n": n,
        "agreement": round(ok / n, 3) if n else 0.0,
        "ok": ok,
        "abstention_rate": round(review / n, 3) if n else 0.0,
        "review": review,
        "rows": rows,
    }


def run(
    path: Path = DEFAULT_PACKS,
    *,
    dataset: str = "synthetic-triage-regression",
    disclaimer: str | None = None,
) -> dict[str, Any]:
    packs = _load_packs(path)
    modes = ["full", "rules_only", "telemetry_only", "title_prior"]
    results = {mode: evaluar(packs, mode=mode) for mode in modes}
    return {
        "dataset": dataset,
        "n": len(packs),
        "disclaimer": disclaimer
        or "Set sintetico de regresion; no es una muestra representativa de decisiones reales de la FIA.",
        "modes": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packs", type=Path, default=DEFAULT_PACKS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dataset", default="synthetic-triage-regression")
    parser.add_argument("--disclaimer", default=None)
    args = parser.parse_args()
    result = run(args.packs, dataset=args.dataset, disclaimer=args.disclaimer)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for mode, data in result["modes"].items():
        print(f"{mode:14s} agreement={data['ok']}/{data['n']} ({data['agreement']:.0%}) review={data['review']}")
    print(f"escrito: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
