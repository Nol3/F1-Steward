"""Indice FTS5/BM25 sobre los chunks del reglamento, sin Qdrant ni embeddings.

Por que existe
--------------
La recuperacion hibrida del proyecto (Qdrant + BM25 + rerank) es la buena para preguntas
abiertas, pero exige indice vectorial y ~100 MB de modelo. Este modulo ofrece una via
*sparse* pura, con SQLite FTS5 (stdlib), filtros por ano/seccion y ranking BM25: util
para citar articulos exactos, para el triaje de incidentes y para un clon limpio que
solo quiere `regulations_fts.db` sin descargar nada.

No es un sustituto de la verificacion de citas: recuperar un chunk no demuestra que el
modelo lo haya respetado. El endpoint devuelve los hits con su articulo y texto para que
otra capa (o una persona) los cite.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"
DEFAULT_DB = ROOT / "data" / "processed" / "regulations_fts.db"

_TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ÿ][0-9A-Za-zÀ-ÿ._/-]*")
_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "to", "in", "on", "for", "is", "are", "what",
    "which", "with", "by", "at", "as", "be", "it", "that", "this", "from", "under",
    "article", "art", "another", "driver", "car", "cars", "during", "into", "not", "no",
}


def _quote_token(token: str) -> str:
    cleaned = token.strip().strip("._/-").replace('"', "")
    if len(cleaned) < 2:
        return ""
    # En FTS5 una frase entre comillas dobles escapa la puntuacion; doblar comillas por seguridad.
    return '"' + cleaned.replace('"', '""') + '"'


def _query_tokens(query: str) -> list[str]:
    tokens: list[str] = []
    for match in _TOKEN_RE.findall(query or ""):
        cleaned = match.strip().strip("._/-")
        if len(cleaned) >= 2 and cleaned.lower() not in _STOPWORDS and cleaned.lower() not in tokens:
            tokens.append(cleaned.lower())
    return tokens


def fts_query(query: str) -> str:
    """Convierte texto libre en una consulta FTS5 segura de tokens unidos con OR."""
    tokens: list[str] = []
    for match in _TOKEN_RE.findall(query or ""):
        quoted = _quote_token(match)
        if quoted and quoted not in tokens:
            tokens.append(quoted)
    return " OR ".join(tokens)


def load_chunks(path: Path = DEFAULT_CHUNKS) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"No existe el fichero de chunks: {path}")
    chunks: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))
    return chunks


def build_fts_db(
    chunks: Iterable[dict[str, Any]] | Path | str,
    db_path: Path | str = DEFAULT_DB,
    *,
    reset: bool = True,
) -> int:
    """Crea/rebobina la base FTS5; devuelve el numero de chunks indexados."""
    if isinstance(chunks, (str, Path)):
        rows_chunks = load_chunks(Path(chunks))
    else:
        rows_chunks = list(chunks)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if reset and db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
              chunk_id TEXT PRIMARY KEY,
              doc_id TEXT,
              doc_type TEXT,
              year INTEGER,
              section TEXT,
              section_name TEXT,
              article TEXT,
              sub_article TEXT,
              page INTEGER,
              text TEXT,
              body TEXT
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
              chunk_id UNINDEXED,
              article,
              section,
              doc_type,
              body,
              tokenize='unicode61 remove_diacritics 2'
            );
            """
        )
        if reset:
            conn.execute("DELETE FROM chunks")
            conn.execute("DELETE FROM chunks_fts")
        count = 0
        for chunk in rows_chunks:
            if not isinstance(chunk, dict):
                continue
            cid = str(chunk.get("chunk_id") or "").strip()
            text = str(chunk.get("text") or "").strip()
            if not cid or not text:
                continue
            body = str(chunk.get("embed_text") or text).strip()
            year = chunk.get("year")
            try:
                year_int = int(year) if year is not None else None
            except (TypeError, ValueError):
                year_int = None
            page = chunk.get("page")
            try:
                page_int = int(page) if page is not None else None
            except (TypeError, ValueError):
                page_int = None
            article = str(chunk.get("article") or chunk.get("sub_article") or chunk.get("article_id") or "")
            section = str(chunk.get("section") or "")
            doc_type = str(chunk.get("doc_type") or "regulation")
            conn.execute(
                """INSERT OR REPLACE INTO chunks
                   (chunk_id, doc_id, doc_type, year, section, section_name, article, sub_article, page, text, body)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    cid,
                    chunk.get("doc_id"),
                    doc_type,
                    year_int,
                    section,
                    chunk.get("section_name"),
                    article,
                    chunk.get("sub_article"),
                    page_int,
                    text,
                    body,
                ),
            )
            conn.execute(
                "INSERT INTO chunks_fts (chunk_id, article, section, doc_type, body) VALUES (?, ?, ?, ?, ?)",
                (cid, article, section, doc_type, body),
            )
            count += 1
        conn.commit()
        return count
    finally:
        conn.close()


def _row_to_hit(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "chunk_id": row["chunk_id"],
        "doc_id": row["doc_id"],
        "doc_type": row["doc_type"],
        "year": row["year"],
        "section": row["section"],
        "section_name": row["section_name"],
        "article": row["article"],
        "sub_article": row["sub_article"],
        "page": row["page"],
        "text": row["text"],
        "score": float(row["score"]) if row["score"] is not None else None,
        "citation": _citation(row["year"], row["section"], row["article"], row["page"]),
    }


def _citation(year: Any, section: Any, article: Any, page: Any) -> str:
    parts = []
    if year:
        parts.append(f"{year} FIA F1 Regulations")
    if section:
        parts.append(f"Section {section}")
    if article:
        parts.append(f"Art. {article}")
    if page:
        parts.append(f"p. {page}")
    return " | ".join(parts) or "FIA regulations"


def retrieve_rules(
    query: str,
    *,
    db_path: Path | str = DEFAULT_DB,
    year: int | None = None,
    sections: Iterable[str] | None = None,
    doc_types: Iterable[str] | None = None,
    k: int = 5,
) -> list[dict[str, Any]]:
    """Recupera hasta `k` chunks por BM25. Lanza FileNotFoundError si no hay DB."""
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(
            f"No existe el indice FTS5 en {db_path}; ejecuta: python -m src.project1_virtual_steward.fts_store build"
        )
    match_expr = fts_query(query)
    if not match_expr or k <= 0:
        return []
    filters: list[str] = []
    params: list[Any] = [match_expr]
    if year is not None:
        filters.append("c.year = ?")
        params.append(int(year))
    section_list = [str(s).strip() for s in (sections or []) if str(s).strip()]
    if section_list:
        filters.append(f"c.section IN ({','.join('?' for _ in section_list)})")
        params.extend(section_list)
    doc_type_list = [str(d).strip() for d in (doc_types or []) if str(d).strip()]
    if doc_type_list:
        filters.append(f"c.doc_type IN ({','.join('?' for _ in doc_type_list)})")
        params.extend(doc_type_list)
    tokens = _query_tokens(query)
    if not tokens:
        return []
    where = (" AND " + " AND ".join(filters)) if filters else ""
    fetch_limit = max(int(k) * 8, 40)
    params.append(fetch_limit)
    sql = f"""
      SELECT c.chunk_id, c.doc_id, c.doc_type, c.year, c.section, c.section_name,
             c.article, c.sub_article, c.page, c.text, c.body, bm25(chunks_fts) AS score
      FROM chunks_fts
      JOIN chunks c ON c.chunk_id = chunks_fts.chunk_id
      WHERE chunks_fts MATCH ?{where}
      ORDER BY score
      LIMIT ?
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            # Fallback: AND de tokens si la consulta OR tropieza con el tokenizer.
            quoted = [t for t in match_expr.split(" OR ") if t]
            if len(quoted) < 2:
                return []
            params[0] = " AND ".join(quoted[:8])
            rows = conn.execute(sql, params).fetchall()
        # El OR de FTS5 recupera cualquier chunk que comparta UNA palabra; para citar no vale
        # devolver un articulo que solo coincide en "de" o "the". Se exige cobertura minima de
        # tokens de la consulta (40 %, al menos 1) y se ordena por cobertura y luego BM25.
        min_match = 1 if len(tokens) <= 2 else max(2, int(len(tokens) * 0.6 + 0.999))
        hits: list[tuple[int, float, dict[str, Any]]] = []
        for row in rows:
            hit = _row_to_hit(row)
            body = " ".join(
                str(row[key] or "")
                for key in ("article", "section", "text", "body")
            ).lower()
            matched = sum(1 for token in tokens if token in body)
            if matched >= min_match:
                hits.append((matched, float(hit["score"] if hit["score"] is not None else 0.0), hit))
        hits.sort(key=lambda item: (-item[0], item[1]))
        return [hit for _, _, hit in hits[: int(k)]]
    finally:
        conn.close()


def search_predicates(
    predicates: dict[str, Any],
    *,
    seeds: Sequence[str] | None = None,
    db_path: Path | str = DEFAULT_DB,
    k: int = 3,
    year: int | None = None,
    sections: Iterable[str] | None = None,
    doc_types: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Recorre las seeds de un triaje hasta reunir k chunks unicos (como un retriever)."""
    seed_list = list(seeds if seeds is not None else (predicates.get("rag_query_seeds") or []))
    if not seed_list:
        return []
    if sections is None:
        category = predicates.get("category")
        if category in {"collision", "forced_off", "rejoin", "unsafe_rejoin"}:
            sections = ["L"]  # Appendix L; si el corpus local no lo trae, se devuelve vacio
        elif category in {"track_limits", "unsafe_release", "impeding", "safety_car"}:
            sections = ["B"]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for seed in seed_list:
        if len(out) >= k:
            break
        try:
            hits = retrieve_rules(
                seed,
                db_path=db_path,
                year=year,
                sections=sections,
                doc_types=doc_types,
                k=max(1, k),
            )
        except FileNotFoundError:
            raise
        for hit in hits:
            cid = str(hit.get("chunk_id") or "")
            if cid and cid not in seen:
                seen.add(cid)
                entry = dict(hit)
                entry["seed"] = seed
                out.append(entry)
                if len(out) >= k:
                    break
    return out


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="Construir regulations_fts.db desde chunks.jsonl")
    b.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    b.add_argument("--db", type=Path, default=DEFAULT_DB)
    q = sub.add_parser("query", help="Consultar el indice FTS5")
    q.add_argument("query")
    q.add_argument("--db", type=Path, default=DEFAULT_DB)
    q.add_argument("--year", type=int, default=None)
    q.add_argument("--section", action="append", default=None)
    q.add_argument("-k", type=int, default=5)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.cmd == "build":
        count = build_fts_db(args.chunks, args.db)
        print(f"indexados {count} chunks en {args.db}")
        return 0
    hits = retrieve_rules(args.query, db_path=args.db, year=args.year, sections=args.section, k=args.k)
    for index, hit in enumerate(hits, 1):
        preview = str(hit["text"]).replace("\n", " ")[:160]
        print(f"{index}. [{hit['score']:.3f}] {hit['citation']} | {hit['chunk_id']}\n   {preview}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
