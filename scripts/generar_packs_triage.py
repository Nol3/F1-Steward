"""Genera el set sintetico de packs de triaje (n=8) y lo guarda en docs/demo/triage_packs/.

Cada pack es un JSON autocontenido con telemetria de dos coches y una etiqueta `truth`
de regresion (no es un caso real de la FIA: es un banco de pruebas determinista para
demostrar que las reglas y la ablacion de titulo hacen lo que dicen). Ejecutar:

    uv run python scripts/generar_packs_triage.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo" / "triage_packs"


def _frames(
    *,
    gap_start: float,
    gap_min: float,
    brake_a: bool,
    brake_b: bool,
    speed_a: float = 210.0,
    speed_b: float = 208.0,
    brake_side_a: bool = True,
    brake_side_b: bool = True,
    duration: float = 2.0,
    step: float = 0.0125,
) -> list[dict[str, Any]]:
    """Trayectoria 1D (x) de A y B que se acerca a `gap_min` en t=0 y se separa despues."""
    frames: list[dict[str, Any]] = []
    n = int(round(duration / step))
    for index in range(-n, n + 1):
        t = index * step
        if t <= 0:
            progress = 1.0 - (abs(t) / duration) ** 1.5
            gap = gap_min + (gap_start - gap_min) * (1.0 - progress)
        else:
            gap = gap_min + (gap_start - gap_min) * min(1.0, (t / duration) ** 1.2)
        x_a = -gap / 2.0
        x_b = gap / 2.0
        # Pequeno movimiento lateral para que el hueco no sea solo x.
        y_a = 0.0
        y_b = 0.02 * math.sin(t * 0.8)
        frames.append(
            {
                "t": round(t, 4),
                "A": {
                    "x": round(x_a, 4),
                    "y": round(y_a, 4),
                    "speed": round(speed_a + 2.5 * t, 2),
                    "brake": bool(brake_a and brake_side_a),
                    "throttle": 0.0 if brake_a and t > -0.5 and t < 0.8 else 100.0,
                },
                "B": {
                    "x": round(x_b, 4),
                    "y": round(y_b, 4),
                    "speed": round(speed_b + 2.0 * t, 2),
                    "brake": bool(brake_b and brake_side_b),
                    "throttle": 0.0 if brake_b and t > -0.5 and t < 0.8 else 100.0,
                },
            }
        )
    return frames


def _pack(
    incident_id: str,
    title: str,
    frames: list[dict[str, Any]],
    *,
    truth: str,
    category: str | None = None,
    description: str = "",
) -> dict[str, Any]:
    pack: dict[str, Any] = {
        "incident_id": incident_id,
        "title": title,
        "cars": ["A", "B"],
        "truth": truth,
        "category": category,
        "description": description,
        "telemetry": frames,
    }
    return pack


def build_packs() -> list[dict[str, Any]]:
    return [
        _pack(
            "syn-001-tight-contact",
            "Offence - car A causing a collision with car B",
            _frames(gap_start=5.0, gap_min=1.1, brake_a=False, brake_b=False, speed_a=220, speed_b=218),
            truth="PENALTY",
            category="collision",
            description="Contacto con solapamiento y hueco minimo; ningun coche frena.",
        ),
        _pack(
            "syn-002-mutual-braking",
            "Decision - incident between car A and car B",
            _frames(gap_start=4.2, gap_min=2.6, brake_a=True, brake_b=True, speed_a=200, speed_b=200),
            truth="NFA",
            category="collision",
            description="Contacto con frenada mutua y sin cierre duro: racing incident.",
        ),
        _pack(
            "syn-003-closing-contact",
            "Offence - car A causing a collision with car B",
            _frames(gap_start=6.5, gap_min=1.0, brake_a=False, brake_b=False, speed_a=230, speed_b=190),
            truth="PENALTY",
            category="collision",
            description="Cierre fuerte (delta de velocidad >= 30 km/h) hasta contacto.",
        ),
        _pack(
            "syn-004-track-limits",
            "Decision - track limits at turn 4",
            _frames(gap_start=14.0, gap_min=12.0, brake_a=False, brake_b=False, speed_a=180, speed_b=179),
            truth="PENALTY",
            category="track_limits",
            description="Incidente de limites de pista, sin contacto entre coches.",
        ),
        _pack(
            "syn-005-unsafe-release",
            "Offence - unsafe release from pit lane",
            _frames(gap_start=18.0, gap_min=15.0, brake_a=False, brake_b=False, speed_a=80, speed_b=78),
            truth="PENALTY",
            category="unsafe_release",
            description="Salida insegura de boxes: categoria explicita, sin contacto.",
        ),
        _pack(
            "syn-006-forced-off",
            "Decision - alleged forcing another driver off the track",
            _frames(gap_start=9.0, gap_min=6.0, brake_a=False, brake_b=False, speed_a=160, speed_b=158),
            truth="PENALTY",
            category="forced_off",
            description="Conducta de forzar a otro piloto fuera de pista (categoria explicita).",
        ),
        _pack(
            "syn-007-clean-pass",
            "Decision - incident between car A and car B",
            _frames(gap_start=17.0, gap_min=13.0, brake_a=False, brake_b=False, speed_a=150, speed_b=151),
            truth="NFA",
            category=None,
            description="Control negativo: no hay contacto ni categoria de infraccion.",
        ),
        _pack(
            "syn-008-title-leak",
            "Offence - car A causing a collision with car B",
            _frames(gap_start=19.0, gap_min=16.0, brake_a=False, brake_b=False, speed_a=140, speed_b=139),
            truth="NFA",
            category=None,
            description="Control de fuga de etiqueta: el titulo dice 'Offence' pero la telemetria no ve contacto.",
        ),
    ]


def main() -> int:
    packs = build_packs()
    OUT.mkdir(parents=True, exist_ok=True)
    for pack in packs:
        path = OUT / f"{pack['incident_id']}.json"
        path.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escritos {len(packs)} packs en {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
