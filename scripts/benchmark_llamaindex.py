"""D-6 - Mide la recuperacion de LlamaIndex sobre los mismos 15 casos que LangChain.

Referencia a batir (docs/hallazgos_evaluacion.md §4.1, sobre los mismos 15 casos y k=4):
  - LangChain, core hibrido (dense+BM25+RRF): 0,60 (9/15).
  - LangChain, con expansion de consulta (Mejora n1): 0,76 media (0,73-0,80, N=3).

Este script mide LlamaIndex (QueryFusionRetriever RRF + citation boost) con y sin la
misma expansion compartida, para comparar framework contra framework sin tocar los datos
ni el metodo. Solo recuperacion: determinista, sin LLM de respuesta.

Uso:
    uv run python scripts/benchmark_llamaindex.py            # hibrido puro (vs 0,60)
    uv run python scripts/benchmark_llamaindex.py --expand   # con expansion (vs 0,76)
    uv run python scripts/benchmark_llamaindex.py --k 4

El resultado se vuelca a data/outputs/benchmark_llamaindex.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project1_llamaindex.retriever import LlamaIndexRetriever, citation_matches  # noqa: E402

EVAL_SET_PATH = ROOT / "data" / "processed" / "eval_set.jsonl"
OUT_PATH = ROOT / "data" / "outputs" / "benchmark_llamaindex.json"


def load_samples() -> list[dict]:
    return [json.loads(line) for line in EVAL_SET_PATH.read_text(encoding="utf-8").splitlines()]


def pasada(retriever, samples: list[dict], k: int) -> dict:
    filas, hits = [], 0
    for sample in samples:
        consulta = sample["question"]
        recuperados = retriever.retrieve(consulta, k=k)
        clave = [r["sub_article"] or r["article"] or "" for r in recuperados]
        esperado = sample["expected_article"].lower()
        hit = any(citation_matches(a, esperado) for a in clave)
        hits += int(hit)
        filas.append({
            "sample_id": sample["sample_id"], "expected_article": sample["expected_article"],
            "hit": hit, "retrieved": clave,
        })
        time.sleep(0.1)
    return {"hits": hits, "n": len(filas), "hit_rate": round(hits / len(filas), 4), "casos": filas}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=4)
    parser.add_argument("--expand", action="store_true", help="activa la expansion NATIVA de LlamaIndex (vs 0,76)")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    samples = load_samples()
    print(f"Casos: {len(samples)} (k={args.k})")
    print("Construyendo indices LlamaIndex (embeddings FastEmbed multilingual, local)...")

    resultados = {}
    # Hibrido puro: num_queries=1, comparable al 0,60 de LangChain.
    puro = LlamaIndexRetriever(num_queries=1)
    resultados["hibrido_puro"] = pasada(puro, samples, args.k)

    # Con expansion NATIVA de LlamaIndex (num_queries>1), comparable al 0,76 de LangChain
    # con su expansion. Gasta LLM (genera las variantes), por eso va en el flag --expand.
    if args.expand:
        print("Activando la expansion nativa de LlamaIndex (num_queries=3, gasta LLM)...")
        exp = LlamaIndexRetriever(num_queries=3)
        resultados["con_expansion_nativa"] = pasada(exp, samples, args.k)

    for m, r in resultados.items():
        print(f"{m:22s} : {r['hits']}/{r['n']} = {r['hit_rate']}")

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "k": args.k,
        "framework": "llamaindex",
        "embedding": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
        "fusion": "QueryFusionRetriever reciprocal_rerank + BM25Retriever + citation boost",
        "referencia_langchain_hallazgos": {"core": 0.60, "con_expansion_media_N3": 0.76},
        "resultados": resultados,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nInforme: {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())