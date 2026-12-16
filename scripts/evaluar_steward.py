"""Evaluacion del Steward forense contra el ground truth de la FIA (Hito 3.10).

Que mide y que NO mide
----------------------
Mide el pipeline **de video**: dado un clip, ¿el sistema llega a lo mismo que la FIA? Es la unica
medicion que responde a la pregunta "¿sirve esto?".

Lo que NO hace es dar **un numero unico**. Y no es una limitacion tecnica, es el punto: un "acierto
del 80%" que mezcla deteccion, categoria, coches y sancion esconde justo lo que interesa saber —
**donde falla**. Cada dimension se mide por separado, con su `n`.

Las dos trampas que evita
-------------------------
1. **Circularidad.** La taxonomia se construyo CON el vocabulario de la FIA, asi que medir el
   clasificador contra el texto oficial de la FIA daria ~100% y no probaria nada: la respuesta esta
   escrita en la pregunta. Aqui la entrada es el **clip**, no el texto de la FIA. Ese texto se usa
   solo como ground truth, y el sistema nunca lo ve.
2. **Confundir "no lo se" con un fallo.** Cuando el sistema declara "no concluyente" porque no ve el
   contacto, **puede estar acertando**. Contarlo como error seria medir mal. Es una dimension propia.

    uv run python scripts/evaluar_steward.py
    uv run python scripts/evaluar_steward.py --forzar   # ignora la cache y vuelve a llamar al modelo
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward import cache_vision  # noqa: E402
from src.project3_forensic_steward.frames import preparar  # noqa: E402
from src.project3_forensic_steward.taxonomy import etiqueta  # noqa: E402
from src.project3_forensic_steward.vision import FalloVision, Presupuesto, analizar  # noqa: E402

CASOS = RAIZ / "data" / "processed" / "casos_evaluacion.jsonl"


# ---------------------------------------------------------------------------------------------
# Veredicto del sistema
# ---------------------------------------------------------------------------------------------

def veredicto(observacion) -> str:
    """Traduce la observacion a uno de los cuatro estados que se pueden comparar.

    `indicios` cuenta como incidente a proposito: el sistema ya distingue "no paso nada" de "paso
    algo y no veo el golpe" (BUG-008), y esa distincion es un acierto, no un matiz.
    """
    if observacion.acuerdo is False:
        return "discrepante"
    if observacion.datos.contacto is True or observacion.datos.indicios:
        return "incidente"
    if observacion.datos.contacto is None and not observacion.datos.no_determinable:
        return "no_concluyente"
    if observacion.datos.no_determinable and observacion.datos.contacto is not True:
        return "no_concluyente"
    return "sin_incidente"


def ejecutar(clip: Path, forzar: bool, max_usd: float):
    """Corre el pipeline sobre un clip, reutilizando la cache si esta."""
    analisis = preparar(clip, forzar=forzar)
    clave = cache_vision.clave_de_analisis(clip, n_finos=len(analisis.finos))
    if not forzar:
        guardada = cache_vision.leer(clave)
        if guardada is not None:
            return analisis, guardada, True

    observacion = analizar(analisis.finos, presupuesto=Presupuesto(max_usd=max_usd),
                           sesion=analisis.clave)
    cache_vision.guardar(clave, observacion)
    return analisis, observacion, False


# ---------------------------------------------------------------------------------------------
# Comparaciones por dimension
# ---------------------------------------------------------------------------------------------

def _coches(texto: str) -> set[str]:
    import re

    return {c for c in re.findall(r"\b\d{1,2}\b", texto or "") if 1 <= int(c) <= 99}


def comparar(caso: dict, observacion) -> dict:
    """Devuelve el resultado por dimension. `None` = no evaluable, y NO se cuenta como fallo."""
    ver = veredicto(observacion)
    espera_incidente = caso["incidente"]

    fila: dict = {"caso": caso["caso"], "veredicto": ver, "esperado": espera_incidente}

    # --- 1. Deteccion ---
    if ver == "discrepante":
        fila["deteccion"] = None  # los dos modelos no coinciden: el caso queda sin veredicto
    elif espera_incidente:
        fila["deteccion"] = ver in ("incidente", "no_concluyente")
    else:
        fila["deteccion"] = ver == "sin_incidente"

    # --- 2. Categoria (solo si la FIA la dio: no se puede fallar una pregunta que nadie hizo) ---
    if caso["categoria"] is None:
        fila["categoria"] = None
    else:
        fila["categoria"] = observacion.categoria == caso["categoria"]

    # --- 3. Coches implicados ---
    if not caso["coches"]:
        fila["coches"] = None
    else:
        # Los numeros hay que sacarlos TAMBIEN de `coches_implicados`: el modelo escribe
        # "Alpine azul/rosa con dorsal 43 (Franco Colapinto)" y el 43 esta ahi, no en el resumen.
        # Buscarlos solo en la prosa daba 0% de cobertura en un caso donde el coche SI estaba
        # identificado. (Comprobado: la primera version de esta funcion lo hacia mal.)
        texto_coches = " ".join(observacion.datos.coches_implicados)
        detectados = _coches(texto_coches + " " + observacion.datos.resumen
                             + " " + observacion.datos.maniobra)
        oficiales = set(caso["coches"])
        fila["coches"] = len(detectados & oficiales) / len(oficiales)  # cobertura, no acierto binario

    # --- 3-bis. Deteccion ESTRICTA: solo cuenta si el sistema AFIRMA contacto ---
    # Se mide aparte porque las dos cifras cuentan cosas distintas y la diferencia es informativa.
    # Contar los indicios como deteccion es lo correcto para "¿hay algo que revisar?", pero tiene un
    # coste medido: en un clip sin incidente, "polvo compatible con un incidente" cuenta como
    # positivo. Ver el caso C.
    if ver == "discrepante":
        fila["deteccion_estricta"] = None
    elif espera_incidente:
        fila["deteccion_estricta"] = observacion.datos.contacto is True
    else:
        fila["deteccion_estricta"] = ver == "sin_incidente"

    # --- 4. "No concluyente" bien usado ---
    # Cuenta aparte: declarar que no se ve el contacto en un incidente real NO es un fallo, y
    # contarlo como tal seria medir mal el sistema.
    fila["honesto"] = ver == "no_concluyente" and espera_incidente

    return fila


def _pct(valores: list[bool]) -> str:
    if not valores:
        return "n/a"
    aciertos = sum(1 for v in valores if v)
    return f"{aciertos}/{len(valores)} ({100 * aciertos / len(valores):.0f}%)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--casos", type=Path, default=CASOS)
    parser.add_argument("--forzar", action="store_true", help="ignora la cache")
    parser.add_argument("--max-usd", type=float, default=0.05)
    args = parser.parse_args()

    casos = [json.loads(linea) for linea in args.casos.read_text(encoding="utf-8").splitlines() if linea.strip()]
    print(f"Evaluacion del Steward forense — {len(casos)} casos con ground truth de la FIA\n")

    filas = []
    # Lista, no contador. El informe decia `sin_veredicto: 1` SIN decir cual ni por que, y el caso que
    # se pierde es justo el que importa: en la primera pasada fue S6 (los McLaren). Un contador obliga a
    # buscar a mano el que falta; el identificador y el motivo lo dicen.
    fallos: list[dict] = []
    for caso in casos:
        clip = RAIZ / caso["clip"]
        print(f"— Caso {caso['caso']}: {clip.name}")
        try:
            _, observacion, cacheada = ejecutar(clip, args.forzar, args.max_usd)
        except FalloVision as exc:
            # Un fallo del modelo NO es un resultado: se informa y el caso queda fuera.
            print(f"    FALLO DE VISION: no se pudo evaluar ({exc})\n")
            fallos.append({"caso": caso["caso"], "clip": clip.name, "motivo": str(exc)[:200]})
            continue
        fila = comparar(caso, observacion)
        fila["cacheada"] = cacheada
        filas.append(fila)
        print(f"    {'cache' if cacheada else 'modelo'} | veredicto: {fila['veredicto']} | "
              f"categoria: {etiqueta(observacion.categoria) if observacion.categoria else '—'}")
        print()

    if not filas:
        print("NO HAY DATOS: ningun caso produjo veredicto. Esto no es un resultado, es una averia.")
        return 1

    # --- Tabla por dimension ---
    print("=" * 78)
    print("RESULTADO POR DIMENSION (n es distinto en cada una, y por eso se declara)")
    print("=" * 78)
    print(f"\n{'dimension':<26} {'resultado':<20} n")
    print("-" * 78)
    print(f"{'1. Deteccion':<26} {_pct([f['deteccion'] for f in filas if f['deteccion'] is not None]):<20} "
          f"{sum(1 for f in filas if f['deteccion'] is not None)}")
    print(f"{'   (incluye indicios)':<26} {'':<20}")
    print(f"{'1-bis. Deteccion estricta':<26} "
          f"{_pct([f['deteccion_estricta'] for f in filas if f['deteccion_estricta'] is not None]):<20} "
          f"{sum(1 for f in filas if f['deteccion_estricta'] is not None)}")
    print(f"{'   (solo contacto afirmado)':<26} {'':<20}")
    print(f"{'2. Categoria':<26} {_pct([f['categoria'] for f in filas if f['categoria'] is not None]):<20} "
          f"{sum(1 for f in filas if f['categoria'] is not None)}")
    coches = [f["coches"] for f in filas if f["coches"] is not None]
    cobertura = f"{sum(coches) / len(coches):.0%} de cobertura" if coches else "n/a"
    print(f"{'3. Coches implicados':<26} {cobertura:<20} {len(coches)}")
    honestos = sum(1 for f in filas if f["honesto"])
    # La etiqueta va en una variable y no dentro de la f-string: en Python 3.11 una expresion de
    # f-string no puede llevar barras invertidas, y las comillas escapadas lo son.
    etiqueta_dim = '4. "No concluyente" bien usado'
    print(f"{etiqueta_dim:<26} {str(honestos) + ' caso(s)':<20} {len(filas)}")
    print(f"\nCasos con veredicto: {len(filas)} de {len(casos)}"
          + (f" ({len(fallos)} sin veredicto por fallo del modelo)" if fallos else ""))

    # --- Lo que NO se va a afirmar ---
    print("\n" + "-" * 78)
    print("LIMITES DE ESTA MEDICION (dichos aqui y no descubiertos despues)")
    print("-" * 78)
    n = len(filas)
    print(f"- **n = {n}**. Cada caso vale el {100 / n:.0f}% de la tabla. Con esta muestra no se puede")
    print("  afirmar una tasa de acierto: se puede afirmar QUE PASO EN ESTOS CASOS.")
    if honestos:
        print(f"- {honestos} caso(s) declarado(s) \"no concluyente\" cuentan como ACIERTO de deteccion:")
        print("  el sistema dijo que no podia ver el contacto, y eso es informacion, no un fallo.")
    print("- La sancion NO se evalua aqui: el sistema devuelve el REPARTO de precedentes, no una")
    print("  cifra, porque la decision real depende de factores que no estan en el video.")
    print("- Las DOS cifras de deteccion miden cosas distintas y por eso van juntas: la primera")
    print("  cuenta 'hay algo que revisar' (incluye indicios) y la segunda, 'el sistema afirma")
    print("  contacto'. La diferencia entre ambas ES el coste del campo `indicios`, que existe para no")
    print("  descartar un incidente real por no ver el golpe.")
    print("- El ground truth son los mensajes de direccion de carrera de la FIA, que no los genera")
    print("  ningun modelo. NO se usa \"lo que dice otro modelo de vision\": se midio que tambien se")
    print("  inventa incidentes.")

    dest = RAIZ / "data" / "outputs" / "evaluacion_steward.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fallos:
        # Se nombran, no solo se cuentan: el que se pierde es el que importa.
        print("Casos SIN VEREDICTO (un fallo del modelo no es un resultado):")
        for f in fallos:
            print(f"   {f['caso']} ({f['clip']}): {f['motivo'][:90]}")
        print()
    dest.write_text(json.dumps({"casos": filas, "n": n, "sin_veredicto": fallos},
                               indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nDetalle guardado en {dest.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
