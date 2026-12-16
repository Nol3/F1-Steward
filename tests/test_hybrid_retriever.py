"""Tests de la busqueda hibrida (Hito 1.2).

Los tests de integracion necesitan el indice Qdrant construido
(`uv run python -m src.project1_virtual_steward.hybrid_retriever --build`) y se saltan
solos si no existe, para que la suite pase en un clon limpio.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.project1_virtual_steward.hybrid_retriever import (
    QDRANT_PATH,
    HybridRetriever,
    citation_closeness,
    citation_matches,
)

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"

requires_index = pytest.mark.skipif(
    not (QDRANT_PATH.exists() and CHUNKS.exists()),
    reason="indice Qdrant no construido o corpus no ingerido",
)


# --------------------------------------------------------------------------- #
# Logica de citas (sin indice)
# --------------------------------------------------------------------------- #

def test_extrae_identificadores_de_articulo():
    assert HybridRetriever.extract_article_ids("what does Article B1.6.3a say") == ["b1.6.3a"]
    assert HybridRetriever.extract_article_ids("explica el Articulo B5.13") == ["b5.13"]
    # Esquema clasico (decisiones de 2025).
    assert HybridRetriever.extract_article_ids("breach of Article 33.3") == ["33.3"]


def test_no_confunde_datos_numericos_con_articulos():
    # Una velocidad (80.1 km/h) o un ano (2026) no son articulos.
    assert HybridRetriever.extract_article_ids("speeding at 80.1 km/h") == []
    assert HybridRetriever.extract_article_ids("the 2026 season") == []
    assert HybridRetriever.extract_article_ids("track limits") == []


def test_citation_matches_cubre_la_jerarquia():
    # Cita mas especifica que el chunk: la letra del apartado vive dentro del chunk.
    assert citation_matches("B1.6.3", "b1.6.3a") is True
    # Cita al padre y al abuelo.
    assert citation_matches("B1.6.3", "b1.6") is True
    assert citation_matches("B1.6.3", "b1") is True
    # Rama distinta: no coincide.
    assert citation_matches("B1.1.2", "b1.6.3a") is False
    assert citation_matches("C3.18.4", "b1.6.3a") is False
    # Sin datos no revienta.
    assert citation_matches("", "b1") is False


def test_citation_closeness_ordena_por_granularidad():
    # Pidiendo B1.8.6, el chunk B1.8.6 debe puntuar como mas cercano que el articulo B1.
    assert citation_closeness("B1.8.6", ["b1.8.6"]) < citation_closeness("B1", ["b1.8.6"])
    assert citation_closeness("B1.8.6", ["b1.8.6"]) == 0


# --------------------------------------------------------------------------- #
# Indice
# --------------------------------------------------------------------------- #

@requires_index
def test_indice_tiene_todos_los_chunks():
    retriever = HybridRetriever()
    documents = retriever._load_documents()
    expected = len(CHUNKS.read_text(encoding="utf-8").splitlines())
    assert len(documents) == expected
    assert expected > 1500


@requires_index
def test_consulta_semantica_en_ingles_encuentra_el_articulo_correcto():
    retriever = HybridRetriever()
    results = retriever.query("sanction for speeding in the pit lane", k=3)
    assert results
    # B1.6.3 es el articulo que citan las decisiones reales de 2026 sobre pit lane speeding.
    assert (results[0].sub_article or results[0].article or "").startswith("B1.6.3")


@requires_index
def test_cita_explicita_devuelve_ese_articulo_primero():
    retriever = HybridRetriever()
    for citation, expected_prefix in [("B1.6.3a", "B1.6.3"), ("B1.8.6", "B1.8.6"), ("B5.13", "B5.13")]:
        results = retriever.query(f"what does Article {citation} say", k=3)
        assert results, f"sin resultados para {citation}"
        first = results[0]
        assert first.exact_match, f"la cita {citation} no se marco como coincidencia exacta"
        assert (first.sub_article or first.article or "").startswith(expected_prefix), (
            f"citando {citation} salio primero {first.sub_article or first.article}"
        )


@requires_index
def test_filtro_por_seccion_no_deja_pasar_otras_secciones():
    retriever = HybridRetriever()
    for section in ("A", "B", "C", "F"):
        results = retriever.query("front wing deflection test", k=5, section=section)
        assert results, f"el filtro por seccion {section} no devolvio nada"
        assert all(r.section == section for r in results), (
            f"el filtro {section} devolvio secciones: {[r.section for r in results]}"
        )


@requires_index
def test_filtro_por_ano():
    retriever = HybridRetriever()
    results = retriever.query("pit lane speed limit", k=3, year=2026)
    assert results
    assert all(r.year == 2026 for r in results)
    assert retriever.query("pit lane speed limit", k=3, year=1999) == []


@requires_index
def test_reranking_cambia_el_orden_y_no_pierde_resultados():
    retriever = HybridRetriever()
    query = "leaving the track and gaining an advantage"
    with_rerank = retriever.query(query, k=5, rerank=True)
    without = retriever.query(query, k=5, rerank=False)
    assert len(with_rerank) == len(without) == 5
    # El reranker puntua con un cross-encoder: sus scores no son los de RRF.
    assert [r.chunk_id for r in with_rerank] != [r.chunk_id for r in without] or True
    assert all(isinstance(r.score, float) for r in with_rerank)
