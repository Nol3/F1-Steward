"""D-6 - Port a LlamaIndex de la recuperacion hibrida del Virtual Steward.

Que es y que NO es
------------------
Es la comparativa que el roadmap se propuso desde el Hito 1.3 y nunca hizo: la MISMA
tuberia (ingesta + recuperacion hibrida + verificacion de citas) implementada con
LlamaIndex, para comparar ergonomia y calidad de recuperacion contra LangChain.

Para que la comparacion sea JUSTA hay una decision central:
  - Se reutilizan los MISMOS 1672 chunks de `data/processed/chunks.jsonl` (producidos por
    la ingesta de LangChain). No se re-parten los PDFs con `SentenceSplitter`: eso cambiaria
    los fragmentos y la comparacion dejaria de ser "mismo corpus, distinto framework" para
    convertirse en "distinta ingesta", que es exactamente lo que no interesa comparar.
  - Se usa el MISMO modelo de embeddings multilingual
    (`sentence-transformers/paraphrase-multilingual-mpnet-base-v2`) via FastEmbed: mismo
    espacio vectorial, para que la diferencia sea del framework de recuperacion, no del
    modelo.

Lo que SI es de LlamaIndex (y por tanto lo que se compara):
  - VectorStoreIndex (lado denso) + BM25Retriever (lado sparse) + QueryFusionRetriever
    con `mode="reciprocal_rerank"` (RRF), replicando el EnsembleRetriever de LangChain.
  - Un `BaseNodePostprocessor` propio que replica el `citation boost` de LangChain: si la
    consulta cita un articulo (`B1.6.3`), sus chunks suben. Es logica de dominio, no del
    framework, y se porta a su API para que la comparativa cubra la misma superficie.

Metrica, identica a la referencia
---------------------------------
`retrieval_hit` (determinista): esta el articulo esperado entre las k fuentes recuperadas,
sobre los MISMO 15 casos de `eval_set.jsonl`. La referencia LangChain registrada es 0,60
(core hibrido) / 0,76 (con expansion), en `docs/hallazgos_evaluacion.md` §4.1.

Uso:
    uv run python scripts/benchmark_llamaindex.py            # hibrido puro, k=4
    uv run python scripts/benchmark_llamaindex.py --expand   # con la expansion compartida
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.schema import TextNode
from llama_index.embeddings.fastembed import FastEmbedEmbedding
from llama_index.retrievers.bm25 import BM25Retriever

ROOT = Path(__file__).resolve().parents[2]
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
MODELO_EMBED = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"

# Identificadores de articulo (mismo patron que hybrid_retriever.py, se copia a proposito
# para que cada framework sea autocontenido en su comparativa).
NEW_SCHEME_RE = re.compile(r"\b([A-F]\d{1,2}(?:\.\d+){1,3}[a-z]?)\b", re.IGNORECASE)
CLASSIC_SCHEME_RE = re.compile(r"\b(\d{1,2}(?:\.\d+){1,3})\b")
CITATION_CUE_RE = re.compile(r"(?:article|art\.?|regulation|rule|breach\s+of)\s+$", re.IGNORECASE)


def citation_matches(chunk_key: str, wanted: str) -> bool:
    """Coincidencia jerarquica de articulo (misma semantica que LangChain)."""
    if not chunk_key or not wanted:
        return False

    def parts(value: str) -> tuple[str, ...]:
        raw = tuple(value.lower().split("."))
        return raw[:-1] + (raw[-1].rstrip("abcdefgh"),) if raw else raw

    a, b = parts(chunk_key), parts(wanted)
    return a[: len(b)] == b or b[: len(a)] == a


def extract_article_ids(query: str) -> list[str]:
    found = set()
    for candidate in NEW_SCHEME_RE.findall(query):
        found.add(candidate.lower())
    for match in CLASSIC_SCHEME_RE.finditer(query):
        if CITATION_CUE_RE.search(query[: match.start()]):
            found.add(match.group(1).lower())
    return sorted(found)


def nodos_desde_chunks() -> list[TextNode]:
    """Construye los nodos LlamaIndex desde los chunks de LangChain (mismo corpus).

    `text` es `embed_text` (con cabecera contextual): es lo que indexa LangChain tanto en
    Qdrant como en BM25, y es lo que permite recuperar un sub-articulo huerfano. Los
    metadatos llevan lo necesario para citar al devolver el resultado.
    """
    nodos = []
    for linea in CHUNKS_PATH.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        chunk = json.loads(linea)
        nodos.append(
            TextNode(
                text=chunk["embed_text"],
                metadata={
                    "chunk_id": chunk["chunk_id"],
                    "doc_id": chunk["doc_id"],
                    "year": chunk["year"],
                    "section": chunk["section"],
                    "section_name": chunk["section_name"],
                    "article": chunk.get("article") or "",
                    "article_title": chunk.get("article_title") or "",
                    "sub_article": chunk.get("sub_article") or "",
                    "page": chunk.get("page") or 0,
                    "text": chunk["text"],
                    "doc_type": chunk.get("doc_type", "regulation"),
                },
            )
        )
    return nodos


class CitationBoostPostprocessor(BaseNodePostprocessor):
    """Replica el `citation boost` de LangChain: sube los chunks del articulo citado.

    Es logica de dominio (si el usuario cita un articulo, se va a buscar ESE articulo),
    no del framework. Se porta a la API de node postprocessors de LlamaIndex para que la
    comparativa cubra la misma superficie de comportamiento.
    """

    def _postprocess_nodes(self, nodes, query_bundle):
        ids = extract_article_ids(query_bundle.query_str)
        if not ids:
            return nodes

        # Escalar la score de los que coinciden por encima del maximo no-boosted.
        boosting = [
            n for n in nodes
            if citation_matches(
                n.node.metadata.get("sub_article") or n.node.metadata.get("article") or "", ids[0]
            )
        ]
        if not boosting:
            return nodes
        top = max((n.score or 0.0) for n in nodes)
        boosting.sort(key=lambda n: n.score or 0.0, reverse=True)
        for i, n in enumerate(boosting):
            n.score = top + 0.1 - i * 0.0001
        boost_ids = {id(n.node) for n in boosting}
        orden = boosting + [n for n in nodes if id(n.node) not in boost_ids]
        return orden


class LlamaIndexRetriever:
    """Dense (VectorStoreIndex) + sparse (BM25) + RRF + citation boost."""

    def __init__(self, num_queries: int = 1, use_async: bool = True, chunk_limit: int | None = None) -> None:
        self.num_queries = num_queries
        self.use_async = use_async
        from llama_index.llms.openai import OpenAI as OpenAILLM

        Settings.embed_model = FastEmbedEmbedding(model_name=MODELO_EMBED)
        # `QueryFusionRetriever` resuelve `Settings.llm` EN EL __init__ aunque num_queries=1
        # (solo lo instancia: no lo llama). Hay que darle uno compatible o revienta pidiendo
        # OPENAI_API_KEY. Se apunta al agregador del proyecto (OpenCode Go, API de OpenAI) con
        # el modelo barato del rol `translation`. Con num_queries=1 no se gasta nada; con
        # num_queries>1 se genera la consulta con este modelo.
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        import os

        base_url = "https://opencode.ai/zen/go/v1"
        api_key = os.getenv("OPENCODE_API_KEY", "").strip()
        Settings.llm = OpenAILLM(
            model="glm-5.3-flash",  # sirve por /chat/completions (ver api_flavor en src/common/llm.py)
            api_key=api_key or "no-op",
            api_base=base_url if api_key else "https://opencode.ai/zen/go/v1",
        )
        self.nodos = nodos_desde_chunks()
        if chunk_limit:
            self.nodos = self.nodos[:chunk_limit]
        self.index = VectorStoreIndex(self.nodos)
        self.vector_retriever = self.index.as_retriever(similarity_top_k=20)
        self.bm25 = BM25Retriever.from_defaults(nodes=self.nodos, similarity_top_k=20)
        # `num_queries=1` = sin generacion de variantes por el LLM (hibrido puro, la pasada
        # comparable al 0,60 de LangChain). `num_queries>1` activa la EXPANSION NATIVA de
        # LlamaIndex (el equivalente a la Mejora n1 de LangChain): el LLM genera variantes de
        # la consulta y se fusionan todas con RRF. Asi cada framework se compara con SU
        # expansion, que es lo que de verdad se quiere comparar.
        self.fusion = QueryFusionRetriever(
            [self.vector_retriever, self.bm25],
            similarity_top_k=10,
            num_queries=num_queries,
            mode="reciprocal_rerank",  # RRF, el mismo metodo que usa EnsembleRetriever
            # `use_async=True` es lo natural para el benchmark; en pytest el event loop se
            # queda esperando el resultado async si no hay loop corriendo.
            use_async=use_async,
            verbose=False,
        )

    def retrieve(self, query: str, k: int = 4) -> list[dict]:
        """Recupera los k mejores nodos. Devuelve dicts con metadatos + score (llamada simple),
        para que el benchmark y la comparativa no dependan de tipos internos de LlamaIndex."""
        nodos_scored = self.fusion.retrieve(query)
        # Citation boost: igual que LangChain lo aplica despues de la fusion.
        boost = CitationBoostPostprocessor()
        nodos_scored = boost.postprocess_nodes(nodos_scored, query_str=query)
        out = []
        for ns in nodos_scored[:k]:
            meta = ns.node.metadata
            out.append(
                {
                    "chunk_id": meta.get("chunk_id"),
                    "sub_article": meta.get("sub_article") or meta.get("article") or "",
                    "article": meta.get("article") or "",
                    "score": round(float(ns.score or 0.0), 4),
                    "text": ns.node.text,
                }
            )
        return out