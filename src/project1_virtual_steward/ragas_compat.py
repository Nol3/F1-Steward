"""Parche de compatibilidad para poder usar Ragas con LangChain 1.x.

El problema (con evidencia)
---------------------------
`ragas 0.4.3` (la ultima publicada) hace en `ragas/llms/base.py`:

    from langchain_community.chat_models.vertexai import ChatVertexAI

Ese modulo **ya no existe** en `langchain-community 0.4.x`: Vertex AI se movio al paquete
independiente `langchain-google-vertexai`. Ragas declara sus dependencias de LangChain *sin
fijar version* (`langchain`, `langchain-community`, `langchain-core`), asi que pip resuelve
perfectamente una combinacion que no funciona: el import revienta con

    ModuleNotFoundError: No module named 'langchain_community.chat_models.vertexai'

Bajar el stack entero a langchain 0.3.x para contentar a Ragas no es una opcion: el proyecto usa
`langchain_classic` (solo existe en 1.x) y `langchain-qdrant` 1.x.

El parche
---------
Se inyecta un modulo minimo en `sys.modules` que expone `ChatVertexAI`. Ragas lo usa para
comprobaciones de tipo opcionales de su capa de LLM, no para ejecutar nada, asi que un stub es
suficiente. Es un parche contenido y con una condicion de salida clara: **desaparece cuando Ragas
publique una version compatible con langchain-community 0.4+**.

Ademas, con Groq hay una segunda limitacion (no es culpa de Ragas): Groq **rechaza `n > 1`**
(`number must be at most 1`), y Ragas pide 3 generaciones para `answer_relevancy` y para
`context_precision`. Con `raise_exceptions=False` esas dos metricas devuelven `nan` en lugar de
romper. Se usan por tanto solo las que funcionan (faithfulness, context_recall) y el resto se
mide de otra forma; ver `evaluate.py`.
"""

from __future__ import annotations

import sys
import types

_VERTEX_MODULE = "langchain_community.chat_models.vertexai"


def apply_ragas_compat() -> bool:
    """Inyecta el stub de Vertex AI si falta. Devuelve True si hubo que parchear."""
    try:
        __import__(_VERTEX_MODULE)
        return False  # el entorno trae el modulo: no hay nada que hacer
    except ModuleNotFoundError:
        pass

    module = types.ModuleType(_VERTEX_MODULE)

    class ChatVertexAI:  # noqa: D101 - stub para comprobaciones de tipo de Ragas
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError(
                "ChatVertexAI es un stub de compatibilidad: el proyecto no usa Vertex AI."
            )

    module.ChatVertexAI = ChatVertexAI  # type: ignore[attr-defined]
    sys.modules[_VERTEX_MODULE] = module
    return True


PATCHED = apply_ragas_compat()
