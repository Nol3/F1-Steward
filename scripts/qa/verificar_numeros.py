"""Comprueba que los numeros que los documentos AFIRMAN son los que el proyecto TIENE.

Por que existe
--------------
Auditoria del 2026-10-13. Los mismos numeros —tests, defectos, cobertura— estaban escritos **a mano en
cinco ficheros**, y habian divergido:

| Lo que decia el README | Lo que habia |
|---|---|
| 399 tests | **461** |
| 28 casos de humo | **30** |
| 35 / 38 defectos (en dos sitios del MISMO fichero) | **43** |
| 78,18 % de cobertura | **78,4 %** |
| Deteccion `n = 3` | **`n = 9`** |

Un dato escrito a mano en cinco sitios se queda viejo en cuatro. Y el README es **lo primero que lee
quien evalua el proyecto**: un numero que no cuadra hace dudar de todos los demas, incluidos los que si
son ciertos.

Esto lo convierte en un fallo de CI. No comprueba la prosa: comprueba los **numeros que se afirman**, uno
por uno, contra la medida real.

    uv run python scripts/qa/verificar_numeros.py
    uv run python scripts/qa/verificar_numeros.py --escribir   # regenera docs/qa/numeros.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

NUMEROS = RAIZ / "docs" / "qa" / "numeros.json"
COBERTURA = RAIZ / "data" / "outputs" / "coverage.json"
PIT_LOSS = RAIZ / "data" / "processed" / "pit_loss.json"
PIT_LOSS_SENS = RAIZ / "data" / "processed" / "pit_loss_sensibilidad.json"


# ---------------------------------------------------------------------------------------------
# Medir
# ---------------------------------------------------------------------------------------------

def _contar_tests(ruta: str | None = None) -> int:
    """Cuenta los tests que pytest COLECCIONA. No los ejecuta: contar cuesta segundos.

    `--collect-only -q` NO lista los identificadores uno a uno: agrupa por fichero y da la cuenta
    (`tests/test_smoke.py: 30`). La primera version de esto buscaba lineas `fichero::test`, no
    encontraba ninguna y devolvia **0** — que es peor que un error, porque el verificador habria dicho
    "el README miente" senalando un cero inventado por el propio verificador.
    """
    orden = ["uv", "run", "pytest", "-p", "no:warnings", "--collect-only", "-q"]
    if ruta:
        orden.append(ruta)
    salida = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True).stdout
    return sum(int(n) for n in re.findall(r":\s*(\d+)\s*$", salida, re.MULTILINE))


def medir() -> dict:
    registro = (RAIZ / "docs" / "qa" / "defect_register.md").read_text(encoding="utf-8")
    casos = RAIZ / "data" / "processed" / "casos_evaluacion.jsonl"
    numeros = {
        "tests": _contar_tests(),
        "smoke": _contar_tests("tests/test_smoke.py"),
        "defectos": len(re.findall(r"^\| \[BUG-\d+\]", registro, re.MULTILINE)),
        "defectos_detallados": len(re.findall(r"^### BUG-\d+", registro, re.MULTILINE)),
        "casos_evaluacion": len(casos.read_text(encoding="utf-8").splitlines()) if casos.exists() else 0,
        # Los requisitos se cuentan en la MATRIZ, que es donde se declaran. Si el README dice otro
        # numero, uno de los dos esta mal — y el que suele estar mal es el que se escribio a mano.
        "requisitos": len(set(re.findall(
            r"REQ-\d+",
            (RAIZ / "docs" / "qa" / "traceability_matrix.md").read_text(encoding="utf-8"),
        ))),
    }
    if COBERTURA.exists():
        datos = json.loads(COBERTURA.read_text(encoding="utf-8"))
        total = datos.get("totals", {})
        cubiertas = total.get("covered_lines", 0)
        sentencias = total.get("num_statements", 0)
        numeros["cobertura_pct"] = round(100 * cubiertas / sentencias, 2) if sentencias else None
        numeros["sentencias"] = sentencias

    # Recuento de tareas del roadmap: se CUENTA de las casillas, no se copia a mano. El resumen decia
    # "28 abiertas de 114" mientras el fichero tenia 32 abiertas de 135, y ademas ≥4 de esas "abiertas"
    # ya estaban hechas. Un numero contado a mano se queda viejo en silencio; este se comprueba.
    roadmap = (RAIZ / "docs" / "roadmap.md").read_text(encoding="utf-8")
    numeros["tareas_roadmap_abiertas"] = len(re.findall(r"^\s*- \[ \]", roadmap, re.MULTILINE))
    numeros["tareas_roadmap_hechas"] = len(re.findall(r"^\s*- \[x\]", roadmap, re.MULTILINE))
    numeros["tareas_roadmap_total"] = (
        numeros["tareas_roadmap_abiertas"] + numeros["tareas_roadmap_hechas"]
    )

    # Pit loss medido (Mejora nº 4): los documentos deben citar lo que los JSON tienen, incluidos los
    # valores por circuito. Si el JSON falta, la medida queda en None y las afirmaciones avisan.
    if PIT_LOSS.exists():
        pl = json.loads(PIT_LOSS.read_text(encoding="utf-8"))
        numeros["pit_loss_global_s"] = pl.get("global_mediana_estables_fiables_s")
        numeros["pit_loss_n_paradas"] = pl.get("global_n_paradas_estables_fiables")
        for c in pl.get("circuitos", []):
            if c.get("fiable") and c.get("location"):
                numeros[f"pit_loss_{c['location']}"] = c["perdida_mediana_s"]
    if PIT_LOSS_SENS.exists():
        sens = json.loads(PIT_LOSS_SENS.read_text(encoding="utf-8"))
        numeros["pit_loss_sens_total"] = sens.get("total_escenarios")
        numeros["pit_loss_sens_cambian"] = sens.get("escenarios_que_cambian")
        numeros["pit_loss_sens_pct"] = sens.get("pct_que_cambia")
        numeros["pit_loss_sens_recomiendan"] = sens.get("escenarios_que_recomiendan_parar_con_22")
    return numeros


# ---------------------------------------------------------------------------------------------
# Comprobar
# ---------------------------------------------------------------------------------------------

# Cada afirmacion: (fichero, patron con UN grupo numerico, clave de la medida real).
# Se escribe el patron tal como esta en el documento: si alguien reescribe la frase, la comprobacion
# deja de encontrarla y lo DICE, en vez de pasar en silencio — que es como se cuela un numero viejo.
AFIRMACIONES: list[tuple[str, str, str]] = [
    ("README.md", r"\*\*Tests: (\d+) en verde\*\*", "tests"),
    ("README.md", r"\*\*smoke suite: (\d+) en", "smoke"),
    ("README.md", r"\| Tests \| \*\*(\d+) en verde\*\*", "tests"),
    ("README.md", r"\| Smoke suite \| \*\*(\d+) casos", "smoke"),
    ("README.md", r"tests/ +# (\d+) tests", "tests"),
    ("README.md", r"\| \*\*Fase 4: pack de QA\*\* \| ✅ \| Plan, (\d+) defectos", "defectos"),
    ("README.md", r"\*\*(\d+) defectos, todos cerrados\*\*", "defectos"),
    ("docs/qa/README.md", r"\| Test cases \| \*\*(\d+)\*\*", "tests"),
    ("README.md", r"\| \*\*(\d+) requisitos\*\* → criterios", "requisitos"),
    ("docs/qa/README.md", r"\| \*\*(\d+) requirements\*\* → acceptance", "requisitos"),
    ("docs/qa/README.md", r"\| \[`defect_register.md`\]\(defect_register.md\) \| \*\*(\d+) defects\*\*", "defectos"),
    # --- La DETECCION del Steward visual: el `n` que cada documento publica debe ser el que el
    # proyecto TIENE (`casos_evaluacion`). Antes el verificador MEDIA este dato y ninguna afirmacion
    # lo usaba, asi que un documento pudo publicar `n = 3` (y un borrador `n = 8`) sin que nada
    # avisara. El `n` va en el DENOMINADOR de la tasa; se captura ahi a proposito.
    ("README.md", r"\*\*Detección\*\* \(¿hay algo que revisar\?\) \| \*\*\d+/(\d+)", "casos_evaluacion"),
    ("docs/roadmap.md", r"Acierto \| \*\*Detección \d+/(\d+)\*\*", "casos_evaluacion"),
    ("docs/hallazgos_evaluacion_steward.md",
     r"\*\*Detección\*\* \(¿hay algo que revisar\?\) \| \*\*\d+/(\d+)", "casos_evaluacion"),
    ("docs/roadmap.md", r"\| Tests \| \*\*(\d+) en verde\*\*", "tests"),
    ("docs/roadmap.md", r"smoke suite \*\*(\d+) en", "smoke"),
    ("docs/roadmap.md", r"\*\*Pack de QA completo\*\*: plan, \*\*(\d+) defectos\*\*", "defectos"),
    ("docs/qa/coverage_report.md", r"\| \*\*Total coverage\*\* \| \*\*([\d.]+) %\*\*", "cobertura_pct"),
    ("README.md", r"\*\*cobertura medida: ([\d,]+) %\*\*", "cobertura_pct"),
    ("README.md", r"\| Cobertura \| \*\*([\d,]+) %\*\* medida", "cobertura_pct"),
    ("README.md", r"\| \[`coverage_report.md`\]\(docs/qa/coverage_report.md\) \| \*\*([\d,]+) %\*\*", "cobertura_pct"),
    ("docs/roadmap.md", r"\| Cobertura \| \*\*([\d,]+) %\*\* con umbral", "cobertura_pct"),
    ("docs/qa/README.md", r"\| \[`coverage_report.md`\]\(coverage_report.md\) \| \*\*([\d.,]+) %\*\*", "cobertura_pct"),
    ("docs/qa/README.md", r"\| Code coverage \| \*\*([\d.,]+) %\*\*", "cobertura_pct"),
    # --- El RECUENTO DE TAREAS del roadmap: se cuenta de las casillas del propio fichero. El resumen
    # decia "28 abiertas de 114" cuando habia 32 de 135 y varias "abiertas" ya hechas.
    ("docs/roadmap.md", r"\*\*Resumen: (\d+) tareas abiertas de \d+\*\*", "tareas_roadmap_abiertas"),
    ("docs/roadmap.md", r"\*\*Resumen: \d+ tareas abiertas de (\d+)\*\*", "tareas_roadmap_total"),
    ("docs/roadmap.md", r"tareas abiertas de \d+\*\* \((\d+) hechas\)", "tareas_roadmap_hechas"),
    # --- El PIT LOSS medido (Mejora nº 4): global, por circuito y su sensibilidad, en los tres sitios
    # que lo publican. Cada uno con su patron: si un documento reescribe la frase, la comprobacion avisa.
    ("README.md", r"Mediana global \*\*([\d,]+) s\*\* \(n=", "pit_loss_global_s"),
    ("README.md", r"Mediana global \*\*[\d,]+ s\*\* \(n=(\d+)", "pit_loss_n_paradas"),
    ("README.md", r"cambia la recomendación\s+en \*\*(\d+) de \d+ escenarios", "pit_loss_sens_cambian"),
    ("README.md", r"cambia la recomendación\s+en \*\*\d+ de (\d+) escenarios", "pit_loss_sens_total"),
    ("README.md", r"cambia la recomendación\s+en \*\*\d+ de \d+ escenarios \(([\d,]+) %\)", "pit_loss_sens_pct"),
    ("docs/roadmap.md", r"global \*\*([\d,]+) s\*\*, n=143", "pit_loss_global_s"),
    ("docs/roadmap.md", r"en \*\*(\d+) de \d+ escenarios \([\d,]+ %\)\*\*", "pit_loss_sens_cambian"),
    ("docs/roadmap.md", r"en \*\*\d+ de (\d+) escenarios \([\d,]+ %\)\*\*", "pit_loss_sens_total"),
    ("docs/roadmap.md", r"en \*\*\d+ de \d+ escenarios \(([\d,]+) %\)\*\*", "pit_loss_sens_pct"),
    ("docs/hallazgos_pit_loss.md", r"Global \(circuitos estables y fiables\): ([\d,]+) s\*\*", "pit_loss_global_s"),
    ("docs/hallazgos_pit_loss.md", r"Resultado: (\d+) escenarios", "pit_loss_sens_total"),
    ("docs/hallazgos_pit_loss.md", r"escenarios, (\d+) cambian", "pit_loss_sens_cambian"),
    ("docs/hallazgos_pit_loss.md", r"cambian \(([\d,]+) %\)", "pit_loss_sens_pct"),
    ("docs/hallazgos_pit_loss.md", r"parar\*\* con 22 s: \*\*(\d+) casos\*\*", "pit_loss_sens_recomiendan"),
    ("docs/hallazgos_pit_loss.md", r"\| Austin \(EEUU 2024\) \| 21 \| \*\*([\d,]+) s\*\*", "pit_loss_Austin"),
    ("docs/hallazgos_pit_loss.md", r"\| Barcelona \(España 2024\) \| 41 \| \*\*([\d,]+) s\*\*", "pit_loss_Barcelona"),
    ("docs/hallazgos_pit_loss.md", r"\| Suzuka \(Japón 2024\) \| 35 \| \*\*([\d,]+) s\*\*", "pit_loss_Suzuka"),
    ("docs/hallazgos_pit_loss.md",
     r"\| Marina Bay \(Singapur 2026\) \| 16 \| \*\*([\d,]+) s\*\*", "pit_loss_Marina Bay"),
    ("docs/hallazgos_pit_loss.md", r"\| Monza \(Italia 2024\) \| 30 \| \*\*([\d,]+) s\*\*", "pit_loss_Monza"),
]


def _normalizar(valor: str) -> float:
    """`78,18` y `78.18` son el mismo numero. Se comparan como numeros, no como texto."""
    return float(valor.replace(",", "."))


def comprobar(numeros: dict) -> list[str]:
    problemas: list[str] = []
    por_fichero: dict[str, int] = {}
    for fichero, patron, clave in AFIRMACIONES:
        ruta = RAIZ / fichero
        if not ruta.exists():
            problemas.append(f"{fichero}: el fichero NO EXISTE (afirmacion sin comprobar)")
            continue
        texto = ruta.read_text(encoding="utf-8")
        encontrados = re.findall(patron, texto)
        if not encontrados:
            problemas.append(
                f"{fichero}: no se encuentra la frase del patron {patron!r}. Si se reescribio, "
                f"actualiza el patron: una afirmacion que no se comprueba es una que puede mentir."
            )
            continue
        esperado = numeros.get(clave)
        if esperado is None:
            problemas.append(f"{fichero}: no hay medida para {clave!r}")
            continue
        por_fichero[fichero] = por_fichero.get(fichero, 0) + len(encontrados)
        for bruto in encontrados:
            real = _normalizar(bruto)
            if abs(real - float(esperado)) > 0.05:
                problemas.append(f"{fichero}: dice {bruto} y el valor real es {esperado} ({clave})")
    return problemas


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--escribir", action="store_true",
                        help="regenera docs/qa/numeros.json con lo medido")
    args = parser.parse_args()

    numeros = medir()
    print("MEDIDO (la fuente de verdad es la medida, no el documento):")
    for k, v in numeros.items():
        print(f"  {k:<20} {v}")
    print()

    if numeros["defectos"] != numeros["defectos_detallados"]:
        print(f"OJO: {numeros['defectos']} defectos en la tabla resumen pero "
              f"{numeros['defectos_detallados']} con entrada detallada.")
        print("     Un defecto sin reproduccion, causa raiz ni test no es un defecto registrado:")
        print("     es una fila. La tabla promete lo que el cuerpo tiene que dar.")
        print()

    if args.escribir:
        NUMEROS.parent.mkdir(parents=True, exist_ok=True)
        NUMEROS.write_text(json.dumps(numeros, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"escrito: {NUMEROS.relative_to(RAIZ)}")
        return 0

    problemas = comprobar(numeros)
    if problemas:
        print(f"INCOHERENCIAS: {len(problemas)}")
        for p in problemas:
            print(f"  - {p}")
        print()
        print("VEREDICTO: los documentos afirman numeros que el proyecto no tiene. Un dato que no")
        print("cuadra hace dudar de todos los demas, incluidos los que si son ciertos.")
        return 1

    print(f"VEREDICTO: las {len(AFIRMACIONES)} afirmaciones coinciden con lo medido.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
