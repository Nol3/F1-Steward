"""Tests del evaluador (Hito 1.5). Solo la parte determinista: sin red, sin LLM.

El ground truth sale de las decisiones reales, asi que estos tests comprueban que se extrae bien
y que las metricas deterministicas miden lo que dicen medir.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.project1_virtual_steward.evaluate import (
    DECISIONS_PATH,
    EvalSample,
    build_eval_set,
    corpus_articles,
    deterministic_metrics,
    find_in_corpus,
    judge_answer_relevancy,
)
from src.project1_virtual_steward.hybrid_retriever import RetrievedChunk
from src.project1_virtual_steward.rag_chain import Answer

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"

requires_corpus = pytest.mark.skipif(
    not (CHUNKS.exists() and DECISIONS_PATH.exists()),
    reason="corpus no ingerido (ejecuta la ingesta del Hito 1.1)",
)


def make_answer(articles: list[str], cited: list[str], invalid: list[str] | None = None) -> Answer:
    sources = [
        RetrievedChunk(
            chunk_id=f"c-{art}",
            doc_id="reg_2026_B_08",
            year=2026,
            section=art[:1],
            section_name="Sporting",
            article=art.split(".")[0],
            article_title="ORGANISATION OF A COMPETITION",
            sub_article=art if "." in art else None,
            page=10,
            score=0.9,
            text="texto",
        )
        for art in articles
    ]
    return Answer(
        question="q",
        text="respuesta",
        sources=sources,
        cited_articles=cited,
        invalid_citations=invalid or [],
    )


# --------------------------------------------------------------------------- #
# Mapeo de citas al corpus
# --------------------------------------------------------------------------- #

@requires_corpus
def test_corpus_articles_no_esta_vacio():
    articulos = corpus_articles()
    assert len(articulos) > 100
    assert any(a.startswith("B1") for a in articulos)


@requires_corpus
def test_find_in_corpus_resuelve_cita_con_letra_de_apartado():
    articulos = corpus_articles()
    # La decision cita B1.6.3a; el chunk se indexa como B1.6.3.
    assert find_in_corpus("B1.6.3a", articulos) == "B1.6.3"


@requires_corpus
def test_find_in_corpus_rechaza_articulos_de_otros_documentos():
    articulos = corpus_articles()
    # Appendix L del Codigo Deportivo Internacional: NO esta en el corpus de reglamentos F1.
    assert find_in_corpus("2(d)", articulos) is None
    assert find_in_corpus("2 (d)", articulos) is None


# --------------------------------------------------------------------------- #
# Conjunto de evaluacion
# --------------------------------------------------------------------------- #

@requires_corpus
def test_eval_set_solo_contiene_casos_respondibles():
    samples = build_eval_set()
    assert len(samples) >= 10
    articulos = corpus_articles()
    for sample in samples:
        # Todo caso debe tener su articulo en el corpus: si no, el test es injusto.
        assert sample.expected_article in articulos, sample.sample_id
        assert len(sample.question) > 60
        assert sample.reference
        assert sample.event


@requires_corpus
def test_eval_set_respeta_el_limite():
    assert len(build_eval_set(limit=3)) == 3


@requires_corpus
def test_eval_set_cubre_incidentes_distintos():
    from collections import Counter

    articulos = Counter(s.expected_article for s in build_eval_set())
    # El corpus real concentra las decisiones en pit lane y limites de pista: es esperado,
    # pero no debe ser un unico articulo.
    assert len(articulos) >= 3


# --------------------------------------------------------------------------- #
# Metricas deterministas
# --------------------------------------------------------------------------- #

def test_metricas_deterministas_caso_correcto():
    sample = EvalSample(
        sample_id="s1", question="q", reference="r", expected_article="B1.6.3", source_decision="d"
    )
    answer = make_answer(["B1.6.3", "B1.9.6"], cited=["b1.6.3"])
    metricas = deterministic_metrics(answer, sample)
    assert metricas["retrieval_hit"] is True
    assert metricas["citation_hit"] is True
    assert metricas["citation_precision"] == 1.0


def test_metricas_deterministas_articulo_equivocado():
    sample = EvalSample(
        sample_id="s1", question="q", reference="r", expected_article="B1.8.6", source_decision="d"
    )
    answer = make_answer(["B1.6.3"], cited=["b1.6.3"])
    metricas = deterministic_metrics(answer, sample)
    assert metricas["retrieval_hit"] is False
    assert metricas["citation_hit"] is False


def test_metricas_deterministas_aceptan_cita_mas_especifica():
    # El ground truth es B1.6.3 y la respuesta cita B1.6.3a: es el mismo articulo.
    sample = EvalSample(
        sample_id="s1", question="q", reference="r", expected_article="B1.6.3", source_decision="d"
    )
    answer = make_answer(["B1.6.3"], cited=["b1.6.3a"])
    assert deterministic_metrics(answer, sample)["citation_hit"] is True


def test_citation_precision_baja_con_citas_inventadas():
    sample = EvalSample(
        sample_id="s1", question="q", reference="r", expected_article="B1.6.3", source_decision="d"
    )
    answer = make_answer(["B1.6.3"], cited=["b1.6.3"], invalid=["b9.9.9"])
    # 1 cita valida de 2 totales.
    assert deterministic_metrics(answer, sample)["citation_precision"] == 0.5


def test_citation_precision_es_none_si_no_hay_citas():
    sample = EvalSample(
        sample_id="s1", question="q", reference="r", expected_article="B1.6.3", source_decision="d"
    )
    answer = make_answer(["B1.6.3"], cited=[])
    assert deterministic_metrics(answer, sample)["citation_precision"] is None


# --------------------------------------------------------------------------- #
# Juez de relevancia propio (Ragas no puede usar n>1 con Groq)
# --------------------------------------------------------------------------- #

def test_juez_parsea_el_score():
    llm = FakeListChatModel(responses=["SCORE: 1.0"])
    assert judge_answer_relevancy("q", "a", llm) == 1.0


def test_juez_parsea_score_decimal():
    llm = FakeListChatModel(responses=["SCORE: 0.5"])
    assert judge_answer_relevancy("q", "a", llm) == 0.5


def test_juez_devuelve_none_si_no_entiende_la_respuesta():
    llm = FakeListChatModel(responses=["No tengo ni idea de que puntuar."])
    assert judge_answer_relevancy("q", "a", llm) is None


def test_juez_acota_valores_fuera_de_rango():
    llm = FakeListChatModel(responses=["SCORE: 1.7"])
    assert judge_answer_relevancy("q", "a", llm) == 1.0


# --------------------------------------------------------------------------- #
# Parche de compatibilidad
# --------------------------------------------------------------------------- #

def test_ragas_compat_deja_importar_ragas():
    from src.project1_virtual_steward import ragas_compat  # aplica el shim al importarse

    assert isinstance(ragas_compat.PATCHED, bool)
    import ragas

    assert ragas.__version__
    from ragas import EvaluationDataset  # noqa: F401


@requires_corpus
def test_informe_de_evaluacion_tiene_esquema_estable():
    report_path = ROOT / "data" / "outputs" / "evaluacion.json"
    if not report_path.exists():
        pytest.skip("evaluacion no ejecutada todavia")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert {"generated_at", "summary", "results"} <= set(report)
    assert {"retrieval_hit_rate", "citation_hit_rate"} <= set(report["summary"])
    for row in report["results"]:
        assert {"sample_id", "expected_article", "question"} <= set(row)
