"""Genera el fixture de la pestana Triage del workbench (3 packs + resultados precalculados).

En modo demo la UI no llama al backend: muestra estos resultados. En modo live envia el pack
a POST /incidents/triage (misma logica). Las citas se calculan con el indice FTS5 local si
existe; si no, el fixture se genera sin citas (honesto: la UI lo indicara).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.generar_packs_triage import build_packs  # noqa: E402
from src.incident_triage.triage import analyze_pack  # noqa: E402
from src.project1_virtual_steward import fts_store  # noqa: E402

SELECTED = (
    "syn-001-tight-contact",
    "syn-002-mutual-braking",
    "syn-005-unsafe-release",
)
OUT = ROOT / "frontend" / "src" / "demo" / "triage.json"


def _clean_citations(hits: list[dict[str, Any]], limit: int = 2) -> list[dict[str, Any]]:
    out = []
    for hit in hits[:limit]:
        out.append(
            {
                "chunk_id": hit.get("chunk_id"),
                "citation": hit.get("citation"),
                "article": hit.get("article"),
                "section": hit.get("section"),
                "year": hit.get("year"),
                "page": hit.get("page"),
                "score": hit.get("score"),
                "seed": hit.get("seed"),
                "text": str(hit.get("text") or "")[:700],
            }
        )
    return out


def main() -> int:
    packs = {p["incident_id"]: p for p in build_packs()}
    db_path = Path(fts_store.DEFAULT_DB)
    examples: list[dict[str, Any]] = []
    for pack_id in SELECTED:
        pack = packs[pack_id]
        citations: list[dict[str, Any]] = []
        available = db_path.is_file()

        def provider(
            seeds: list[str],
            predicates: dict[str, Any],
            *,
            _available: bool = available,
            _db_path: Path = db_path,
        ) -> list[dict[str, Any]]:
            if not _available:
                return []
            try:
                hits = fts_store.search_predicates(predicates, seeds=seeds, db_path=_db_path, k=2)
                return _clean_citations(hits)
            except Exception:  # noqa: BLE001 - demo fixture no debe tumbar el build por un indice raro
                return []

        result = analyze_pack(pack, citation_provider=provider)

        citations = result.get("citations") or []
        result["citations"] = citations
        result["citations_available"] = bool(available and citations)
        if result["citations_available"]:
            result["citations_note"] = None
        else:
            result["citations_note"] = (
                "Sin coincidencias FTS5 en el corpus local; el triaje sigue siendo valido sin citas."
            )
        clean_pack = {k: v for k, v in pack.items() if k not in {"truth", "gold", "label"}}
        examples.append(
            {
                "id": pack_id,
                "label": pack.get("description") or pack_id,
                "pack": clean_pack,
                "result": result,
            }
        )
    payload = {
        "generated_by": "scripts/generar_demo_triage.py",
        "note": (
            "Resultados deterministicos precalculados con el mismo codigo que POST /incidents/triage. "
            "Sin LLM; el titulo no se usa como pista (use_title_prior=false)."
        ),
        "examples": examples,
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT} ({len(examples)} ejemplos, {OUT.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
