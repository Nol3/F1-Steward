"""Endpoint HTTP del Virtual Steward (P1): pregunta al reglamento con citas verificables.

Envuelve `VirtualSteward.ask` sin duplicar la logica de RAG. El singleton y su lock existen para
que dos peticiones concurrentes no carguen el indice dos veces; `warmup_rag()` lo carga en un hilo
de arranque si `F1_RAG_WARMUP=1`, fuera del camino de la primera peticion (~30 s).
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from src.api_gateway.settings import GatewaySettings
from src.common.budget import CostBudgetExceeded, default_model_for_role, make_budget_callback
from src.project1_virtual_steward import fts_store

logger = logging.getLogger("f1_steward.api.regulations")

router = APIRouter(tags=["regulations"])

_steward: Any | None = None
_steward_lock = threading.Lock()


def get_steward():
    """Instancia unica de VirtualSteward, creada la primera vez que hace falta."""
    global _steward
    if _steward is None:
        with _steward_lock:
            if _steward is None:
                from src.project1_virtual_steward.rag_chain import VirtualSteward

                _steward = VirtualSteward()
    return _steward


def reset_steward() -> None:
    """Solo para tests: olvida la instancia cacheada."""
    global _steward
    with _steward_lock:
        _steward = None


def warmup_rag() -> bool:
    """Carga el indice en segundo plano; nunca tumba el arranque si falla."""
    try:
        get_steward()
        logger.info("RAG warm-up completado")
        return True
    except Exception:  # pragma: no cover - depende del entorno
        logger.exception("RAG warm-up fallo; la primera consulta pagara la carga")
        return False


class RegulationAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    k: int = Field(default=5, ge=1, le=10)
    year: int | None = Field(default=None, ge=2020, le=2100)
    section: str | None = Field(default=None, min_length=1, max_length=2)


class CitationSource(BaseModel):
    citation: str
    article: str | None = None
    sub_article: str | None = None
    title: str | None = None
    year: int
    section: str | None = None
    page: int | None = None
    score: float
    doc_id: str
    text: str


class RegulationAnswer(BaseModel):
    answer: str
    citations_ok: bool
    citations_valid: list[str] = []
    citations_invalid: list[str] = []
    sources: list[CitationSource] = []
    model: str | None = None
    cost_usd: float | None = None
    retrieval_text: str | None = None
    translated: bool = False
    trace_id: str | None = None
    latency_ms: float | None = None


def _source_from_chunk(chunk: Any) -> CitationSource:
    return CitationSource(
        citation=chunk.citation,
        article=chunk.article,
        sub_article=chunk.sub_article,
        title=chunk.article_title,
        year=chunk.year,
        section=chunk.section,
        page=chunk.page,
        score=round(float(chunk.score), 6),
        doc_id=chunk.doc_id,
        # El fragmento es lo que la UI muestra al pulsar una cita; se acota para no devolver
        # chunks enormes por HTTP.
        text=str(chunk.text)[:2000],
    )


@router.post("/regulations/ask", response_model=RegulationAnswer)
def ask_regulations(payload: RegulationAskRequest, request: Request) -> RegulationAnswer:
    steward = get_steward()
    budget = make_budget_callback(
        GatewaySettings.from_env().request_budget_usd, default_model_for_role("rag_answer")
    )
    try:
        respuesta = steward.ask(
            payload.question,
            k=payload.k,
            year=payload.year,
            section=payload.section,
            user_id="api",
            session_id=getattr(request.state, "request_id", None),
            trace_tags=["api", "regulations"],
            extra_callbacks=[budget] if budget is not None else [],
        )
    except CostBudgetExceeded as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    trace = getattr(respuesta, "trace", None)
    return RegulationAnswer(
        answer=respuesta.text,
        citations_ok=bool(respuesta.citations_ok),
        citations_valid=list(respuesta.cited_articles),
        citations_invalid=list(respuesta.invalid_citations),
        sources=[_source_from_chunk(chunk) for chunk in (respuesta.sources or [])],
        model=respuesta.model,
        cost_usd=respuesta.cost_usd,
        retrieval_text=respuesta.retrieval_text,
        translated=bool(respuesta.translated),
        trace_id=getattr(trace, "langfuse_trace_id", None) if trace is not None else None,
        latency_ms=getattr(trace, "latency_ms", None) if trace is not None else None,
    )


# --------------------------------------------------------------------------- #
# Busqueda lexical FTS5/BM25 (sin embeddings ni LLM)
# --------------------------------------------------------------------------- #

class RegulationSearchResponse(BaseModel):
    query: str
    k: int
    total: int
    available: bool
    note: str | None = None
    hits: list[dict] = []


@router.get("/regulations/search", response_model=RegulationSearchResponse)
def search_regulations(
    q: str = Query(min_length=1, max_length=500, description="Texto libre; se convierte en OR de tokens FTS5"),
    k: int = Query(default=5, ge=1, le=20),
    year: int | None = Query(default=None, ge=2020, le=2100),
    section: str | None = Query(default=None, min_length=1, max_length=2),
    doc_type: str | None = Query(default=None, max_length=40),
) -> RegulationSearchResponse:
    """Devuelve chunks del reglamento por BM25 con filtros opcionales de ano/seccion."""
    db_path = fts_store.DEFAULT_DB
    if not db_path.is_file():
        return RegulationSearchResponse(
            query=q,
            k=k,
            total=0,
            available=False,
            note="Indice FTS5 no disponible; ejecuta `python -m src.project1_virtual_steward.fts_store build`.",
            hits=[],
        )
    try:
        hits = fts_store.retrieve_rules(
            q,
            db_path=db_path,
            year=year,
            sections=[section] if section else None,
            doc_types=[doc_type] if doc_type else None,
            k=k,
        )
    except Exception as exc:  # noqa: BLE001 - el endpoint no debe filtrar detalles internos
        logger.warning("FTS5 search failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Indice FTS5 no disponible o ilegible") from exc
    recortados = []
    for hit in hits:
        item = dict(hit)
        item["text"] = str(item.get("text") or "")[:1200]
        recortados.append(item)
    return RegulationSearchResponse(query=q, k=k, total=len(recortados), available=True, hits=recortados)
