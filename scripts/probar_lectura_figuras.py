"""Prueba si un modelo de vision puede LEER un dibujo normativo sin inventarse las cotas (D-5).

La pregunta que responde
------------------------
El roadmap propone describir las 13 figuras del reglamento e indexarlas. Pero **describir un dibujo
es pedirle a un modelo que lea**, y este proyecto ya midio que los modelos de vision **se inventan
incidentes** (BUG-003). Aqui la pregunta es la misma en otro dominio: *¿se inventa tambien las cotas?*

Por que estas dos figuras y no otras
------------------------------------
El **Appendix C3: DRAWINGS** ocupa las paginas 220-224 y **casi ninguna tiene texto**: la figura es el
contenido. Sin pie de figura no hay nada contra lo que verificar, y una descripcion que no se puede
comprobar es una opinion con formato de dato.

**La pagina 223 es la excepcion**: lleva el pie *(Articles C5.4.6, C5.4.7)*, y esos articulos SI
tienen texto normativo con numeros concretos. Eso da un ground truth **independiente del modelo**:

  C5.4.6  cigüeñal, cojinete de bancada:  diametro >= 44,95 mm | ancho >= 18,95 mm | area >= 2500 mm2
  C5.4.7  cigüeñal, cojinete de biela:   diametro >= 41,95 mm | ancho >= 17,95 mm | area >= 2200 mm2

Si el modelo lee esas cotas, la lectura es verificable. Si lee otras, se ha inventado.

    uv run python scripts/probar_lectura_figuras.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward.vision import (  # noqa: E402
    FalloVision,
    Presupuesto,
    analizar,
)

FIGURAS = RAIZ / "data" / "outputs" / "pdf_images"

# El ground truth, copiado LITERALMENTE de los articulos C5.4.6 y C5.4.7 del reglamento.
ARTICULOS = {
    "C5.4.6": {"diametro": 44.95, "ancho": 18.95, "area": 2500},
    "C5.4.7": {"diametro": 41.95, "ancho": 17.95, "area": 2200},
}

PREGUNTA = (
    "Es una figura tecnica del reglamento de Formula 1 (apendice de planos). "
    "TRANSCRIBE las cotas numericas que aparezcan escritas en el dibujo, tal cual, con su unidad. "
    "Si no hay ninguna cota legible, dilo. NO interpretes ni completes: solo lo que este escrito."
)


def cotas_del_texto(texto: str) -> list[float]:
    """Numeros con pinta de medida (decimales, tipicamente mm). Un entero suelto no cuenta."""
    return sorted({float(n) for n in re.findall(r"\b(\d{1,3}[.,]\d{1,2})\b", texto.replace(",", "."))})


def main() -> int:
    figuras = sorted(FIGURAS.glob("C_p223_*.png"))
    if not figuras:
        print(f"no hay figuras de la p223 en {FIGURAS}. Ejecuta antes `extraer_figuras_reglamento.py --guardar`.")
        return 1

    print("Ground truth (de los articulos del reglamento, NO de un modelo):")
    for articulo, valores in ARTICULOS.items():
        print(f"  {articulo}: diametro {valores['diametro']} | ancho {valores['ancho']} | area {valores['area']}")
    print(f"\nFiguras de la p223: {len(figuras)}\n")

    todas_las_cotas: set[float] = set()
    for figura in figuras:
        print("=" * 78)
        print(figura.name)
        fotograma = F.Fotograma(figura, 0.0, 0.0)
        try:
            observacion = analizar([fotograma], pregunta=PREGUNTA, presupuesto=Presupuesto(max_usd=0.05))
        except FalloVision as exc:
            print(f"  FALLO DE VISION: {exc}")
            continue

        print(f"  modelo: {observacion.modelo} | {observacion.latencia_s:.1f}s | ${observacion.coste_usd or 0:.6f}")
        print(f"  resumen: {observacion.datos.resumen[:220]}")
        if observacion.datos.rotulos:
            print(f"  rotulos leidos: {observacion.datos.rotulos[:6]}")
        if observacion.datos.no_determinable:
            print(f"  NO determinable: {observacion.datos.no_determinable[:160]}")

        cotas = cotas_del_texto(observacion.datos.resumen + " " + " ".join(observacion.datos.rotulos))
        todas_las_cotas.update(cotas)
        print(f"  cotas con decimales que aparecen en su respuesta: {cotas}")

    print("\n" + "=" * 78)
    print("VERIFICACION CONTRA EL ARTICULO (lo unico que decide si esto sirve)")
    print("=" * 78)
    esperadas = {v for valores in ARTICULOS.values() for v in valores.values()}
    acertadas = esperadas & todas_las_cotas
    inventadas = {c for c in todas_las_cotas if c not in esperadas}

    print(f"\nCotas que el reglamento dice que hay: {sorted(esperadas)}")
    print(f"Cotas que el modelo dijo:             {sorted(todas_las_cotas)}")
    print(f"\n  coinciden:  {sorted(acertadas) or 'NINGUNA'}")
    print(f"  inventadas: {sorted(inventadas) or 'ninguna'}")

    if not todas_las_cotas:
        print("\nNO HAY DATOS: el modelo no transcribio ninguna cota. Esto no es un resultado, es una averia.")
        return 1

    print("\n" + "-" * 78)
    if acertadas and not inventadas:
        print("VEREDICTO: la lectura es VERIFICABLE. El modelo leyo cotas que el articulo confirma.")
        print("Las figuras con pie de articulo SI se pueden indexar.")
    elif acertadas and inventadas:
        print("VEREDICTO: lectura PARCIAL. Acerto algunas cotas y se invento otras — lo peor de los dos")
        print("mundos: parece fiable. Indexar esto sin marca de procedencia seria peligroso.")
    else:
        print("VEREDICTO: la lectura NO es verificable contra el articulo.")
    print("-" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
