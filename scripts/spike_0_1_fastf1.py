"""Hito 0.1 - Spike de viabilidad de datos F1.

Valida, ANTES de construir la arquitectura del agente:
  1. Que FastF1 puede descargar una sesion real (no es API oficial: scrapea el timing de la F1).
  2. Cuanto tarda en frio (descarga) vs en caliente (cache en disco).
  3. Que la telemetria se puede reducir a agregados compactos listos para el LLM.
  4. Que se puede generar el PNG comparativo sin intervencion manual.

Uso:
    uv run python scripts/spike_0_1_fastf1.py
    uv run python scripts/spike_0_1_fastf1.py --year 2024 --gp Monza --session R --drivers VER NOR

Salida:
    data/outputs/spike_telemetry_<year>_<gp>_<session>.png
    data/outputs/spike_0_1_report.json
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # backend sin ventana: imprescindible en servidor/agente
import fastf1  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

logging.getLogger("fastf1").setLevel(logging.WARNING)
logging.getLogger("fastf1.core").setLevel(logging.WARNING)

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "f1_cache"
OUT_DIR = ROOT / "data" / "outputs"


def cache_is_warm() -> bool:
    """True si ya hay sesiones cacheadas (Cache API de FastF1, version >= 3.4)."""
    try:
        return len(list(CACHE_DIR.rglob("*.ff1pkl"))) > 0
    except OSError:
        return False


def load_outcomes(session) -> list[dict]:
    """Resultados de la sesion como lista de dicts ligeros (nada de DataFrames al LLM)."""
    results = session.results
    if results is None or results.empty:
        return []
    cols = ["Position", "Abbreviation", "FullName", "TeamName", "Status", "Points"]
    cols = [c for c in cols if c in results.columns]
    return results[cols].to_dict(orient="records")


def aggregate_telemetry(tel: pd.DataFrame, driver: str, lap_number: int) -> dict:
    """Resumen compacto de telemetria: lo unico que vera el LLM en produccion.

    La vuelta cruda tiene ~700 filas x 8 canales; esto devuelve ~10 numeros.
    """
    brake = tel["Brake"].astype(bool)
    # Numero de frenadas = transiciones False -> True en el canal de freno.
    brake_event_count = int((brake & ~brake.shift(1, fill_value=False)).sum())
    return {
        "driver": driver,
        "lap_number": int(lap_number),
        "samples": int(len(tel)),
        "lap_distance_m": round(float(tel["Distance"].max()), 1),
        "max_speed_kph": round(float(tel["Speed"].max()), 1),
        "avg_speed_kph": round(float(tel["Speed"].mean()), 1),
        "avg_throttle_pct": round(float(tel["Throttle"].mean()), 1),
        "full_throttle_pct": round(float((tel["Throttle"] >= 99).mean() * 100), 1),
        "brake_events": brake_event_count,
        "braking_time_pct": round(float(brake.mean() * 100), 1),
        "drs_open_pct": round(float((tel["DRS"] > 0).mean() * 100), 1),
        "max_gear": int(tel["nGear"].max()),
    }


def plot_comparison(laps_data: dict, title: str, out_path: Path) -> None:
    """PNG comparativo: velocidad vs distancia + trazas de freno/acelerador."""
    fig, (ax_speed, ax_inputs) = plt.subplots(2, 1, figsize=(12, 8), sharex=True)

    for driver, (tel, _summary) in laps_data.items():
        ax_speed.plot(tel["Distance"], tel["Speed"], label=driver, linewidth=1.6)
        ax_inputs.plot(tel["Distance"], tel["Throttle"], linewidth=1.2, label=f"{driver} throttle")
        ax_inputs.plot(
            tel["Distance"], tel["Brake"].astype(int) * 100,
            linewidth=1.0, linestyle="--", label=f"{driver} brake",
        )

    ax_speed.set_ylabel("Velocidad (km/h)")
    ax_speed.set_title(title)
    ax_speed.legend(loc="lower right")
    ax_speed.grid(alpha=0.3)

    ax_inputs.set_xlabel("Distancia de vuelta (m)")
    ax_inputs.set_ylabel("Acelerador % / Freno")
    ax_inputs.legend(loc="upper right", ncol=2, fontsize=8)
    ax_inputs.grid(alpha=0.3)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--gp", default="Monza")
    parser.add_argument("--session", default="R", help="R, Q, FP1..FP3, S (sprint)")
    parser.add_argument("--drivers", nargs="+", default=["VER", "NOR"])
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    warm_before = cache_is_warm()
    print(f"Cache FastF1: {CACHE_DIR}  (caliente: {warm_before})")
    fastf1.Cache.enable_cache(str(CACHE_DIR))
    carpeta_cache = (
        fastf1.Cache._get_cache_dir() if hasattr(fastf1.Cache, "_get_cache_dir") else CACHE_DIR
    )
    print(f"Cache habilitada en: {carpeta_cache}")

    report: dict = {
        "timestamp": datetime.now(UTC).isoformat(),
        "year": args.year,
        "gp": args.gp,
        "session": args.session,
        "cache_warm_before": warm_before,
    }

    print(f"\n1) Localizando sesion {args.year} {args.gp} {args.session}...")
    t0 = time.perf_counter()
    session = fastf1.get_session(args.year, args.gp, args.session)
    report["event_name"] = session.event["EventName"]
    report["event_date"] = str(session.event["EventDate"])
    print(f"   Evento: {report['event_name']} ({report['event_date']})")

    print("2) Cargando datos (telemetria + vueltas)...")
    session.load(telemetry=True, weather=False, messages=False)
    load_secs = time.perf_counter() - t0
    report["load_seconds"] = round(load_secs, 2)
    report["load_mode"] = "warm" if warm_before else "cold"
    print(f"   Carga completada en {load_secs:.1f}s ({report['load_mode']})")

    print("3) Extrayendo vueltas rapidas...")
    laps_data: dict[str, tuple[pd.DataFrame, dict]] = {}
    for driver in args.drivers:
        try:
            fastest = session.laps.pick_drivers(driver).pick_fastest()
        except Exception as exc:  # nombre mal escrito o sin vueltas validas
            print(f"   [aviso] {driver}: {type(exc).__name__}: {exc}")
            continue
        if fastest is None or fastest.isnull().all():
            print(f"   [aviso] {driver}: sin vuelta valida")
            continue
        tel = fastest.get_telemetry()
        summary = aggregate_telemetry(tel, driver, fastest["LapNumber"])
        summary["lap_time_s"] = round(fastest["LapTime"].total_seconds(), 3)
        summary["compound"] = str(fastest["Compound"])
        laps_data[driver] = (tel, summary)
        print(f"   {driver}: vuelta {summary['lap_number']} {summary['lap_time_s']}s "
              f"({summary['compound']}), {summary['samples']} muestras")

    if len(laps_data) < 1:
        print("ERROR: no se pudo extraer telemetria de ningun piloto.", file=sys.stderr)
        return 1

    report["telemetry_summaries"] = {d: s for d, (_t, s) in laps_data.items()}
    report["results"] = load_outcomes(session)[:5]

    if len(laps_data) >= 2:
        keys = list(laps_data)
        delta = round(
            laps_data[keys[1]][1]["lap_time_s"] - laps_data[keys[0]][1]["lap_time_s"], 3
        )
        report["lap_time_delta_s"] = {f"{keys[1]}_minus_{keys[0]}": delta}

    print("4) Generando PNG comparativo...")
    png = OUT_DIR / f"spike_telemetry_{args.year}_{args.gp}_{args.session}.png".replace(" ", "_")
    title = f"{report['event_name']} {args.year} - {args.session} - vuelta rapida ({', '.join(laps_data)})"
    plot_comparison(laps_data, title, png)
    report["plot_path"] = str(png.relative_to(ROOT))
    report["plot_bytes"] = png.stat().st_size
    print(f"   {png.relative_to(ROOT)} ({png.stat().st_size / 1024:.0f} KB)")

    print("5) Segunda carga (para medir cache caliente)...")
    t1 = time.perf_counter()
    fastf1.get_session(args.year, args.gp, args.session).load(
        telemetry=True, weather=False, messages=False
    )
    warm_secs = time.perf_counter() - t1
    report["load_seconds_warm"] = round(warm_secs, 2)
    report["speedup_factor"] = round(load_secs / warm_secs, 1) if warm_secs else None
    print(f"   {warm_secs:.1f}s -> speedup {report['speedup_factor']}x")

    report_path = OUT_DIR / ("spike_0_1_report.json" if not warm_before else "spike_0_1_report_warm.json")
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== RESUMEN AGREGADO (lo que veria el LLM) ===")
    for driver, summary in report["telemetry_summaries"].items():
        print(f"  {driver}: {json.dumps(summary, ensure_ascii=False)}")
    print(f"\nInforme: {report_path.relative_to(ROOT)}")
    print("SPIKE OK")
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main())
