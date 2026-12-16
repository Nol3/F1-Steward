"""Prueba que la recuperacion devuelve el PLANO junto a su definicion (D-5, fase 2).

Que comprueba
-------------
El objetivo del hito es poder contestar *"¿que muestra el dibujo que define X?"*. Con el texto solo,
el sistema puede citar la definicion pero no enseñar el plano. Aqui se comprueba que una pregunta por
un termino que el reglamento define **apuntando a un dibujo** devuelve las dos cosas: el texto y la
ruta de la imagen.

Por que el texto NO es lo que se prueba
---------------------------------------
El texto ya estaba en el corpus antes de este trabajo (medido: "Journal Bearing Diameter" aparece en un
chunk, con su "(Appendix C3, Drawing 7)"). **Lo que se prueba es que ahora viaje con la imagen.**

    uv run python scripts/probar_recuperacion_planos.py            # usa el indice existente
    uv run python scripts/probar_recuperacion_planos.py --reindexar
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project1_virtual_steward.hybrid_retriever import HybridRetriever  # noqa: E402

# Terminos que el reglamento DEFINE apuntando a un dibujo, y el plano que le corresponde. El numero
# esperado se escribio mirando el texto del reglamento, no el resultado — si se sacara de la respuesta
# que se quiere comprobar, la comprobacion no valdria nada.
CASOS = [
    ("journal bearing diameter", 7),
    ("deck height", 6),
    ("top deck", 6),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reindexar", action="store_true",
                        help="reconstruye el indice antes de probar (necesario tras cambiar la ingesta)")
    args = parser.parse_args()

    retriever = HybridRetriever()
    if args.reindexar:
        info = retriever.build(force=True)
        print(f"indice reconstruido: {info['documents']} documentos en {info['index_seconds']}s\n")

    print(f"{'consulta':<28} {'plano esperado':<16} {'plano devuelto':<16} veredicto")
    print("-" * 84)

    aciertos = 0
    for consulta, esperado in CASOS:
        resultados = retriever.query(consulta, k=5)
        # Se busca, entre los resultados, alguno que traiga plano adjunto.
        con_plano = [r for r in resultados if r.images]
        planos = sorted({n for r in con_plano for n in r.drawings})

        if not planos:
            print(f"{consulta:<28} {esperado:<16} {'ninguno':<16} "
                  f"*** sin plano: el termino se recupera pero sin imagen ***")
            continue

        if esperado in planos:
            aciertos += 1
            print(f"{consulta:<28} {esperado:<16} {str(planos):<16} OK")
        else:
            print(f"{consulta:<28} {esperado:<16} {str(planos):<16} "
                  f"*** devuelve otro plano ***")

    print("\n" + "=" * 84)
    if aciertos == len(CASOS):
        print(f"VEREDICTO: los {len(CASOS)} terminos se recuperan CON su plano. La pregunta del hito")
        print("se puede contestar: el sistema devuelve la definicion y el dibujo que la define.")
    else:
        print(f"VEREDICTO: {aciertos} de {len(CASOS)}. No esta resuelto.")

    # Detalle del primero, para poder mirarlo a mano.
    print("\n--- detalle de la primera consulta ---")
    for r in retriever.query(CASOS[0][0], k=3):
        marca = f" [planos {r.drawings}]" if r.drawings else ""
        print(f"  {r.citation}{marca}")
        if r.images:
            print(f"    imagen: {r.images[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
