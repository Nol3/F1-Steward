"""Endpoint HTTP del triaje deterministico de incidentes.

POST /incidents/triage acepta un pack JSON (telemetria de dos coches), ejecuta cinematica,
predicados, reglas simbolicas, panel de 3 personas y, si existe el indice FTS5 local,
adjunta citas del reglamento. No llama a ningun LLM ni gasta tokens.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.incident_triage.triage import DISCLAIMER, analyze_pack
from src.project1_virtual_steward import fts_store

router = APIRouter(tags=["triage"])

MAX_TELEMETRY_ROWS = 5000


class TriageRequest(BaseModel):
    pack: dict[str, Any] = Field(..., description="Pack de incidente: incident_id, cars, telemetry/rows y metadatos")
    use_title_prior: bool = Field(
        default=False,
        description="Ablation: usar el titulo como pista (por defecto OFF para no filtrar etiquetas)",
    )
    category: str | None = Field(default=None, max_length=40, description="Categoria explicita opcional")
    similarity_candidates: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    top_k_similar: int = Field(default=5, ge=0, le=10)
    include_citations: bool = Field(default=True, description="Adjuntar citas BM25 si el indice FTS5 existe")


class TriageChoice(BaseModel):
    agent: str
    position: Literal["PENALTY", "NFA", "REVIEW"]
    rationale: str


class TriageResponse(BaseModel):
    incident_id: str
    pack_hash: str
    verdict: Literal["PENALTY", "NFA", "REVIEW"]
    symbolic_verdict: str
    requires_human_review: bool
    human_signoff_required: bool = True
    title_used: bool
    rules_version: str
    kinematics: dict[str, Any]
    predicates: dict[str, Any]
    rules: dict[str, Any]
    panel: dict[str, Any]
    similar: list[dict[str, Any]]
    query_seeds: list[str]
    citations: list[dict[str, Any]] = []
    citations_available: bool = False
    citations_note: str | None = None
    disclaimer: str = DISCLAIMER


def _validate_pack_size(pack: dict[str, Any]) -> None:
    for key in ("telemetry", "rows"):
        value = pack.get(key)
        if isinstance(value, list) and len(value) > MAX_TELEMETRY_ROWS:
            raise HTTPException(
                status_code=413,
                detail=f"El pack supera el maximo de {MAX_TELEMETRY_ROWS} muestras en '{key}'",
            )
    if not isinstance(pack.get("telemetry"), list) and not isinstance(pack.get("rows"), list):
        raise HTTPException(status_code=422, detail="El pack necesita 'telemetry' o 'rows' como lista")


def _recortar_citas(citas: list[dict[str, Any]], *, limit: int = 3) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for hit in citas[:limit]:
        item = dict(hit)
        item["text"] = str(item.get("text") or "")[:1200]
        out.append(item)
    return out


@router.post("/incidents/triage", response_model=TriageResponse)
def triage_incident(payload: TriageRequest) -> TriageResponse:
    """Triaje explicable y determinista de un pack de incidente (sin LLM, sin claves)."""
    _validate_pack_size(payload.pack)
    availability: dict[str, Any] = {"available": False, "note": None}

    def provider(seeds: list[str], predicates: dict[str, Any]) -> list[dict[str, Any]]:
        if not payload.include_citations:
            return []
        db_path = Path(fts_store.DEFAULT_DB)
        if not db_path.is_file():
            availability["note"] = (
                "Indice FTS5 no disponible en este entorno; ejecuta "
                "`python -m src.project1_virtual_steward.fts_store build`."
            )
            return []
        try:
            hits = fts_store.search_predicates(
                predicates,
                seeds=seeds,
                db_path=db_path,
                k=3,
            )
            availability["available"] = True
            if not hits:
                availability["note"] = "Indice FTS5 disponible; sin coincidencias para estas seeds en el corpus local."
            return hits
        except FileNotFoundError:
            availability["note"] = "Indice FTS5 no disponible; triaje sin citas."
            return []
        except sqlite3.Error as exc:
            availability["note"] = f"Indice FTS5 ilegible: {type(exc).__name__}"
            return []

    try:
        result = analyze_pack(
            payload.pack,
            use_title_prior=payload.use_title_prior,
            category=payload.category,
            citation_provider=provider,
            similar_candidates=payload.similarity_candidates,
            top_k_similar=payload.top_k_similar,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result["citations"] = _recortar_citas(result.get("citations") or [])
    result["citations_available"] = bool(result["citations"])
    result["citations_note"] = availability["note"]
    return TriageResponse(**result)
