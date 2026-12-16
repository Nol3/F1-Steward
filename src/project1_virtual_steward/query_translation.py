"""Normalizacion de consultas al idioma del corpus (ingles).

Por que existe este modulo
--------------------------
El corpus es 100% ingles (reglamentos y decisiones de la FIA) y las preguntas llegan en
espanol. Cambiar el modelo de embeddings a uno multilingue NO arregla el problema, y esta
medido: incluso con `paraphrase-multilingual-mpnet-base-v2`, la consulta
"que sancion se aplica si un piloto sale de la pista y gana ventaja" devolvia B11.8.2 y
A2.4.2 en lugar de B1.8.6 (el articulo correcto).

El motivo es que en la tuberia hay DOS componentes que son monolingues por diseno y que los
embeddings no tocan:
  1. BM25 compara tokens literales: una consulta en espanol no comparte practicamente ningun
     token con los documentos en ingles, asi que su mitad de la fusion aporta ruido.
  2. El reranker (`ms-marco-MiniLM-L-12-v2`) es un cross-encoder entrenado en MS MARCO, que es
     ingles. Con una consulta en espanol produce puntuaciones sin sentido y desordena los
     resultados que la parte densa habia traido bien.

La solucion completa es normalizar la CONSULTA al idioma del corpus antes de recuperar:
asi BM25, el reranker y los embeddings trabajan todos en su idioma fuerte. La respuesta se
sigue generando en el idioma del usuario (lo controla el prompt del Hito 1.3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.common.llm import message_text

# Marcadores de castellano. No es deteccion de idioma de calidad: es un filtro barato para no
# gastar una llamada al LLM en consultas que ya estan en ingles (el caso mayoritario).
SPANISH_ACCENTS_RE = re.compile(r"[áéíóúñ¿¡ü]", re.IGNORECASE)
SPANISH_WORDS = {
    "que", "qué", "cual", "cuál", "como", "cómo", "cuando", "cuándo", "donde", "dónde",
    "por", "para", "con", "sin", "sobre", "sancion", "sanción", "penalizacion", "penalización",
    "articulo", "artículo", "reglamento", "piloto", "coche", "carrera", "vuelta", "pista",
    "neumatico", "neumático", "parada", "boxes", "seguridad", "aplica", "multa", "infraccion",
    "infracción", "cuantos", "cuántos", "cuanto", "cuánto", "es", "son", "esta", "está",
    "explica", "dime", "cuales", "cuáles", "quien", "quién", "puede", "debe",
}

TRANSLATION_PROMPT = """Translate the question below into English, preserving Formula 1 and FIA
terminology (article numbers such as "Art. B1.6.3a", "pit lane", "safety car", "track limits",
"stewards"). If the question is already in English, return it unchanged.

Output ONLY the translated question. No quotes, no explanations, no preamble.

QUESTION: {question}"""


@dataclass
class TranslatedQuery:
    original: str
    retrieval_text: str
    translated: bool
    reason: str


def looks_spanish(text: str) -> bool:
    """Heuristica barata: acentos castellanos o vocabulario funcional en espanol."""
    if SPANISH_ACCENTS_RE.search(text):
        return True
    words = {w.strip("¿?¡!.,;:()").lower() for w in text.split()}
    return len(words & SPANISH_WORDS) >= 2


class QueryTranslator:
    """Traduce la consulta al ingles usando un modelo barato, con cache en memoria."""

    def __init__(self, llm=None, enabled: bool = True) -> None:
        self.enabled = enabled
        self._llm = llm
        self._cache: dict[str, TranslatedQuery] = {}
        self.calls = 0

    @property
    def llm(self):
        """Modelo para traducir. Por defecto, el modelo economico de evaluacion."""
        if self._llm is None:
            from src.common.llm import chat_model

            # El rol `translation` decide proveedor y modelo (ver src/common/llm.py).
            # gpt-oss es un modelo de RAZONAMIENTO: con un presupuesto bajo de tokens se
            # los gasta pensando y devuelve contenido VACIO con la llamada en 200 OK. Si
            # no se deja margen, la traduccion "falla" en silencio y se recupera con la
            # consulta en espanol, que es justo lo que se queria evitar.
            self._llm = chat_model("translation", temperature=0, max_tokens=1200, timeout=60)
        return self._llm

    def translate(self, question: str) -> TranslatedQuery:
        """Devuelve el texto con el que se debe RECUPERAR (no con el que se responde)."""
        if not self.enabled:
            return TranslatedQuery(question, question, False, "traduccion desactivada")
        if question in self._cache:
            return self._cache[question]
        if not looks_spanish(question):
            result = TranslatedQuery(question, question, False, "ya parece ingles")
        else:
            self.calls += 1
            translated = self.llm.invoke(TRANSLATION_PROMPT.format(question=question))
            text = message_text(translated).strip().strip('"')
            if not text:
                result = TranslatedQuery(question, question, False, "traduccion vacia")
            else:
                result = TranslatedQuery(question, text, True, "traducida al ingles")
        self._cache[question] = result
        return result
