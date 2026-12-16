"""Tests de citas verificadas end-to-end (P0.4)."""

from __future__ import annotations

import sys
from pathlib import Path

from langchain_core.messages import HumanMessage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project2_race_engineer import graph  # noqa: E402
from src.project2_race_engineer.citations import build_citations, mentioned_articles  # noqa: E402

FUENTE = {
    "article": "B1",
    "sub_article": "B1.9.1",
    "parent_article": "B1",
    "citation": "2026 FIA F1 Regulations | Seccion B (Sporting) | Art. B1.9.1 | p. 12",
    "title": "Principles",
    "section": "B",
    "page": 12,
    "year": 2026,
    "score": 0.91,
    "doc_id": "doc-1",
    "text": (
        "Cars must respect track limits at all times. Speeding in the pit lane is prohibited "
        "and carries a penalty."
    ),
}

RESPUESTA_MIXTA = (
    "Segun el Art. B1.9.1, el exceso de velocidad en el pit lane conlleva sancion [FUENTE 1]. "
    "Tambien aplica el Art. B9.9 del reglamento."
)


def test_mentioned_articles_extrae_esquema_nuevo_y_clasico():
    assert mentioned_articles("Segun el Art. B1.9.1 y el Articulo 33.3 del reglamento") == [
        "b1.9.1",
        "33.3",
    ]
    # Un numero con punto que no va precedido de palabra de cita no es un articulo.
    assert mentioned_articles("El coche marco 1:20.5 y 80.1 km/h") == []


def test_build_citations_verifica_articulo_existente_con_evidencia():
    citas = build_citations(RESPUESTA_MIXTA, [FUENTE])
    valida = next(c for c in citas if c["article"] == "b1.9.1")
    assert valida["status"] == "valid"
    assert valida["verified"] is True
    assert valida["source_index"] == 1
    assert valida["source"].startswith("2026 FIA F1 Regulations")
    assert valida["page"] == 12
    assert "pit lane" in valida["evidence"]
    assert isinstance(valida["support"], float)
    assert valida["reason"] is None


def test_cita_inventada_queda_bloqueada_como_invalid():
    """El test que protege P0.4: un articulo que no esta en las fuentes no pasa como valido."""
    citas = build_citations(RESPUESTA_MIXTA, [FUENTE])
    inventada = next(c for c in citas if c["article"] == "b9.9")
    assert inventada["status"] == "invalid"
    assert inventada["verified"] is False
    assert inventada["source"] is None
    assert inventada["evidence"] is None
    assert inventada["source_index"] is None
    assert "no aparece en las fuentes" in inventada["reason"]


def test_sin_fuentes_ninguna_cita_es_valida():
    citas = build_citations("Segun el Art. B1.9.1...", [])
    assert citas == [
        {
            "article": "b1.9.1",
            "status": "invalid",
            "verified": False,
            "source_index": None,
            "source": None,
            "page": None,
            "year": None,
            "section": None,
            "evidence": None,
            "support": None,
            "reason": "El articulo no aparece en las fuentes recuperadas",
        }
    ]


def test_synthesizer_en_reglamentos_no_reescribe_la_respuesta_verificada(monkeypatch):
    """P0.4: el synthesizer devuelve el texto del Virtual Steward sin segunda pasada al LLM."""
    def _no_debe_llamarse(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("el LLM no debe llamarse en la rama de reglamentos")

    monkeypatch.setattr(graph, "_llm", _no_debe_llamarse)
    estado = {
        "messages": [HumanMessage(content="Que dice el reglamento?")],
        "intent": "regulations",
        "regulation_answer": RESPUESTA_MIXTA,
        "sources_detail": [FUENTE],
    }
    salida = graph.synthesizer_node(estado)
    assert len(salida["messages"]) == 1
    assert salida["messages"][0].content == RESPUESTA_MIXTA
    assert [c["article"] for c in salida["citations"]] == ["b1.9.1", "b9.9"]
    assert salida["citations"][0]["verified"] is True
    assert salida["citations"][1]["verified"] is False
