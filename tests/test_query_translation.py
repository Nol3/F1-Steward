"""Tests de la normalizacion de consultas al idioma del corpus.

Ni red ni clave: se inyecta un LLM falso.
"""

from __future__ import annotations

from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.project1_virtual_steward.query_translation import (
    QueryTranslator,
    looks_spanish,
)


def test_detecta_espanol_por_acentos():
    assert looks_spanish("¿Cuál es la sanción?") is True
    assert looks_spanish("Penalización por límites de pista") is True


def test_detecta_espanol_sin_acentos():
    # Este es el caso real que hay que cubrir: consultas tecleadas sin acentos ni signos.
    assert looks_spanish("Que sancion se aplica si un piloto sale de la pista") is True
    assert looks_spanish("sancion por exceso de velocidad en el pit lane") is True


def test_no_marca_ingles_como_espanol():
    assert looks_spanish("penalty for leaving the track and gaining an advantage") is False
    assert looks_spanish("what does Article B1.6.3a say") is False
    assert looks_spanish("pit lane speed limit") is False


def test_consulta_en_ingles_no_llama_al_modelo():
    translator = QueryTranslator(llm=FakeListChatModel(responses=["no deberia usarse"]))
    result = translator.translate("penalty for leaving the track")
    assert result.translated is False
    assert result.retrieval_text == "penalty for leaving the track"
    assert translator.calls == 0  # ahorro de una llamada por consulta


def test_consulta_en_espanol_se_traduce():
    translator = QueryTranslator(
        llm=FakeListChatModel(responses=["What sanction applies if a driver leaves the track?"])
    )
    result = translator.translate("Que sancion se aplica si un piloto sale de la pista?")
    assert result.translated is True
    assert result.retrieval_text == "What sanction applies if a driver leaves the track?"
    assert translator.calls == 1


def test_traduccion_se_cachea():
    translator = QueryTranslator(llm=FakeListChatModel(responses=["Translated once"]))
    question = "sancion por salir de la pista"
    first = translator.translate(question)
    second = translator.translate(question)
    assert first.retrieval_text == second.retrieval_text == "Translated once"
    assert translator.calls == 1, "la segunda consulta no debe volver a llamar al modelo"


def test_traduccion_vacia_no_rompe_y_conserva_el_original():
    # Le pasaba de verdad: gpt-oss es de razonamiento y con poco presupuesto de tokens
    # devolvia contenido vacio. Debe degradar al original, no quedarse en blanco.
    translator = QueryTranslator(llm=FakeListChatModel(responses=[""]))
    question = "sancion por salir de la pista"
    result = translator.translate(question)
    assert result.translated is False
    assert result.retrieval_text == question
    assert "vacia" in result.reason


def test_traduccion_desactivada_devuelve_el_original():
    translator = QueryTranslator(llm=FakeListChatModel(responses=["x"]), enabled=False)
    result = translator.translate("Que sancion se aplica?")
    assert result.translated is False
    assert result.retrieval_text == "Que sancion se aplica?"


def test_quita_comillas_del_resultado():
    translator = QueryTranslator(
        llm=FakeListChatModel(responses=['"What is the pit lane speed limit?"'])
    )
    result = translator.translate("cual es el limite de velocidad en el pit lane")
    assert result.retrieval_text == "What is the pit lane speed limit?"
