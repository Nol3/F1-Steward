"""Mide coste y latencia por rol de LLM con llamadas reales minimas (P1.7).

Uso:
    uv run python scripts/qa/medir_roles.py --n 2
    uv run python scripts/qa/medir_roles.py --n 1 --sin-vision-local

Guarda `docs/qa/costes_roles.json`. Los roles de vision no se llaman aqui (una imagen cuesta mas y
requiere un clip): se resumen las observaciones ya guardadas en los expedientes locales si existen,
y se declara su n. Si una llamada falla se registra el error y no se inventa un numero.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from src.common.llm import chat_model, estimate_cost_usd, load_env, resolve  # noqa: E402

ROLES = ("rag_answer", "judge", "router", "translation", "agent")
SALIDA = RAIZ / "docs" / "qa" / "costes_roles.json"


def medir_rol(role: str, n: int) -> dict:
    load_env()
    resuelto = resolve(role)
    llm = chat_model(role, temperature=0, max_retries=0, timeout=90)
    latencias: list[float] = []
    tokens_in: list[int] = []
    tokens_out: list[int] = []
    costes: list[float | None] = []
    errores: list[str] = []
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            respuesta = llm.invoke(
                [
                    {"role": "user", "content": "Responde solo con la palabra: OK"},
                ]
            )
        except Exception as exc:  # noqa: BLE001 - se registra el fallo, no se inventa
            errores.append(f"{type(exc).__name__}: {str(exc)[:160]}")
            continue
        latencias.append(round((time.perf_counter() - t0) * 1000, 1))
        usage = getattr(respuesta, "usage_metadata", None) or {}
        ti = int(usage.get("input_tokens") or 0)
        to = int(usage.get("output_tokens") or 0)
        tokens_in.append(ti)
        tokens_out.append(to)
        coste = estimate_cost_usd(resuelto.model, ti, to)
        costes.append(round(coste, 8) if coste is not None else None)
    def _media(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 2) if xs else None
    costes_validos = [c for c in costes if c is not None]
    return {
        "role": role,
        "provider": resuelto.provider,
        "model": resuelto.model,
        "n": len(latencias),
        "errors": len(errores),
        "error_samples": errores[:2],
        "latency_ms_mean": _media(latencias),
        "tokens_in_mean": _media(tokens_in),
        "tokens_out_mean": _media(tokens_out),
        "cost_usd_mean": round(sum(costes_validos) / len(costes_validos), 8) if costes_validos else None,
        "cost_usd_n": len(costes_validos),
    }


def vision_desde_expedientes() -> dict | None:
    filas = []
    for ruta in sorted((RAIZ / "data" / "outputs" / "expedientes").glob("*/expediente.json")):
        try:
            d = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        obs = d.get("observacion") or {}
        if not obs:
            continue
        filas.append(
            {
                "model": obs.get("modelo"),
                "latency_s": obs.get("latencia_s"),
                "tokens_in": obs.get("tokens_in"),
                "tokens_out": obs.get("tokens_out"),
                "cost_usd": obs.get("coste_usd"),
            }
        )
    if not filas:
        return None
    def _media(clave: str) -> float | None:
        vals = [float(f[clave]) for f in filas if f.get(clave) is not None]
        return round(sum(vals) / len(vals), 4) if vals else None
    return {
        "role": "vision",
        "provider": "local",
        "model": "varios (expedientes locales)",
        "n": len(filas),
        "errors": 0,
        "latency_ms_mean": round((_media("latency_s") or 0) * 1000, 1) if _media("latency_s") else None,
        "tokens_in_mean": _media("tokens_in"),
        "tokens_out_mean": _media("tokens_out"),
        "cost_usd_mean": _media("cost_usd"),
        "cost_usd_n": len([f for f in filas if f.get("cost_usd") is not None]),
        "source": "data/outputs/expedientes/*/expediente.json",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=2, help="llamadas por rol (default 2)")
    parser.add_argument("--sin-vision-local", action="store_true", help="no leer expedientes locales para vision")
    args = parser.parse_args()
    resultados = [medir_rol(role, args.n) for role in ROLES]
    if not args.sin_vision_local:
        vision = vision_desde_expedientes()
        if vision:
            resultados.append(vision)
    datos = {
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "n_por_rol": args.n,
        "roles": resultados,
    }
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    for r in resultados:
        print(
            f"{r['role']:<12} n={r['n']} errores={r['errors']} "
            f"latencia={r['latency_ms_mean']} ms coste=${r['cost_usd_mean']} modelo={r['model']}"
        )
    print(f"guardado: {SALIDA.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
