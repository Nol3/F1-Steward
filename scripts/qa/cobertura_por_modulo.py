"""Genera la tabla de cobertura por modulo para docs/qa/coverage_report.md.

Existe para que los numeros del informe sean REPRODUCIBLES: el informe cita cifras medidas, y este
script es la forma de volver a producirlas. Un numero de cobertura que no se puede regenerar es una
captura de pantalla, no una medicion.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

# parents[2] y no parents[1]: este script vive en scripts/qa/, un nivel mas abajo que el resto.
RAIZ = Path(__file__).resolve().parents[2]

# Modulos cuyo suelo importa mas que su media: si uno de estos baja, es una senal, no un numero.
CRITICOS = {
    "project2_race_engineer/telemetry.py": "sostiene la regla de datos del proyecto",
    "project2_race_engineer/graph.py": "es el agente: enrutado, memoria y HITL",
    "project3_forensic_steward/vision.py": "es donde se decide si hubo incidente o no",
}


def medir() -> list[tuple[float, str, int, int]]:
    """Ejecuta la suite con cobertura y devuelve (porcentaje, modulo, sentencias, sin cubrir)."""
    proceso = subprocess.run(
        # `json` y no `csv`: `csv` NO es un formato valido de `--cov-report` en esta version de
        # pytest-cov (los validos son term, term-missing, xml, json, html, lcov...). Se comprobo al
        # fallar, no se supuso.
        [sys.executable, "-m", "pytest", "-p", "no:warnings",
         "--cov=src", "--cov-report=json", "--cov-report=", "-q"],
        cwd=RAIZ, capture_output=True, text=True,
    )
    informe = RAIZ / "coverage.json"
    if not informe.exists():
        # Un FileNotFoundError a secas no dice nada: el problema es que la medicion no se produjo.
        print(f"la medicion no se produjo (pytest termino con {proceso.returncode})")
        print((proceso.stdout or "")[-1200:])
        print((proceso.stderr or "")[-1200:])
        raise SystemExit(1)

    datos = json.loads(informe.read_text(encoding="utf-8"))
    informe.unlink(missing_ok=True)

    filas: list[tuple[float, str, int, int]] = []
    for ruta, info in datos["files"].items():
        resumen = info["summary"]
        total = resumen["num_statements"]
        if total < 15:  # los ficheros triviales no aportan nada a la lectura
            continue
        modulo = ruta.replace("\\", "/").split("src/")[-1]
        filas.append((round(resumen["percent_covered"], 1), modulo, total, resumen["missing_lines"]))
    return sorted(filas)


def main() -> None:
    filas = medir()
    print("| Cobertura | Modulo | Sentencias | Sin cubrir |")
    print("|---|---|---|---|")
    for porcentaje, modulo, total, sin_cubrir in filas:
        marca = "🔴" if porcentaje < 60 else ("🟡" if porcentaje < 80 else "🟢")
        nota = f" ⚠️ *{CRITICOS[modulo]}*" if modulo in CRITICOS else ""
        print(f"| {marca} **{porcentaje}%** | `{modulo}`{nota} | {total} | {sin_cubrir} |")

    media = sum(f[0] for f in filas) / len(filas)
    print(f"\nMedia simple de los {len(filas)} modulos: **{media:.1f}%**")

    bajos = [f for f in filas if f[1] in CRITICOS and f[0] < 70]
    if bajos:
        print("\n**Modulos criticos por debajo del 70%:**")
        for porcentaje, modulo, _, _ in bajos:
            print(f"- `{modulo}` — {porcentaje}% ({CRITICOS[modulo]})")


if __name__ == "__main__":
    main()
