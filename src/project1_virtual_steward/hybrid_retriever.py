"""Hito 1.2 - Busqueda hibrida (dense + BM25) con reranking.

Por que hibrida y no solo embeddings
------------------------------------
Medido sobre el corpus real: una pregunta como "que sancion aplica el articulo B1.6.3a"
necesita DOS cosas distintas que ningun metodo da solo.

  - Los embeddings capturan significado ("limite de velocidad en el pit lane" ~ "speeding in
    the pit lane") pero son malos con identificadores exactos: `B1.6.3a` es un token raro y
    el vector lo diluye.
  - BM25 captura el identificador literal pero no entiende parafrasis.

Se combinan con Reciprocal Rank Fusion (RRF) via `EnsembleRetriever`, y encima se aplica un
reranker cross-encoder (FlashRank, local, sin clave de API) que reordena los candidatos
leyendo la consulta y el fragmento juntos.

Ademas se aplica un `citation boost` especifico de este dominio: si la consulta menciona un
articulo concreto (`B1.6.3a`, `33.3`), los chunks de ese articulo suben. Es la respuesta al
hallazgo del corpus (la FIA cambio de esquema de numeracion en 2026 y las decisiones citan
articulos literalmente).

Uso:
    uv run python -m src.project1_virtual_steward.hybrid_retriever --build
    uv run python -m src.project1_virtual_steward.hybrid_retriever --query "sanction for pit lane speeding" --k 5
    uv run python -m src.project1_virtual_steward.hybrid_retriever --query "track limits" --section B --no-rerank
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from langchain_classic.retrievers import EnsembleRetriever
from langchain_community.embeddings import FastEmbedEmbeddings
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore

ROOT = Path(__file__).resolve().parents[2]
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
QDRANT_PATH = ROOT / "data" / "qdrant"
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
DEFAULT_RERANKER = "ms-marco-MiniLM-L-12-v2"
COLLECTION = "fia_regulations"

# Cache de vector stores a nivel de proceso. Ver `HybridRetriever._get_vectorstore`:
# Qdrant local bloquea la carpeta y no tolera dos clientes simultaneos en el mismo proceso.
_VECTORSTORE_CACHE: dict[tuple[str, str], QdrantVectorStore] = {}

# Un identificador de articulo en cualquiera de los dos esquemas de la FIA.
# Esquema NUEVO (2026+): lleva prefijo de seccion -> 'B1.6.3a'. Es inequivoco.
NEW_SCHEME_RE = re.compile(r"\b([A-F]\d{1,2}(?:\.\d+){1,3}[a-z]?)\b", re.IGNORECASE)
# Esquema CLASICO (<=2025): '33.3'. Ambiguo por si solo: '80.1' (una velocidad) tiene la
# misma forma, asi que solo se acepta si va precedido de una palabra de citacion.
CLASSIC_SCHEME_RE = re.compile(r"\b(\d{1,2}(?:\.\d+){1,3})\b")
CITATION_CUE_RE = re.compile(r"(?:article|art\.?|regulation|rule|breach\s+of)\s+$", re.IGNORECASE)
STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "to", "in", "on", "for", "is", "are", "what", "which",
    "with", "by", "at", "as", "be", "it", "that", "this", "from", "under", "article", "art",
}


def citation_matches(chunk_key: str, wanted: str) -> bool:
    """True si un identificador de chunk cubre el articulo citado (o al reves).

    Se comparan COMPONENTES jerarquicos, no prefijos de texto. La diferencia es real:
      - Comparando strings, `"b1.6.3a".startswith("b1")` es True y TODOS los articulos B1
        entran como coincidencia exacta; la recuperacion se llena de ruido.
      - Comparando componentes, `("b1","6","3")` vs `("b1","1","2")` no coinciden.

    Casos que cubre:
      chunk b1.6.3  + cita b1.6.3a  -> coincide (la letra es el apartado dentro del chunk)
      chunk b1.6.3  + cita b1.6     -> coincide (piden el padre)
      chunk b1.6.3  + cita b1       -> coincide (piden el articulo entero)
      chunk b1.1.2  + cita b1.6.3a  -> NO coincide
    """
    if not chunk_key or not wanted:
        return False

    def parts(value: str) -> tuple[str, ...]:
        # La letra final del apartado ('3a') es un refinamiento de '3', no otra rama.
        raw = tuple(value.lower().split("."))
        return raw[:-1] + (raw[-1].rstrip("abcdefgh"),) if raw else raw

    a, b = parts(chunk_key), parts(wanted)
    return a[: len(b)] == b or b[: len(a)] == a


def citation_closeness(chunk_key: str, article_ids: list[str]) -> int:
    """Distancia en niveles entre el chunk y el articulo citado (menor = mas cercano).

    Sirve para ordenar las coincidencias exactas: si piden `B1.8.6`, el chunk `B1.8.6`
    (distancia 0) debe ir antes que el del articulo `B1` completo (distancia 2).
    """
    if not chunk_key or not article_ids:
        return 99
    depth = len(chunk_key.lower().split("."))
    return min(abs(depth - len(wanted.split("."))) for wanted in article_ids)


@dataclass
class RetrievedChunk:
    """Resultado de recuperacion con trazabilidad para citar."""

    chunk_id: str
    doc_id: str
    year: int
    section: str
    section_name: str
    article: str | None
    article_title: str | None
    sub_article: str | None
    page: int | None
    score: float
    text: str
    doc_type: str = "regulation"
    exact_match: bool = False
    # Planos del reglamento (Appendix C3). El chunk es TEXTO del reglamento que cita el dibujo; la
    # ruta va en el metadato para que la respuesta pueda devolver la imagen. Es el mismo patron que
    # ya usa el proyecto con los PNG de telemetria: el modelo recibe la RUTA, no los datos.
    drawings: list[int] = field(default_factory=list)
    images: list[str] = field(default_factory=list)

    @property
    def citation(self) -> str:
        """Etiqueta legible para citar en la respuesta final."""
        parts = [f"{self.year} FIA F1 Regulations"]
        parts.append(f"Seccion {self.section} ({self.section_name})")
        if self.article:
            parts.append(f"Art. {self.sub_article or self.article}")
        if self.page:
            parts.append(f"p. {self.page}")
        return " | ".join(parts)


def chunks_to_documents(chunks: list[dict]) -> list[Document]:
    """Convierte los chunks a Documents de LangChain.

    `page_content` es el texto CON cabecera contextual: es lo que se indexa tanto en el
    vector store como en BM25. Sin la cabecera, el chunk de un sub-articulo huerfano no
    contiene ni el numero de articulo ni el ano, y se vuelve irrecuperable.
    """
    return [
        Document(
            page_content=chunk["embed_text"],
            metadata={
                "chunk_id": chunk["chunk_id"],
                "doc_id": chunk["doc_id"],
                "year": chunk["year"],
                "section": chunk["section"],
                "section_name": chunk["section_name"],
                "article": chunk["article"] or "",
                "article_title": chunk["article_title"] or "",
                "sub_article": chunk["sub_article"] or "",
                "page": chunk["page"] or 0,
                "text": chunk["text"],
                "doc_type": chunk["doc_type"],
                # Opcionales: solo los llevan los chunks de planos. Se pasan con `get` para que los
                # chunks de texto sigan funcionando igual — un campo nuevo no puede romper lo viejo.
                "drawings": chunk.get("drawings") or [],
                "images": chunk.get("images") or [],
            },
        )
        for chunk in chunks
    ]


class HybridRetriever:
    """Dense (Qdrant + BGE) + sparse (BM25) + RRF + reranking cross-encoder."""

    def __init__(
        self,
        chunks_path: Path = CHUNKS_PATH,
        qdrant_path: Path = QDRANT_PATH,
        model_name: str = DEFAULT_MODEL,
        reranker_model: str = DEFAULT_RERANKER,
        weights: tuple[float, float] = (0.5, 0.5),
    ) -> None:
        self.chunks_path = chunks_path
        self.qdrant_path = qdrant_path
        self.model_name = model_name
        self.reranker_model = reranker_model
        self.weights = weights
        self._embeddings: FastEmbedEmbeddings | None = None
        self._vectorstore: QdrantVectorStore | None = None
        self._reranker = None
        self._bm25_cache: dict[str, BM25Retriever] = {}
        self.documents: list[Document] = []

    # ------------------------------------------------------------------ build
    def build(self, force: bool = False) -> dict:
        """Indexa los chunks en Qdrant y prepara el indice BM25."""
        if not self.chunks_path.exists():
            raise FileNotFoundError(
                f"Falta {self.chunks_path}. Ejecuta antes: "
                "uv run python -m src.project1_virtual_steward.ingest"
            )
        self._load_documents()

        if force and self.qdrant_path.exists():
            # Invalidar el cliente cacheado ANTES de borrar la carpeta: si no, queda un
            # cliente apuntando a un indice que ya no existe.
            _VECTORSTORE_CACHE.pop((str(self.qdrant_path), COLLECTION), None)
            self._vectorstore = None
            shutil.rmtree(self.qdrant_path)

        started = time.perf_counter()
        if force or not self.qdrant_path.exists():
            self._vectorstore = QdrantVectorStore.from_documents(
                self.documents,
                embedding=self.embeddings,
                path=str(self.qdrant_path),
                collection_name=COLLECTION,
            )
            _VECTORSTORE_CACHE[(str(self.qdrant_path), COLLECTION)] = self._vectorstore
        else:
            self._vectorstore = self._get_vectorstore()
        elapsed = time.perf_counter() - started
        return {
            "documents": len(self.documents),
            "embedding_model": self.model_name,
            "index_seconds": round(elapsed, 2),
            "qdrant_path": str(self.qdrant_path),
        }

    @property
    def embeddings(self) -> FastEmbedEmbeddings:
        """Embeddings MULTILINGUES, en local, sin clave de API ni coste por token.

        El modelo por defecto tiene que ser multilingue, no solo por comodidad: el corpus
        esta en ingles y las preguntas llegan en espanol. Con un modelo monolingue
        (`bge-small-en`), "que sancion se aplica si un piloto sale de la pista" no recuperaba
        NADA relacionado (devolvia A2.4.2, A7, C18.4.5) porque la consulta y los documentos
        viven en espacios distintos. Medido, no supuesto.
        """
        if self._embeddings is None:
            self._embeddings = FastEmbedEmbeddings(model_name=self.model_name)
        return self._embeddings

    def _get_vectorstore(self) -> QdrantVectorStore:
        """Devuelve el vector store, compartido a nivel de proceso.

        Qdrant en modo local (carpeta en disco) toma un lock exclusivo sobre la carpeta y no
        admite dos clientes en el mismo proceso: crear un `HybridRetriever` por consulta sin
        esta cache revienta con 'Storage folder ... is already accessed by another instance'.
        """
        key = (str(self.qdrant_path), COLLECTION)
        if key not in _VECTORSTORE_CACHE:
            _VECTORSTORE_CACHE[key] = QdrantVectorStore.from_existing_collection(
                embedding=self.embeddings,
                path=str(self.qdrant_path),
                collection_name=COLLECTION,
            )
        self._vectorstore = _VECTORSTORE_CACHE[key]
        return self._vectorstore

    @property
    def reranker(self):
        """FlashRank: cross-encoder local en ONNX. Cohere habria exigido otra clave."""
        if self._reranker is None:
            from flashrank import Ranker

            self._reranker = Ranker(model_name=self.reranker_model)
        return self._reranker

    # ------------------------------------------------------------------ query
    @staticmethod
    def extract_article_ids(query: str) -> list[str]:
        """Saca identificadores de articulo citados en la consulta.

        Dos esquemas, y solo uno es inequivoco:
          - `B1.6.3a` (2026+): el prefijo de seccion lo delata. Se acepta siempre.
          - `33.3` (<=2025): tiene la misma forma que un dato numerico, asi que exigimos una
            palabra de citacion delante. Sin esto, "speeding at 80.1 km/h" devuelve el
            articulo inexistente '80.1' y ensucia la recuperacion.
        """
        found = set()
        for candidate in NEW_SCHEME_RE.findall(query):
            found.add(candidate.lower())
        for match in CLASSIC_SCHEME_RE.finditer(query):
            if CITATION_CUE_RE.search(query[: match.start()]):
                found.add(match.group(1).lower())
        return sorted(found)

    @staticmethod
    def _matches_meta(meta: dict, year: int | None, section: str | None, doc_type: str | None) -> bool:
        """Predicado de filtrado unico, aplicado en Python.

        NO basta con filtrar el lado denso: BM25 no soporta filtros, asi que la fusion RRF
        reinyecta chunks que el filtro habia excluido. El filtro tiene que aplicarse al
        resultado fusionado (y al corpus de BM25) o miente.
        """
        if year is not None and meta.get("year") != year:
            return False
        if section and str(meta.get("section", "")).upper() != section.upper():
            return False
        if doc_type and meta.get("doc_type") != doc_type:
            return False
        return True

    def _filtered_documents(self, year, section, doc_type) -> list[Document]:
        if not any(x is not None for x in (year, section, doc_type)):
            return self._load_documents()
        return [
            doc for doc in self._load_documents() if self._matches_meta(doc.metadata, year, section, doc_type)
        ]

    def _get_bm25(self, year, section, doc_type) -> BM25Retriever:
        """BM25 se cachea por combinacion de filtros: re-tokenizar 1573 docs en cada
        consulta seria tirar latencia."""
        key = f"{year}|{section}|{doc_type}"
        if key not in self._bm25_cache:
            self._bm25_cache[key] = BM25Retriever.from_documents(
                self._filtered_documents(year, section, doc_type)
            )
        return self._bm25_cache[key]

    def _exact_article_docs(self, article_ids: list[str], year, section, doc_type) -> list[Document]:
        """Trae los chunks del articulo citado literalmente en la consulta.

        Sin esto, preguntar 'que dice el B1.6.3a' depende de que el embedding y BM25 lo
        saquen por su cuenta, y a veces el articulo no aparece ni entre los 20 candidatos.
        Si el usuario cita un articulo, se va a buscarlo de forma determinista.
        """
        if not article_ids:
            return []
        out = []
        for doc in self._load_documents():
            if not self._matches_meta(doc.metadata, year, section, doc_type):
                continue
            key = doc.metadata.get("sub_article") or doc.metadata.get("article") or ""
            if any(citation_matches(key, wanted) for wanted in article_ids):
                out.append(doc)
            if len(out) >= 8:  # no ahogar al reranker si citan algo muy generico
                break
        return out

    def _citation_boost(self, article_ids: list[str], results: list[RetrievedChunk]) -> list[RetrievedChunk]:
        """Coloca delante los chunks del articulo citado, del mas especifico al mas general."""
        if not article_ids:
            return results
        exact = [r for r in results if r.exact_match]
        others = [r for r in results if not r.exact_match]
        if not exact:
            return results
        exact.sort(key=lambda r: citation_closeness(r.sub_article or r.article or "", article_ids))
        top = max([r.score for r in results] or [1.0])
        top = top if top > 0 else 1.0
        for idx, item in enumerate(exact):
            item.score = round(top + 0.1 - idx * 0.0001, 4)
        return exact + others

    def _load_documents(self) -> list[Document]:
        """Carga los chunks en memoria (se cachea: BM25 necesita el corpus entero)."""
        if not self.documents:
            if not self.chunks_path.exists():
                raise FileNotFoundError(
                    f"Falta {self.chunks_path}. Ejecuta antes: "
                    "uv run python -m src.project1_virtual_steward.ingest"
                )
            chunks = [
                json.loads(line)
                for line in self.chunks_path.read_text(encoding="utf-8").splitlines()
            ]
            self.documents = chunks_to_documents(chunks)
        return self.documents

    def query(
        self,
        text: str,
        k: int = 5,
        candidates: int = 20,
        rerank: bool = True,
        year: int | None = None,
        section: str | None = None,
        doc_type: str | None = None,
    ) -> list[RetrievedChunk]:
        """Devuelve los k mejores chunks para `text`.

        Orden de las operaciones (importa):
          1. Busqueda exacta por articulo citado (determinista).
          2. Fusion densa + BM25 con RRF, ambas restringidas al filtro.
          3. Reranking cross-encoder sobre los candidatos.
          4. Boost de cita, para que el articulo pedido quede el primero.
        """
        self._load_documents()
        article_ids = self.extract_article_ids(text)

        # Un filtro que no deja pasar nada debe devolver vacio, no reventar: BM25 no sabe
        # construir un indice sobre cero documentos.
        if not self._filtered_documents(year, section, doc_type):
            return []

        vectorstore = self._get_vectorstore()
        dense = vectorstore.as_retriever(
            search_kwargs={
                "k": candidates,
                "filter": self._build_filter(year, section, doc_type),
            }
        )
        sparse = self._get_bm25(year, section, doc_type)
        sparse.k = candidates
        ensemble = EnsembleRetriever(
            retrievers=[dense, sparse], weights=[self.weights[0], self.weights[1]]
        )

        exact_docs = self._exact_article_docs(article_ids, year, section, doc_type)
        exact_ids = {doc.metadata["chunk_id"] for doc in exact_docs}

        seen: set[str] = set()
        ordered: list[Document] = []
        for doc in [*exact_docs, *ensemble.invoke(text)]:
            chunk_id = doc.metadata["chunk_id"]
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            ordered.append(doc)

        results = [
            RetrievedChunk(
                chunk_id=doc.metadata["chunk_id"],
                doc_id=doc.metadata["doc_id"],
                year=doc.metadata["year"],
                section=doc.metadata["section"],
                section_name=doc.metadata["section_name"],
                article=doc.metadata["article"] or None,
                article_title=doc.metadata["article_title"] or None,
                sub_article=doc.metadata["sub_article"] or None,
                page=doc.metadata["page"] or None,
                score=0.0,
                text=doc.metadata["text"],
                doc_type=doc.metadata.get("doc_type", "regulation"),
                exact_match=doc.metadata["chunk_id"] in exact_ids,
                drawings=list(doc.metadata.get("drawings") or []),
                images=list(doc.metadata.get("images") or []),
            )
            for doc in ordered
        ]

        if rerank:
            results = self._rerank(text, results)
        else:
            # Sin cross-encoder el orden de RRF es el criterio: puntua por posicion invertida.
            results = [
                RetrievedChunk(**{**asdict(item), "score": round(1.0 / (rank + 1), 4)})
                for rank, item in enumerate(results)
            ]

        results = self._citation_boost(article_ids, results)
        return results[:k]

    def _build_filter(self, year: int | None, section: str | None, doc_type: str | None):
        """Filtro de metadatos para Qdrant (permite 'solo Seccion B' o 'solo 2026')."""
        from qdrant_client import models as qmodels

        conditions = []
        if year is not None:
            conditions.append(qmodels.FieldCondition(key="metadata.year", match=qmodels.MatchValue(value=year)))
        if section:
            conditions.append(
                qmodels.FieldCondition(key="metadata.section", match=qmodels.MatchValue(value=section.upper()))
            )
        if doc_type:
            conditions.append(
                qmodels.FieldCondition(key="metadata.doc_type", match=qmodels.MatchValue(value=doc_type))
            )
        if not conditions:
            return None
        return qmodels.Filter(must=conditions)

    def _rerank(self, query: str, results: list[RetrievedChunk], top_n: int | None = None) -> list[RetrievedChunk]:
        from flashrank import RerankRequest

        if not results:
            return results
        passages = [
            {"id": idx, "text": item.text[:2000], "meta": {}}
            for idx, item in enumerate(results)
        ]
        reranked = self.reranker.rerank(RerankRequest(query=query, passages=passages))
        out = []
        for entry in reranked:
            item = results[entry["id"]]
            out.append(RetrievedChunk(**{**asdict(item), "score": round(float(entry["score"]), 4)}))
        return out[: top_n or len(out)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="construye el indice (Qdrant + BM25)")
    parser.add_argument("--force", action="store_true", help="reconstruye desde cero")
    parser.add_argument("--query", help="consulta a resolver")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--candidates", type=int, default=20, help="candidatos antes del reranking")
    parser.add_argument("--section", help="filtra por seccion (A/B/C/F)")
    parser.add_argument("--year", type=int)
    parser.add_argument("--no-rerank", action="store_true", help="solo fusion RRF (para comparar)")
    args = parser.parse_args()

    retriever = HybridRetriever()

    if args.build or not QDRANT_PATH.exists():
        print("Construyendo indice...")
        info = retriever.build(force=args.force)
        print(f"  {info['documents']} chunks indexados en {info['index_seconds']} s")
        print(f"  modelo de embeddings: {info['embedding_model']}")
        print(f"  indice: {info['qdrant_path']}")
        if not args.query:
            return 0

    if not args.query:
        parser.print_help()
        return 0

    print(f"\nConsulta: {args.query!r}")
    if ids := retriever.extract_article_ids(args.query):
        print(f"Articulos citados en la consulta: {ids}")
    print(f"(reranking: {'no' if args.no_rerank else 'si'})\n")

    started = time.perf_counter()
    results = retriever.query(
        args.query, k=args.k, candidates=args.candidates,
        rerank=not args.no_rerank, section=args.section, year=args.year,
    )
    elapsed = time.perf_counter() - started

    for rank, item in enumerate(results, 1):
        print(f"{rank}. [{item.score:+.4f}] {item.chunk_id}")
        print(f"   {item.citation}")
        if item.article_title:
            print(f"   {item.article_title}")
        print(f"   {item.text[:220].replace(chr(10), ' ')}...")
        print()
    print(f"{len(results)} resultados en {elapsed:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
