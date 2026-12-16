"""Hito 1.4 - Benchmark de observabilidad: cuanto cuesta trazar y que devuelve cada sistema.

Mide la MISMA cadena RAG en cuatro modos y compara latencia y consumo:

    sin-trazado   baseline
    langsmith     solo LangSmith
    langfuse      solo Langfuse
    ambos         los dos a la vez (el escenario real del proyecto)

Por que asi: LangSmith se activa por variable de entorno y Langfuse por callback, asi que se
pueden conmutar por separado. Comparar contra el baseline aislado es la unica forma de saber la
SOBRECARGA real que anade cada sistema, en vez de suponerla.

Uso:
    uv run python scripts/benchmark_observability.py
    uv run python scripts/benchmark_observability.py --runs 1     # una pasada rapida
    uv run python scripts/benchmark_observability.py --json      # salida cruda

Salida:
    data/outputs/benchmark_observabilidad.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.language_models.fake_chat_models import FakeListChatModel

# Los scripts de scripts/ se ejecutan como ficheros sueltos, asi que la raiz del proyecto no
# esta en sys.path (pytest la anade por su configuracion; aqui no aplica). Sin esto,
# `from src.project1_virtual_steward... import` falla con ModuleNotFoundError.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.project1_virtual_steward.config import ROOT  # noqa: E402
from src.project1_virtual_steward.hybrid_retriever import RetrievedChunk  # noqa: E402
from src.project1_virtual_steward.observability import Observability  # noqa: E402
from src.project1_virtual_steward.rag_chain import VirtualSteward  # noqa: E402

OUT_PATH = ROOT / "data" / "outputs" / "benchmark_observabilidad.json"

# Mezcla de idiomas y de tipos de consulta, para que la comparacion sea representativa.
QUESTIONS = [
    "What is the penalty for speeding in the pit lane during qualifying?",
    "Que sancion se aplica si un piloto sale de la pista y gana ventaja?",
    "When may the stewards impose a drive-through penalty?",
    "Que dice el articulo B1.9.6 sobre las penalizaciones de 5 y 10 segundos?",
]

MODES = {
    "sin-trazado": {"langsmith": False, "langfuse": False},
    "langsmith": {"langsmith": True, "langfuse": False},
    "langfuse": {"langsmith": False, "langfuse": True},
    "ambos": {"langsmith": True, "langfuse": True},
}


class FixedLatencyLLM(FakeListChatModel):
    """LLM falso con latencia constante, para AISLAR la sobrecarga de trazar.

    Con el modelo real la varianza del proveedor (2,7-4 s de un tiron) es mucho mayor que el
    coste de instrumentar, asi que la senal queda enterrada en el ruido: en la primera tanda,
    LangSmith aparecia un 18 % MAS RAPIDO que no trazar, que es fisicamente imposible. Con una
    latencia fija y sin red, la diferencia que se mide es solo la instrumentacion.
    """

    delay_s: float = 0.25

    def _call(self, messages, stop=None, run_manager=None, **kwargs):  # noqa: ANN001
        time.sleep(self.delay_s)
        return super()._call(messages, stop=stop, run_manager=run_manager, **kwargs)


class StubRetriever:
    """Retriever falso: evita cargar Qdrant y 1.573 chunks en el experimento de sobrecarga."""

    def __init__(self, sources: list[RetrievedChunk]) -> None:
        self.sources = sources

    def query(self, text: str, k: int = 5, **kwargs) -> list[RetrievedChunk]:
        return self.sources[:k]


def stub_sources() -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            chunk_id="stub-1",
            doc_id="reg_2026_B_08",
            year=2026,
            section="B",
            section_name="Sporting",
            article="B1",
            article_title="ORGANISATION OF A COMPETITION",
            sub_article="B1.6.3",
            page=10,
            score=1.0,
            text="A speed limit of 80km/h will be imposed in the Pit Lane during the whole Competition.",
        )
    ]


def run_stub_benchmark(iterations: int) -> dict:
    """Mide la sobrecarga de instrumentar con latencia de LLM constante y sin llamadas de red."""
    results: dict[str, dict] = {}
    for mode, flags in MODES.items():
        observability = Observability(langsmith=flags["langsmith"], langfuse=flags["langfuse"])
        steward = VirtualSteward(
            retriever=StubRetriever(stub_sources()),
            llm=FixedLatencyLLM(responses=["Respuesta fija de prueba. [FUENTE 1]"] * (iterations + 2)),
            observability=observability,
        )
        # Una pasada de calentamiento: la primera siempre es mas lenta (imports, JIT de ONNX...).
        steward.ask("warmup", k=1, user_id="benchmark", session_id="stub-warmup")
        samples = []
        for _ in range(iterations):
            started = time.perf_counter()
            # Con user/session etiquetados, estas trazas se distinguen de las de produccion.
            steward.ask(
                "What is the pit lane speed limit?", k=1, user_id="benchmark", session_id=f"stub-{mode}"
            )
            samples.append((time.perf_counter() - started) * 1000)
        observability.flush()
        results[mode] = {
            "iterations": iterations,
            "median_ms": round(statistics.median(samples), 1),
            "mean_ms": round(statistics.mean(samples), 1),
            "stdev_ms": round(statistics.stdev(samples), 2) if len(samples) > 1 else 0.0,
            "min_ms": round(min(samples), 1),
            "max_ms": round(max(samples), 1),
        }
    baseline = results.get("sin-trazado", {}).get("median_ms")
    if baseline:
        for _mode, data in results.items():
            data["overhead_ms"] = round(data["median_ms"] - baseline, 1)
            data["overhead_pct"] = round((data["median_ms"] / baseline - 1) * 100, 1)
    return results


def run_mode(
    steward: VirtualSteward, mode: str, flags: dict, runs: int, pace_s: float
) -> list[dict]:
    """Ejecuta las preguntas en un modo de trazado y devuelve las metricas.

    El ritmo entre llamadas (`pace_s`) no es opcional: el plan gratuito de Groq limita
    peticiones y tokens por minuto. Sin pausa, cada tanda agota la cuota, las llamadas se
    reintentan con backoff exponencial y la latencia medida pasa a medir el rate limit en lugar
    de la sobrecarga de trazar. (Nos paso: el primer intento daba +220 % de sobrecarga falso.)
    """
    steward.obs.set_langsmith(flags["langsmith"])
    steward.obs.set_langfuse(flags["langfuse"])

    records: list[dict] = []
    for repetition in range(runs):
        for index, question in enumerate(QUESTIONS):
            if index or repetition:
                time.sleep(pace_s)
            started = time.perf_counter()
            try:
                answer = steward.ask(question, k=4, user_id="benchmark", session_id=f"bench-{mode}")
            except Exception as exc:  # 429 del proveedor u otro fallo: se registra, no se disimula
                records.append(
                    {
                        "mode": mode,
                        "repetition": repetition,
                        "question": question,
                        "error": f"{type(exc).__name__}: {str(exc)[:160]}",
                        "wall_ms": None,
                    }
                )
                continue
            wall_ms = (time.perf_counter() - started) * 1000
            records.append(
                {
                    "mode": mode,
                    "repetition": repetition,
                    "question": question,
                    "wall_ms": round(wall_ms, 1),
                    "trace_ms": round(answer.trace.latency_ms, 1) if answer.trace else None,
                    "input_tokens": answer.tokens.get("input_tokens", 0),
                    "output_tokens": answer.tokens.get("output_tokens", 0),
                    "reasoning_tokens": answer.tokens.get("reasoning_tokens", 0),
                    "cost_usd": answer.cost_usd,
                    "sources": len(answer.sources),
                    "citations_ok": answer.citations_ok,
                    "langfuse_trace_id": answer.trace.langfuse_trace_id if answer.trace else None,
                }
            )
    steward.obs.flush()
    time.sleep(6)  # dar tiempo a que ambos sistemas ingieran antes del siguiente modo
    return records


def summarise(records: list[dict]) -> dict:
    valid = [record for record in records if record.get("wall_ms")]
    failed = [record for record in records if not record.get("wall_ms")]

    by_mode: dict[str, list[dict]] = {}
    for record in valid:
        by_mode.setdefault(record["mode"], []).append(record)

    summary = {}
    for mode, items in by_mode.items():
        if not items:
            continue
        latencies = [item["wall_ms"] for item in items]
        summary[mode] = {
            "n": len(items),
            "errors": sum(1 for r in failed if r["mode"] == mode),
            "latency_mean_ms": round(statistics.mean(latencies), 1),
            "latency_median_ms": round(statistics.median(latencies), 1),
            "latency_min_ms": round(min(latencies), 1),
            "latency_max_ms": round(max(latencies), 1),
            "input_tokens_mean": round(statistics.mean(i["input_tokens"] for i in items), 1),
            "output_tokens_mean": round(statistics.mean(i["output_tokens"] for i in items), 1),
            "cost_usd_mean": round(statistics.mean(i["cost_usd"] or 0 for i in items), 8),
            "citations_ok_rate": round(sum(1 for i in items if i["citations_ok"]) / len(items), 3),
        }
    baseline = summary.get("sin-trazado", {}).get("latency_median_ms")
    if baseline:
        for _mode, data in summary.items():
            data["overhead_ms"] = round(data["latency_median_ms"] - baseline, 1)
            data["overhead_pct"] = round((data["latency_median_ms"] / baseline - 1) * 100, 1)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1, help="pasadas por pregunta y modo")
    parser.add_argument(
        "--pace",
        type=float,
        default=10.0,
        help="segundos de pausa entre llamadas al LLM (para no chocar con el limite de cuota)",
    )
    parser.add_argument("--json", action="store_true", help="imprime el JSON completo")
    parser.add_argument(
        "--stub",
        action="store_true",
        help="mide SOLO la sobrecarga con un LLM de latencia fija (sin llamadas de red)",
    )
    parser.add_argument("--iterations", type=int, default=25, help="iteraciones en modo --stub")
    args = parser.parse_args()

    observability = Observability(langsmith=True, langfuse=True)
    print("Estado de la observabilidad:")
    for key, value in observability.status().items():
        print(f"  {key}: {value}")

    if args.stub:
        print(f"\nModo aislado: LLM de latencia fija, {args.iterations} iteraciones por modo.")
        stub = run_stub_benchmark(args.iterations)
        print(f"\n{'modo':14s} {'mediana':>9s} {'desv.tip.':>10s} {'sobrecarga':>20s}")
        for mode, data in stub.items():
            overhead = f"{data.get('overhead_ms', 0):+.1f} ms ({data.get('overhead_pct', 0):+.1f}%)"
            print(
                f"{mode:14s} {data['median_ms']:8.1f}ms {data['stdev_ms']:9.1f}ms {overhead:>20s}"
            )
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "mode": "stub",
            "iterations": args.iterations,
            "summary": stub,
        }
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        stub_path = OUT_PATH.with_name("benchmark_sobrecarga_stub.json")
        stub_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nInforme: {stub_path.relative_to(ROOT)}")
        return 0

    if not observability.langfuse_active:
        print("  AVISO: Langfuse no esta activo; levanta el stack con 'docker compose up -d'")
    if not observability.langsmith_active:
        print("  AVISO: LangSmith no esta activo; revisa LANGCHAIN_API_KEY")

    print("\nCargando la cadena RAG...")
    started = time.perf_counter()
    # max_retries=0: en un benchmark un 429 debe ser un error visible, no un reintento que
    # disfrace la latencia.
    steward = VirtualSteward(observability=observability, max_retries=0)
    print(f"  lista en {time.perf_counter() - started:.1f} s")
    print(f"  ritmo entre llamadas: {args.pace:.0f} s")

    records: list[dict] = []
    for mode, flags in MODES.items():
        print(f"\nModo '{mode}' ({args.runs} pasada(s) x {len(QUESTIONS)} preguntas)...")
        items = run_mode(steward, mode, flags, args.runs, args.pace)
        records.extend(items)
        ok = [item for item in items if item.get("wall_ms")]
        if not ok:
            print("  todas las llamadas fallaron")
            continue
        median = statistics.median(item["wall_ms"] for item in ok)
        tokens = statistics.mean(item["input_tokens"] + item["output_tokens"] for item in ok)
        errors = len(items) - len(ok)
        print(f"  latencia mediana: {median:.0f} ms | tokens medios: {tokens:.0f}"
              + (f" | fallos: {errors}" if errors else ""))

    summary = summarise(records)
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "model": steward.model,
        "runs_per_question": args.runs,
        "pace_seconds": args.pace,
        "questions": QUESTIONS,
        "summary": summary,
        "records": records,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== RESUMEN ===")
    print(
        f"{'modo':14s} {'n':>3s} {'fallos':>7s} {'mediana':>9s} {'sobrecarga':>18s} "
        f"{'tokens in/out':>16s} {'citas ok':>9s}"
    )
    for mode, data in summary.items():
        overhead = f"{data.get('overhead_ms', 0):+.0f} ms ({data.get('overhead_pct', 0):+.1f}%)"
        tokens = f"{data['input_tokens_mean']:.0f}/{data['output_tokens_mean']:.0f}"
        print(
            f"{mode:14s} {data['n']:3d} {data['errors']:7d} {data['latency_median_ms']:8.0f}ms "
            f"{overhead:>18s} {tokens:>16s} {data['citations_ok_rate']:8.0%}"
        )
    total_errors = sum(data["errors"] for data in summary.values())
    if total_errors:
        print(f"\nAVISO: {total_errors} llamada(s) fallaron (probablemente 429). "
              "Sube --pace y repite: las latencias de este informe no son fiables al 100 %.")
    print(f"\nInforme: {OUT_PATH.relative_to(ROOT)}")
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
