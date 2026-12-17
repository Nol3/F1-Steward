"""Prueba de carga reproducible contra POST /incidents/triage (sin LLM ni claves).

Arranca un servidor uvicorn local en un puerto libre (o usa --url si ya hay uno), hace unas
peticiones de calentamiento y lanza N peticiones concurrentes con un pack real de ejemplo.
Mide latencia por petición (cliente + servidor) y reporta p50/p90/p95/p99, throughput y errores.

Es una línea base de QA en un proceso uvicorn: NO es un benchmark de capacidad de producción.
Para que la medida sea reproducible usa un pack fijo y `include_citations: false` por defecto
(el triaje determinista no depende de Qdrant ni de claves); se guarda el entorno en el JSON.

Uso:
    uv run python scripts/qa/carga_api.py --requests 200 --concurrency 8 \
        --json-out data/outputs/carga_triage.json
    uv run python scripts/qa/carga_api.py --url http://127.0.0.1:8077 --requests 50
"""

from __future__ import annotations

import argparse
import json
import math
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACK = ROOT / "docs" / "demo" / "triage_packs_reales" / "fia-2026-singapore-sprint-s1.json"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_health(base_url: str, timeout_s: float = 30.0) -> None:
    deadline = time.perf_counter() + timeout_s
    last_error: Exception | None = None
    while time.perf_counter() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001 - el servidor aun no escucha
            last_error = exc
        time.sleep(0.2)
    raise RuntimeError(f"el servidor no respondio /health en {timeout_s}s: {last_error}")


def _percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    rank = max(1, math.ceil(q * len(sorted_values)))
    return float(sorted_values[min(rank - 1, len(sorted_values) - 1)])


def _request(url: str, body: bytes, timeout_s: float) -> tuple[bool, float, str]:
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            payload = response.read()
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            if response.status != 200:
                return False, elapsed_ms, f"HTTP {response.status}"
            try:
                decoded = json.loads(payload)
            except json.JSONDecodeError:
                return False, elapsed_ms, "respuesta no JSON"
            if "verdict" not in decoded:
                return False, elapsed_ms, "respuesta sin verdict"
            return True, elapsed_ms, str(decoded.get("verdict"))
    except urllib.error.HTTPError as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return False, elapsed_ms, f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001 - se reporta como error de carga
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return False, elapsed_ms, f"{type(exc).__name__}: {exc}"


def sumarizar(latencies_ms: list[float]) -> dict[str, float]:
    ordered = sorted(latencies_ms)
    if not ordered:
        return {}
    return {
        "min": round(ordered[0], 2),
        "mean": round(sum(ordered) / len(ordered), 2),
        "p50": round(_percentile(ordered, 0.50), 2),
        "p90": round(_percentile(ordered, 0.90), 2),
        "p95": round(_percentile(ordered, 0.95), 2),
        "p99": round(_percentile(ordered, 0.99), 2),
        "max": round(ordered[-1], 2),
    }


def ejecutar(
    base_url: str,
    pack: dict[str, Any],
    *,
    requests_count: int,
    concurrency: int,
    warmup: int,
    timeout_s: float,
    include_citations: bool,
) -> dict[str, Any]:
    endpoint = f"{base_url.rstrip('/')}/incidents/triage"
    body = json.dumps({"pack": pack, "include_citations": include_citations}).encode("utf-8")

    # Calentamiento: evita que la primera petición cargue con imports perezosos del endpoint.
    for _ in range(max(0, warmup)):
        ok, _, detail = _request(endpoint, body, timeout_s)
        if not ok:
            raise RuntimeError(f"calentamiento fallido: {detail}")

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        results = list(pool.map(lambda _: _request(endpoint, body, timeout_s), range(requests_count)))
    elapsed = time.perf_counter() - started

    ok_results = [item for item in results if item[0]]
    errors = [item[2] for item in results if not item[0]]
    latencies = [item[1] for item in ok_results]
    verdicts: dict[str, int] = {}
    for item in ok_results:
        verdicts[item[2]] = verdicts.get(item[2], 0) + 1
    stats = sumarizar(latencies)
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "endpoint": endpoint,
        "requests": requests_count,
        "concurrency": concurrency,
        "warmup": warmup,
        "timeout_s": timeout_s,
        "include_citations": include_citations,
        "duration_s": round(elapsed, 3),
        "throughput_rps": round(len(results) / elapsed, 1) if elapsed > 0 else 0.0,
        "ok": len(ok_results),
        "errors": len(errors),
        "error_samples": errors[:5],
        "latency_ms": stats,
        "verdicts": verdicts,
        "note": (
            "Medicion en un solo proceso uvicorn local; latencia cliente+servidor. "
            "No es una garantia de capacidad en produccion."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--requests", type=int, default=100, help="peticiones medidas (sin calentamiento)")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=15.0, help="timeout por petición en segundos")
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK)
    parser.add_argument("--url", default="", help="URL base de un servidor ya arrancado (si no, se arranca uvicorn)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0, help="0 = elegir puerto libre")
    parser.add_argument(
        "--include-citations", action="store_true", help="incluir citas FTS5 (por defecto OFF en carga)"
    )
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--max-p95-ms", type=float, default=0.0, help="si >0, falla si p95 supera este valor")
    args = parser.parse_args()

    pack = json.loads(args.pack.read_text(encoding="utf-8"))
    process: subprocess.Popen[bytes] | None = None
    base_url = args.url.rstrip("/") if args.url else ""
    try:
        if not base_url:
            port = args.port or _free_port()
            base_url = f"http://{args.host}:{port}"
            env = os.environ.copy()
            env.update(
                {
                    "F1_API_KEY": "",
                    "F1_RATE_LIMIT_PER_MINUTE": "0",
                    "F1_RAG_WARMUP": "0",
                    "F1_REQUEST_BUDGET_USD": "0",
                }
            )
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "src.project2_race_engineer.api:app",
                    "--host",
                    args.host,
                    "--port",
                    str(port),
                    "--log-level",
                    "warning",
                ],
                cwd=str(ROOT),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            _wait_health(base_url)
        result = ejecutar(
            base_url,
            pack,
            requests_count=args.requests,
            concurrency=args.concurrency,
            warmup=args.warmup,
            timeout_s=args.timeout,
            include_citations=args.include_citations,
        )
        try:
            result["pack"] = str(args.pack.resolve().relative_to(ROOT)).replace("\\", "/")
        except ValueError:
            result["pack"] = str(args.pack)
        result["pack_incident_id"] = pack.get("incident_id")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"\nEscrito: {args.json_out}")
        if result["errors"] > 0:
            return 1
        p95 = result.get("latency_ms", {}).get("p95", 0.0)
        if args.max_p95_ms > 0 and p95 > args.max_p95_ms:
            print(f"p95 {p95} ms > maximo {args.max_p95_ms} ms", file=sys.stderr)
            return 1
        return 0
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    raise SystemExit(main())
