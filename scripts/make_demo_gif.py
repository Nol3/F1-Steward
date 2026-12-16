"""Genera un GIF de demo con la comparativa de telemetria (entregable de la semana 7).

Por que un GIF y no una captura: la comparativa de telemetria es una serie temporal, y verla
"dibujarse" a lo largo de la vuelta comunica mucho mejor donde se gana y se pierde tiempo que un
grafico estatico. Se genera con matplotlib + Pillow, sin servicio externo.

Uso:
    uv run python scripts/make_demo_gif.py
    uv run python scripts/make_demo_gif.py --year 2024 --gp Monza --session R --drivers VER NOR
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project2_race_engineer import telemetry  # noqa: E402

OUT_DIR = ROOT / "docs" / "demo"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--gp", default="Monza")
    parser.add_argument("--session", default="R")
    parser.add_argument("--drivers", nargs=2, default=["VER", "NOR"])
    parser.add_argument("--frames", type=int, default=45)
    parser.add_argument("--fps", type=int, default=15)
    args = parser.parse_args()

    session = telemetry.load_session(args.year, args.gp, args.session)
    datos: dict[str, dict] = {}
    for nombre in args.drivers:
        code = telemetry.resolve_driver(session, nombre)
        vuelta = session.laps.pick_drivers(code).pick_fastest()
        tel = vuelta.get_telemetry()
        datos[code] = {
            "tel": tel,
            "tiempo": float(vuelta["LapTime"].total_seconds()),
            "vuelta": int(vuelta["LapNumber"]),
            "compuesto": str(vuelta["Compound"]),
        }

    evento = str(session.event["EventName"])
    orden = sorted(datos, key=lambda c: datos[c]["tiempo"])
    delta = datos[orden[1]]["tiempo"] - datos[orden[0]]["tiempo"]

    fig, (ax_speed, ax_inputs) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True)
    fig.suptitle(f"{evento} {args.year} — {args.session} — vuelta rápida", fontsize=12)

    dist_max = max(float(d["tel"]["Distance"].max()) for d in datos.values())

    ax_speed.set_xlim(0, dist_max)
    ax_speed.set_ylim(120, 350)
    ax_speed.set_ylabel("Velocidad (km/h)")
    ax_speed.grid(alpha=0.3)
    ax_inputs.set_xlim(0, dist_max)
    ax_inputs.set_ylim(-5, 105)
    ax_inputs.set_xlabel("Distancia de vuelta (m)")
    ax_inputs.set_ylabel("Acelerador % / Freno")
    ax_inputs.grid(alpha=0.3)

    colores = {"VER": "#1f77b4", "NOR": "#ff7f0e"}
    lineas_speed, lineas_throttle, marcas = {}, {}, {}
    for code, info in datos.items():
        color = colores.get(code, None)
        (linea,) = ax_speed.plot([], [], label=f"{code}  {info['tiempo']:.3f} s ({info['compuesto']})",
                                 linewidth=1.8, color=color)
        lineas_speed[code] = linea
        ax_inputs.plot([], [], linewidth=1.0, linestyle=":", color=color, alpha=0.6)
        (ln_t,) = ax_inputs.plot([], [], linewidth=1.4, color=color, label=f"{code} acelerador")
        lineas_throttle[code] = ln_t
        (marca,) = ax_speed.plot([], [], marker="o", markersize=7, color=color, zorder=5)
        marcas[code] = marca
        ax_inputs.plot(info["tel"]["Distance"], info["tel"]["Brake"].astype(int) * 100,
                       linewidth=1.0, linestyle="--", color=color, alpha=0.5, label=f"{code} freno")

    ax_speed.legend(loc="lower right", fontsize=9)
    ax_inputs.legend(loc="upper right", ncol=2, fontsize=8)
    texto = ax_speed.text(0.02, 0.94, "", transform=ax_speed.transAxes, fontsize=10,
                          va="top", bbox={"facecolor": "white", "alpha": 0.75, "edgecolor": "none"})



    def actualizar(frame: int):
        progreso = (frame + 1) / args.frames
        for code, info in datos.items():
            tel = info["tel"]
            # Cada piloto tiene su PROPIO numero de muestras: usar la longitud de uno para indexar
            # la telemetria del otro se sale de rango (bug real al escribir esto).
            corte = max(1, min(len(tel), int(len(tel) * progreso)))
            sub = tel.iloc[:corte]
            lineas_speed[code].set_data(sub["Distance"], sub["Speed"])
            lineas_throttle[code].set_data(sub["Distance"], sub["Throttle"])
            marcas[code].set_data(
                [tel["Distance"].iloc[corte - 1]], [tel["Speed"].iloc[corte - 1]]
            )
        texto.set_text(
            f"Vuelta rápida {orden[0]}: {datos[orden[0]]['tiempo']:.3f} s\n"
            f"Vuelta rápida {orden[1]}: {datos[orden[1]]['tiempo']:.3f} s\n"
            f"Ventaja: {abs(delta):.3f} s · recorrido {progreso * 100:.0f} %"
        )
        return []

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    salida = OUT_DIR / f"telemetria_{args.year}_{args.gp}_{args.session}.gif".replace(" ", "_")
    anim = FuncAnimation(fig, actualizar, frames=args.frames, interval=1000 / args.fps, blit=False)
    anim.save(str(salida), writer=PillowWriter(fps=args.fps))
    plt.close(fig)

    print(f"GIF: {salida.relative_to(ROOT)} ({salida.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
