"""Expansion lexica de la consulta antes de recuperar (Mejora nº 1).

Por que existe este modulo
--------------------------
Medido en el Hito 1.5 (`docs/hallazgos_evaluacion.md` §4): `retrieval_hit_rate` = 0,60,
9 de 15. Los 6 fallos no son de generacion (cuando el articulo llega a las fuentes, el
sistema acierta y cita bien); son de RECUPERACION, y el patron tiene explicacion concreta:
**el vocabulario de la decision no coincide con el del reglamento**.

  - Las decisiones dicen "Car 10 unnecessarily impeded Car 18" y el reglamento (B4.1.1)
    lo formula "unnecessarily impedes another driver". Acierta 2 de 2 cuando el texto
    coincide literalmente ("Pit lane speeding - 85.9 km/h") y falla cuando no.
  - La decision dice "Unsafe release of car 44 from a pit stop" y el articulo (B1.6.2)
    habla de "released... in an unsafe condition", "could endanger Pit Lane personnel".

Eso es desalineacion lexica: el BGE-multilingue capta el significado, pero BM25 compara
tokens literales y el cross-encoder es solo-ingleis, asi que una redaccion distinta del
mismo incidente deja al articulo correcto fuera del top-k.

La solucion NO es cambiar el LLM ni los embeddings: es EXPANDIR la consulta con variantes
sinonimas del incidente antes de recuperar, generadas con el modelo barato (rol
`translation`, gpt-6-luna). Con esas variantes, la parte densa trae candidatos de mas y
BM25/reranker encuentran los tokens que el reglamento usa de verdad.

Que expandir y que no
---------------------
Solo se expande el texto de RECUPERACION (como la traduccion): la pregunta que ve el LLM
que responde sigue siendo la original. Ademas no se toca el ground truth ni los filtros:
es una capa puramente anterior a la recuperacion.

La expansion conserva los identificadores de articulo que la consulta cite (B1.6.3a, 33.3)
y los numeros que importan (velocidad, km/h): perderlos romperia el `citation boost` de
exact match que ya funciona.

Fallos controlados
------------------
Si el modelo devuelve vacio, basura o revienta, se recupera con la consulta original, que
es exactamente el comportamiento actual: una expansion que falla nunca empeora el sistema.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.common.llm import message_text

# Marcadores de articulo/norma que SIEMPRE hay que conservar tal cual.
ARTICLE_TOKEN_RE = re.compile(
    r"\b(?:[A-F]\d{1,2}(?:\.\d+){1,3}[a-z]?|\d{1,2}(?:\.\d+){2,3})\b", re.IGNORECASE
)
# Valores de MEDIDA (velocidades y similares, siempre con decimal: "85.9", "96.3"): son
# los que aparecen literalmente en el reglamento y BM25 debe encontrarlos. Los ENTEROS
# (nuero de coche "10", turno "2") NO se reinyectan: ensucian la variante con tokens que
# el prompt ya conserva y no ayudan a la coincidencia lexica.
VALUE_TOKEN_RE = re.compile(r"\b\d+\.\d+\b")

EXPANSION_PROMPT = """You are helping a Formula 1 regulation retrieval system beat a known failure:
the stewards' decisions describe an incident with words that differ from the wording used
in the FIA F1 Regulations, so lexical search misses the right article.

Given the question below, write {n} ALTERNATIVE retrieval queries. Each must restate the
SAME incident using synonyms and rephrasings that a regulation DRAFTER would use, so that
they match the vocabulary that appears in the regulations (e.g. "impeded another driver"
appears as "unnecessarily impedes another driver"; "unsafe release" as "released ... in an
unsafe condition"; "left the track and gained an advantage" as "leave the track and gain a
lasting advantage"; "power unit element" as "engine / turbocharger / energy store").

RULES:
- Keep every article number, value and unit verbatim (e.g. "B1.6.3a", "80 km/h", "Turn 2", "Car 27").
- ONE query per line, no numbering, no bullets, no explanations, no preamble.
- Do NOT return the original question, and do not add facts not in the question.
- Concise: a focused retrieval query, not a full sentence with event filler.

QUESTION:
{question}
"""


def _keep_entities(variant: str, original: str) -> str:
    """Re-inyecta los identificadores/numeros de la consulta original si una variante los perdio.

    El prompt pide conservarlos, pero un modelo barato a veces los suelta. Re-inyectarlos
    despues (aunque denote una variante imperfecta) protege el `citation boost` y el maximo
    de coincidencia lexica, que es el punto de la expansion.
    """
    perdidos = []
    for token in ARTICLE_TOKEN_RE.findall(original) + VALUE_TOKEN_RE.findall(original):
        if token not in variant:
            perdidos.append(token)
    if not perdidos:
        return variant
    return f"{variant.strip()} ({', '.join(perdidos)})"


@dataclass
class ExpandResult:
    """La expansion de una consulta, con su trazabilidad."""

    original: str
    variants: list[str] = field(default_factory=list)
    used: bool = False
    reason: str = ""

    @property
    def queries(self) -> list[str]:
        """Consulta original + variantes: la lista con la que recuperar (sin duplicados)."""
        out = [self.original]
        for v in self.variants:
            if v and v != self.original and v not in out:
                out.append(v)
        return out


class QueryExpander:
    """Genera variantes sinonimas de la consulta usando el modelo barato, con cache."""

    def __init__(self, llm=None, enabled: bool = True, n_variants: int = 3) -> None:
        self.enabled = enabled
        self.n_variants = n_variants
        self._llm = llm
        self._cache: dict[str, ExpandResult] = {}
        self.calls = 0

    @property
    def llm(self):
        """Modelo para expandir. Por defecto el economico de traduccion (rol `translation`).

        Reutilizar el rol `translation` no es un accidente: es la misma persona (modelo
        barato, suficiente para una tarea de redaccion corta) y no requiere configuracion
        nueva. Si un dia hace falta mas calidad, se cambia SOLO `LLM_TRANSLATION_MODEL`.
        """
        if self._llm is None:
            from src.common.llm import chat_model

            # Presupuesto corto a proposito: es una tarea de redaccion, no de razonamiento.
            # Con gpt-oss (razonador) un presupuesto bajo se agotaba y devolvia vacio; con
            # gpt-6-luna (no razonador) basta. max_retries=1: si revienta, se usa el original.
            self._llm = chat_model("translation", temperature=0, max_tokens=400, timeout=45, max_retries=1)
        return self._llm

    def expand(self, query: str) -> ExpandResult:
        """Devuelve la consulta original + sus variantes (lo que se debe recuperar)."""
        if not self.enabled:
            return ExpandResult(query, used=False, reason="expansion desactivada")
        if query in self._cache:
            return self._cache[query]
        self.calls += 1
        try:
            raw = message_text(
                self.llm.invoke(EXPANSION_PROMPT.format(question=query, n=self.n_variants))
            ).strip()
        except Exception as exc:
            result = ExpandResult(query, used=False, reason=f"error de modelo: {type(exc).__name__}")
            self._cache[query] = result
            return result

        variantes = []
        if raw:
            for line in raw.splitlines():
                line = line.strip()
                line = re.sub(r"^\d+[.)]\s*", "", line).strip()
                line = line.strip('"').strip("- ")
                if not line:
                    continue
                if line.lower() == query.lower():
                    continue
                line = _keep_entities(line, query)
                if line and line not in variantes:
                    variantes.append(line)
            if len(variantes) > self.n_variants:
                variantes = variantes[: self.n_variants]

        result = ExpandResult(
            query,
            variants=variantes,
            used=bool(variantes),
            reason=(f"expandida con {len(variantes)} variante(s)" if variantes else "modelo devolvio vacio"),
        )
        self._cache[query] = result
        return result