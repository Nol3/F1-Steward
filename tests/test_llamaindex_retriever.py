"""D-6 - Tests de la recuperacion LlamaIndex.

Retriever REAL (construye indices VectorStoreIndex + BM25 + fusion RRF sobre los chunks
reales), pero SIN LLM: se prueba el montaje y el citation boost sobre consultas concretas,
no la generacion de variantes (eso es la medicion del benchmark, no un test de unidad).
"""

from __future__ import annotations

import pytest

from src.project1_llamaindex.retriever import (
    LlamaIndexRetriever,
    citation_matches,
    extract_article_ids,
    nodos_desde_chunks,
)


@pytest.fixture(scope="module")
def retriever():
    """Subconjunto pequeno (seccion A): montaje rapido. Use use_async=False: en pytest no
    hay event loop corriendo y el fusion async se queda esperando."""
    return LlamaIndexRetriever(num_queries=1, use_async=False, chunk_limit=150)


def test_citation_matches_jerarquico():
    assert citation_matches("b1.6.3", "b1.6.3a")
    assert citation_matches("b1.6.3", "b1.6")
    assert not citation_matches("b1.1.2", "b1.6.3a")


def test_extract_article_ids():
    assert extract_article_ids("Que dice el Article B1.6.3a") == ["b1.6.3a"]
    assert extract_article_ids("pit lane speeding 80km/h") == []


def test_nodos_se_construyen_desde_los_chunks():
    nodos = nodos_desde_chunks()
    assert len(nodos) > 1500
    assert all(n.metadata.get("chunk_id") for n in nodos)


def test_retriever_devuelve_k_resultados_con_metadatos(retriever):
    """Sin LLM: solo fusion densa+BM25+RRF. Devuelve k resultados con metadatos citables."""
    r = retriever.retrieve("general provisions championship", k=4)
    assert len(r) == 4
    assert all(x.get("sub_article") for x in r)
    assert all("score" in x for x in r)


def test_citation_boost_subconjunto_coloca_articulo_arriba(retriever):
    """Si la consulta cita un articulo del subconjunto (seccion A), su chunk sube al top."""
    ids = [
        n.metadata["sub_article"]
        for n in retriever.nodos[:60]
        if n.metadata.get("sub_article")
    ]
    assert ids, "el subconjunto deberia contener articulos citables"
    consulta = f"what does Article {ids[0]} establish"
    r = retriever.retrieve(consulta, k=4)
    claves = [x["sub_article"] for x in r]
    assert any(citation_matches(c, ids[0]) for c in claves)