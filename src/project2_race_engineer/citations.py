"""Verificacion de citas end-to-end (P0.4) para la respuesta final del Race Engineer.

Que hace y que NO hace
----------------------
1. Extrae los articulos que el texto final cita (mismo esquema que el Virtual Steward: B1.9.1,
   33.3, etc.).
2. Comprueba que cada articulo existe en las fuentes recuperadas (`citation_matches`). Si no
   existe, la cita se marca `invalid` y `verified=False`: es una cita inventada o traida de otro
   contexto y el cliente puede bloquearla/avisar.
3. Para las validas devuelve la fuente que mejor cubre la afirmacion, una cita textual (la frase
   de la fuente con mayor solapamiento lexico con las frases del texto que mencionan el articulo) y
   un `support` numerico (solapamiento de tokens). Ese numero es una **senal determinista**, no una
   NLI: prudentemente, `verified` significa "el articulo existe en las fuentes y tiene evidencia
   textual adjunta", no "un juez semantico ha demostrado la implicacion". Asi se explica en la UI.
"""

from __future__ import annotations

import re
from typing import Any

from src.project1_virtual_steward.hybrid_retriever import (
    CLASSIC_SCHEME_RE,
    NEW_SCHEME_RE,
    citation_matches,
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+", re.UNICODE)
_CITATION_CUE_RE = re.compile(r"(?:art(?:[íi]culo)?\.?|art\.|article|regla|rule)\s*$", re.IGNORECASE)


def _tokens(texto: str) -> set[str]:
    return {token.lower() for token in _TOKEN_RE.findall(texto or "") if len(token) >= 4}


def _split_sentences(texto: str) -> list[str]:
    if not texto or not texto.strip():
        return []
    partes = [parte.strip() for parte in re.split(r"(?<=[.!?])\s+|\n+", texto) if parte.strip()]
    return partes or [texto.strip()]


def mentioned_articles(texto: str) -> list[str]:
    """Articulos citados en el texto, deduplicados y en orden de primera aparicion."""
    encontrados: list[str] = []
    for candidato in NEW_SCHEME_RE.findall(texto or ""):
        encontrados.append(candidato.lower())
    for coincidencia in CLASSIC_SCHEME_RE.finditer(texto or ""):
        prefijo = (texto or "")[: coincidencia.start()]
        if _CITATION_CUE_RE.search(prefijo):
            encontrados.append(coincidencia.group(1).lower())
    return list(dict.fromkeys(encontrados))


def _overlap(claim_tokens: set[str], texto_fuente: str) -> float:
    if not claim_tokens:
        return 0.0
    tokens_fuente = _tokens(texto_fuente)
    return round(len(claim_tokens & tokens_fuente) / len(claim_tokens), 4)


def _best_quote(claim_tokens: set[str], texto_fuente: str) -> str:
    """Frase de la fuente con mayor solapamiento con la afirmacion (o la primera si empatan)."""
    frases = _split_sentences(texto_fuente)
    if not frases:
        return ""
    mejor = max(enumerate(frases), key=lambda par: (_overlap(claim_tokens, par[1]), -par[0]))[1].strip()
    return mejor if len(mejor) <= 400 else mejor[:399].rstrip() + "…"


def build_citations(answer_text: str, sources_detail: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Construye la lista verificable de citas para la respuesta final.

    `sources_detail` es la lista que deja `regulations_node` en el estado:
    {article, sub_article, citation, section, page, year, score, text, ...}.
    """
    fuentes = list(sources_detail or [])
    resultado: list[dict[str, Any]] = []
    for articulo in mentioned_articles(answer_text):
        coincidencias = [
            (indice, fuente)
            for indice, fuente in enumerate(fuentes)
            if citation_matches(
                str(fuente.get("sub_article") or fuente.get("article") or ""), articulo
            )
        ]
        if not coincidencias:
            resultado.append(
                {
                    "article": articulo,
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
            )
            continue

        frases = _split_sentences(answer_text)
        frases_citadas = [frase for frase in frases if articulo in frase.lower()]
        claim_text = " ".join(frases_citadas) if frases_citadas else (answer_text or "")
        claim_tokens = _tokens(claim_text)

        mejor: tuple[tuple[float, float], int, dict[str, Any], str] | None = None
        for indice, fuente in coincidencias:
            texto_fuente = str(fuente.get("text") or "")
            solapamiento = _overlap(claim_tokens, texto_fuente)
            try:
                score = float(fuente.get("score") or 0.0)
            except (TypeError, ValueError):
                score = 0.0
            clave = (solapamiento, score)
            if mejor is None or clave > mejor[0]:
                mejor = (clave, indice, fuente, texto_fuente)

        assert mejor is not None
        (solapamiento, _score), indice, fuente, texto_fuente = mejor
        resultado.append(
            {
                "article": articulo,
                "status": "valid",
                "verified": True,
                "source_index": indice + 1,
                "source": fuente.get("citation"),
                "page": fuente.get("page"),
                "year": fuente.get("year"),
                "section": fuente.get("section"),
                "evidence": _best_quote(claim_tokens, texto_fuente),
                "support": solapamiento,
                "reason": None,
            }
        )
    return resultado
