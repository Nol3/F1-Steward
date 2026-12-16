"""Verifica el mapa pagina -> numero de dibujo leyendo los rotulos de los propios planos (D-5).

La hipotesis que se comprueba
-----------------------------
El apendice C3: DRAWINGS ocupa las paginas 220-224 y tiene **10 figuras**. El texto del reglamento
cita **Drawings 1 a 10**. La hipotesis es que **el orden de pagina es el orden de los dibujos**:

    p220 -> Drawing 1, 2      p223 -> Drawing 7, 8
    p221 -> Drawing 3, 4      p224 -> Drawing 9, 10
    p222 -> Drawing 5, 6

**Por que hay que comprobarlo y no basta con suponerlo.** De esta correspondencia depende que se pueda
adjuntar la imagen correcta a cada definicion: si el orden no fuera el de los numeros, la respuesta
devolveria **el plano equivocado** — un error peor que no devolver ninguno, porque parece correcto.

**Como se comprueba, y por que esto SI es un uso valido del modelo.** Cada plano lleva su numero
escrito ("Drawing 7"). Se le pide al modelo que lo TRANSCRIBA, y se contrasta con lo que predice la
hipotesis. La diferencia con el caso que se descarto (describir la figura) es que aqui **hay contra que
comparar**: una prediccion hecha ANTES de leer. El modelo no establece el mapa; solo se le usa para
**refutarlo o confirmarlo**, y si se equivoca, se nota.

    uv run python scripts/verificar_mapa_dibujos.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward.vision import FalloVision, Presupuesto, analizar  # noqa: E402

FIGURAS = RAIZ / "data" / "outputs" / "pdf_images"

# La hipotesis, escrita ANTES de leer nada. Si el modelo dice otra cosa, la hipotesis cae.
HIPOTESIS = {
    220: [1, 2], 221: [3, 4], 222: [5, 6], 223: [7, 8], 224: [9, 10],
}

PREGUNTA = (
    "Es un plano tecnico del apendice de dibujos del reglamento de Formula 1. "
    "TRANSCRIBE literalmente el titulo del plano, incluido el numero que aparece como "
    "'Drawing N'. Solo lo que este escrito, sin interpretar."
)


def numero_leido(texto: str) -> int | None:
    m = re.search(r"[Dd]rawing\s+(\d{1,2})", texto)
    return int(m.group(1)) if m else None


def main() -> int:
    paginas = sorted(HIPOTESIS)
    total = sin_numero = 0
    paginas_ok = paginas_mal = 0
    mapa: dict[int, str] = {}  # numero de dibujo -> fichero. Es el artefacto que se persigue.
    print("Hipotesis: cada pagina del apendice contiene SU PAR de dibujos (el conjunto, no el orden).\n")
    print(f"{'pagina':<8} {'esperado':<12} {'leido':<12} {'veredicto'}")
    print("-" * 64)

    for pagina in paginas:
        # NO se asume el orden de los ficheros dentro de la pagina. El nombre lleva un hash, asi que
        # `sorted()` da un orden arbitrario: emparejar por posicion fue el fallo de la primera version
        # de este script, y produjo un falso negativo (dijo que la hipotesis caia cuando no).
        # Lo que se comprueba es el CONJUNTO.
        figuras = sorted(FIGURAS.glob(f"C_p{pagina}_*.png"))
        esperados = set(HIPOTESIS[pagina])
        leidos: dict[int, str] = {}

        for figura in figuras:
            total += 1
            try:
                observacion = analizar([F.Fotograma(figura, 0.0, 0.0)], pregunta=PREGUNTA,
                                       presupuesto=Presupuesto(max_usd=0.03))
            except FalloVision as exc:
                print(f"{pagina:<8} {sorted(esperados)!s:<12} {'FALLO':<12} {exc}")
                sin_numero += 1
                continue
            leido = numero_leido(observacion.datos.resumen + " " + " ".join(observacion.datos.rotulos))
            if leido is None:
                sin_numero += 1
                print(f"{pagina:<8} {sorted(esperados)!s:<12} {'sin numero':<12} "
                      f"leyo: {' '.join(observacion.datos.resumen.split())[:50]}")
            else:
                leidos[leido] = figura.name
                mapa[leido] = figura.name

        if not leidos:
            paginas_mal += 1
            continue
        coincide = set(leidos) == esperados
        paginas_ok += coincide
        paginas_mal += not coincide
        marca = "COINCIDE" if coincide else "*** NO COINCIDE ***"
        print(f"{pagina:<8} {sorted(esperados)!s:<12} {sorted(leidos)!s:<12} {marca}")

    print("\n" + "=" * 64)
    if total == 0:
        print("NO HAY DATOS: no se leyo ninguna figura. Esto no es un resultado, es una averia.")
        return 1
    print(f"figuras leidas: {total} | sin numero: {sin_numero}")
    print(f"paginas cuyo CONJUNTO coincide: {paginas_ok} de {len(paginas)}")
    print(f"\ndibujos identificados: {len(mapa)} de 10 -> {sorted(mapa)}")

    destino = FIGURAS / "mapa_dibujo_fichero.json"
    import json

    destino.write_text(json.dumps({str(k): v for k, v in sorted(mapa.items())},
                                  indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"mapa dibujo -> fichero guardado en {destino.relative_to(RAIZ)}")

    print()
    if paginas_mal == 0 and len(mapa) == 10:
        print("VEREDICTO: la hipotesis se sostiene. Cada pagina contiene SU PAR, y ademas el modelo")
        print("identifico los 10 dibujos por su rotulo. **Dos confirmaciones independientes**, asi")
        print("que las imagenes se pueden adjuntar a su definicion.")
    else:
        print(f"VEREDICTO: NO se sostiene ({paginas_mal} paginas no coinciden, {len(mapa)} dibujos")
        print("identificados). Sin la correspondencia completa NO se adjuntan imagenes: un plano")
        print("equivocado parece correcto, y eso es peor que no devolver ninguno.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
