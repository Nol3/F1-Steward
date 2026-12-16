"""Medicion antes/despues de la expansion de consulta (Mejora nº 1).

Compara, sobre los MISMO 15 casos de `eval_set.jsonl`, la recuperacion con y sin
expansion de consulta. La metrica es `retrieval_hit` (determinista: esta el articulo
esperado entre las k fuentes recuperadas) porque la expansion ataca exactamente eso.

NO se genera respuesta con LLM: solo se recupera. Asi la medicion es
  1. barata (solo gasta las llamadas de expansion, ~15 consultas x ~3 variantes), y
  2. aislada (no confunde un fallo de generacion con uno de recuperacion).

La linea de base ya registrada es 0,60 (9 de 15) en `docs/hallazgos_evaluacion.md` §4.
Si con expansion el metodo coincide con texto del reglamento, el numero debe subir.

Uso:
    uv run python scripts/benchmark_query_expansion.py            # ambos modos
    uv run python scripts/benchmark_query_expansion.py --no-cache # descarta la cache de neta

El resultado se vuelca a data/outputs/benchmark_query_expansion.json para auditarlo.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

# Los scripts se ejecutan con `uv run python scripts/...`: no hay paquete instalado, asi que
# la raiz del repo debe estar en sys.path para poder importar `src`. Es la convencion de
# todos los scripts de este proyecto (no añadirla da ModuleNotFoundError: No module named 'src').
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# noqa: E402 - los imports van despues de `sys.path.insert` a proposito: es la convencion de todos
# los scripts del proyecto y no se puede cambiar de orden sin romper la importacion de `src`.
from langchain_core.language_models.fake_chat_models import FakeListChatModel  # noqa: E402

from src.project1_virtual_steward.config import ROOT  # noqa: E402
from src.project1_virtual_steward.hybrid_retriever import citation_matches  # noqa: E402
from src.project1_virtual_steward.observability import Observability  # noqa: E402
from src.project1_virtual_steward.rag_chain import VirtualSteward  # noqa: E402

EVAL_SET_PATH = ROOT / "data" / "processed" / "eval_set.jsonl"
OUT_PATH = ROOT / "data" / "outputs" / "benchmark_query_expansion.json"


def load_samples() -> list[dict]:
    return [
        json.loads(line)
        for line in EVAL_SET_PATH.read_text(encoding="utf-8").splitlines()
    ]


def pasada_expansion(steward: VirtualSteward, samples: list[dict], con_expansion: bool) -> dict:
    """Recupera los 15 casos en un modo (con/sin expansion) y mide retrieval_hit por caso."""
    filas = []
    hits = 0
    for sample in samples:
        respuesta = steward.retrieve(
            sample["question"], k=4, expand=con_expansion
        )
        recuperados = [s.sub_article or s.article or "" for s in respuesta]
        esperado = sample["expected_article"].lower()
        hit = any(citation_matches(art, esperado) for art in recuperados)
        hits += int(hit)
        filas.append(
            {
                "sample_id": sample["sample_id"],
                "expected_article": sample["expected_article"],
                "hit": hit,
                "retrieved": recuperados,
            }
        )
        time.sleep(0.15)  # respira entre llamadas: agregador, pero no hay prisa
    return {"pasada": "con_expansion" if con_expansion else "sin_expansion",
            "hits": hits, "n": len(filas), "hit_rate": round(hits / len(filas), 4),
            "casos": filas}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=4, help="fuentes recuperadas por caso")
    parser.add_argument("--no-cache", action="store_true", help="descarta cache de consultas")
    args = parser.parse_args()
    global _K
    _K = args.k

    samples = load_samples()
    print(f"Casos: {len(samples)} (k={args.k})")

    # LLM de respuesta falso: NO se usa (solo recuperamos). Evita que VirtualSteward cree
    # el LLM de produccion (clave + coste) y fuerza el pipeline al camino barato.
    steward = VirtualSteward(
        llm=FakeListChatModel(responses=[""]),
        observability=Observability(langsmith=False, langfuse=False),
    )
    if args.no_cache:
        steward.expander._cache.clear()

    sin = pasada_expansion(steward, samples, con_expansion=False)
    with_exp = pasada_expansion(steward, samples, con_expansion=True)

    print(f"\nSIN expansion : {sin['hits']}/{sin['n']} = {sin['hit_rate']}")
    print(f"CON expansion : {with_exp['hits']}/{with_exp['n']} = {with_exp['hit_rate']}")
    print(f"Delta         : {(with_exp['hit_rate'] - sin['hit_rate']) * 100:+.1f} pp")

    print("\nCasos que CAMBIAN:")
    por_id_sin = {c["sample_id"]: c for c in sin["casos"]}
    cambios = []
    for c in with_exp["casos"]:
        previo = por_id_sin[c["sample_id"]]
        if previo["hit"] != c["hit"]:
            direccion = "ANTES ok -> AHORA FALLA" if previo["hit"] else "ANTES falla -> AHORA OK"
            cambios.append((c["sample_id"], direccion, previo["retrieved"], c["retrieved"]))
            print(f"  {direccion:24s} {c['expected_article']:8s} {c['sample_id'][:50]}")
            print(f"      antes: {previo['retrieved'][:3]}")
            print(f"      ahora: {c['retrieved'][:3]}")

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "k": args.k,
        "modelo_expansion": "translation (gpt-6-luna por rol)",
        "linea_base_registrada_hallazgos": 0.60,
        "sin_expansion": sin,
        "con_expansion": with_exp,
        "cambios": len(cambios),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nInforme: {OUT_PATH.relative_to(ROOT)}")
    return 0


_K = 4

if __name__ == "__main__":
    raise SystemExit(main())