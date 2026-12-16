"""Extrae y CATALOGA las figuras del reglamento (Hito D-5, primer paso).

Por que existe este script antes de describir nada
--------------------------------------------------
El roadmap afirma que hay **13 figuras con contenido normativo** en 254 paginas. Pero la extraccion
que se hizo en su momento dejo **5 imagenes** en `data/outputs/pdf_images/`, y no habia script que la
reprodujera: era una prueba puntual.

**Antes de describir figuras hay que saber cuantas hay.** Si el numero esta mal, el hito se construye
sobre una base falsa y el "13 de 13" del criterio de salida no significaria nada. Este proyecto ya se
ha comido una vez un numero medido que dejo de ser cierto (el coste, BUG-037) y no conviene repetirlo
en el primer paso de un hito.

Que mide
--------
- Cuantas imagenes hay EMBEBIDAS en total (el roadmap dice ~1.500, casi todas adornos repetidos).
- Cuantas son **distintas** (por hash del contenido, no por nombre).
- Cuantas superan un tamano minimo, que es el filtro que separa una figura de un adorno.

    uv run python scripts/extraer_figuras_reglamento.py            # solo informa
    uv run python scripts/extraer_figuras_reglamento.py --guardar  # ademas las extrae
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import pymupdf  # noqa: E402

REGLAMENTO = RAIZ / "data" / "fia_regulations" / "2026"
SALIDA = RAIZ / "data" / "outputs" / "pdf_images"

# Tamano minimo para considerar que una imagen es una FIGURA y no un adorno de pagina. Se declara
# como constante para que el criterio se pueda discutir: un umbral escondido en un `if` no se discute.
MIN_ANCHO, MIN_ALTO = 300, 200


def _catalogo() -> tuple[list[dict], Counter]:
    """Recorre los PDFs y devuelve (candidatas, cuenta de hashes repetidos)."""
    candidatas: list[dict] = []
    hashes: Counter = Counter()

    for pdf in sorted(REGLAMENTO.glob("*.pdf")):
        documento = pymupdf.open(pdf)
        for numero_pagina in range(len(documento)):
            for imagen in documento[numero_pagina].get_images(full=True):
                xref = imagen[0]
                try:
                    datos = documento.extract_image(xref)
                except Exception:  # noqa: BLE001 - una imagen ilegible no puede tumbar el catalogo
                    continue
                ancho, alto = datos["width"], datos["height"]
                huella = hashlib.sha256(datos["image"]).hexdigest()[:16]
                hashes[huella] += 1
                candidatas.append(
                    {
                        "pdf": pdf.name,
                        "seccion": pdf.name.split("_")[1],
                        "pagina": numero_pagina + 1,
                        "ancho": ancho,
                        "alto": alto,
                        "huella": huella,
                        "bytes": len(datos["image"]),
                        "ext": datos["ext"],
                    }
                )
        documento.close()
    return candidatas, hashes


def mapa_dibujo_articulo() -> dict[int, list[str]]:
    """Para cada dibujo del apendice, los parrafos del reglamento que lo REFERENCIAN.

    Por que esto y no una descripcion del modelo
    --------------------------------------------
    El plan del hito era describir cada figura con el modelo de vision e indexar la descripcion. Se
    probo, y **la lectura del modelo no es verificable**: sobre el dibujo de la p223 dijo
    "Articles 5.6.6 and 5.6.7" cuando el pie de pagina dice "Articles C5.4.6, C5.4.7" — y **5.6.6 no
    existe en el reglamento**. Puede ser una errata del modelo o del propio plano; **no se puede
    distinguir sin ver la imagen**, y eso es exactamente el problema: una lectura que no se puede
    comprobar.

    Esto si se puede comprobar: el reglamento **nombra sus dibujos en el texto** y los usa para
    definir terminos ("Journal Bearing Diameter": (Appendix C3, Drawing 7) ...). Los parrafos que los
    citan son texto literal del reglamento, no la opinion de nadie, y van al indice con la RUTA de la
    imagen: la respuesta puede devolver el plano sin que ningun modelo lo haya descrito.
    """
    import re

    mapa: dict[int, list[str]] = {}
    for pdf in sorted(REGLAMENTO.glob("*.pdf")):
        documento = pymupdf.open(pdf)
        texto = "".join(documento[p].get_text() for p in range(len(documento)))
        documento.close()
        # Parrafos que citan un dibujo. Se normalizan los espacios porque el PDF corta las lineas.
        for parrafo in re.split(r"\n(?=[A-Z0-9])", texto):
            limpio = " ".join(parrafo.split())
            for coincidencia in re.finditer(r"[Dd]rawing\s+(\d{1,2})", limpio):
                numero = int(coincidencia.group(1))
                # Una VENTANA alrededor de la cita, no el parrafo entero: los parrafos del reglamento
                # son largos y el de "Drawing 6" empezaba hablando de "Co-Processing", a cientos de
                # caracteres de la referencia. Guardar el bloque entero daba contexto que no venia a
                # cuento; la ventana contiene la cita y lo que la rodea.
                inicio = max(0, coincidencia.start() - 260)
                fin = min(len(limpio), coincidencia.end() + 340)
                fragmento = ("..." if inicio else "") + limpio[inicio:fin] + ("..." if fin < len(limpio) else "")
                if fragmento not in mapa.setdefault(numero, []):
                    mapa[numero].append(fragmento)
    return mapa


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--guardar", action="store_true", help="extrae las figuras a disco")
    args = parser.parse_args()

    if not REGLAMENTO.exists():
        print(f"no encuentro el reglamento en {REGLAMENTO}")
        return 1

    candidatas, hashes = _catalogo()
    if not candidatas:
        print("NO HAY DATOS: no se encontro ninguna imagen. Esto no es un resultado, es una averia.")
        return 1

    grandes = [c for c in candidatas if c["ancho"] >= MIN_ANCHO and c["alto"] >= MIN_ALTO]
    # Distintas = una vez por huella. Es lo que separa "1.500 imagenes" de "cuantas figuras hay".
    distintas = {c["huella"]: c for c in grandes}.values()
    repetidas = sum(1 for c in candidatas if hashes[c["huella"]] > 1)

    print(f"reglamento: {len(list(REGLAMENTO.glob('*.pdf')))} PDFs\n")
    print(f"{'imagenes embebidas en total':<44} {len(candidatas):>6}")
    print(f"{'  de ellas, repetidas (misma huella)':<44} {repetidas:>6}")
    print(f"{'  huellas distintas':<44} {len(hashes):>6}")
    print(f"{'superan {MIN_ANCHO}x{MIN_ALTO} px':<44} {len(grandes):>6}")
    print(f"{'  y son distintas entre si':<44} {len(list(distintas)):>6}")

    print("\nCandidatas a figura, por seccion:")
    por_seccion = Counter(c["seccion"] for c in distintas)
    for seccion, cuenta in sorted(por_seccion.items()):
        print(f"  seccion {seccion}: {cuenta}")

    print("\nDetalle:")
    for c in sorted(distintas, key=lambda c: (c["seccion"], c["pagina"])):
        veces = hashes[c["huella"]]
        marca = f" (repetida {veces}x)" if veces > 1 else ""
        print(f"  {c['seccion']:<9} p{c['pagina']:<4} {c['ancho']}x{c['alto']:<5} "
              f"{c['bytes'] / 1024:>6.1f} KB{marca}")

    total_distintas = len(list(distintas))
    print(f"\nCONCLUSION: {total_distintas} figuras candidatas "
          f"(el roadmap afirma 13). "
          + ("COINCIDE." if total_distintas == 13 else
             "NO coincide: la diferencia hay que explicarla antes de describir nada."))

    # --- El mapa dibujo -> parrafos que lo citan. Verificable, sin ningun modelo. ---
    mapa = mapa_dibujo_articulo()
    print(f"\n{'=' * 74}")
    print(f"DIBUJOS QUE EL TEXTO DEL REGLAMENTO CITA: {len(mapa)}")
    print("=" * 74)
    for numero in sorted(mapa):
        primero = mapa[numero][0]
        print(f"\n  Drawing {numero} ({len(mapa[numero])} parrafo(s)):")
        print(f"    {primero[:180]}")

    destino = SALIDA / "mapa_dibujo_articulo.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    import json

    destino.write_text(json.dumps(mapa, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nMapa guardado en {destino.relative_to(RAIZ)}")

    if args.guardar:
        SALIDA.mkdir(parents=True, exist_ok=True)
        guardadas = 0
        for pdf in sorted(REGLAMENTO.glob("*.pdf")):
            documento = pymupdf.open(pdf)
            for numero_pagina in range(len(documento)):
                for imagen in documento[numero_pagina].get_images(full=True):
                    datos = documento.extract_image(imagen[0])
                    huella = hashlib.sha256(datos["image"]).hexdigest()[:16]
                    if huella not in {c["huella"] for c in distintas}:
                        continue
                    nombre = f"{pdf.name.split('_')[1]}_p{numero_pagina + 1}_{huella[:6]}.{datos['ext']}"
                    destino = SALIDA / nombre
                    if not destino.exists():
                        destino.write_bytes(datos["image"])
                        guardadas += 1
            documento.close()
        print(f"\nGuardadas {guardadas} figuras nuevas en {SALIDA.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
