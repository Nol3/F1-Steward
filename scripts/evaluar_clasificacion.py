"""Mide la dimension de CLASIFICACION sobre las 45 decisiones reales de la FIA (D-1, hito 3.10).

Por que hacia falta
-------------------
El acierto del proyecto se medía con `n = 3` clips, y con `n = 3` cada caso vale el 33 %: no se puede
afirmar una tasa, solo describir tres casos. Las **45 decisiones** del corpus son una muestra 15 veces
mayor, y ya estan descargadas.

De donde sale la etiqueta (esto es lo que hace la medida valida)
----------------------------------------------------------------
Del **nombre del fichero de la FIA** (`doc_id`): `..._decision_-_car_10_-_alleged_causing_a_collision_`.
Es la clasificacion con la que la propia FIA archivo el asunto. **No** del campo `fact`, que es el texto
que se va a clasificar: sacar la etiqueta de la entrada seria escribir la respuesta en la pregunta.

Y **no** del campo `infringement`: trae la cita legal ("Alleged breach of Appendix L, Chapter IV, Art 2
(d)"), que es el articulo infringido, no el tipo de incidente.

Los dos brazos, y por que son dos
---------------------------------
  A — el `fact` oficial. **CIRCULAR, y se dice en el informe.** El `fact` contiene literalmente los
      terminos de la taxonomia ("Car 10 allegedly causing a collision"), asi que este numero no mide
      acierto: mide que las palabras coinciden. Sirve para hacer visible la distancia con B.

  B — una observacion **estilo vision, en espanol**. Es la entrada que el sistema recibe de verdad
      (lo que el modelo de vision escribe mirando el fotograma) y el vocabulario que la taxonomia dice
      cubrir en su comentario ("el modelo de vision responde en espanol y escribio 'golpea
      lateralmente', no 'colision'"). Este es el numero honesto.

      El brazo B se genera UNA vez y se guarda: es una llamada por caso y no hace falta repetirla.

Uso:
    uv run python scripts/evaluar_clasificacion.py
    uv run python scripts/evaluar_clasificacion.py --regenerar   # ignora la cache
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.common.llm import chat_model, message_text  # noqa: E402
from src.project3_forensic_steward import taxonomy as T  # noqa: E402

DECISIONS = RAIZ / "data" / "processed" / "decisions.jsonl"
CACHE = RAIZ / "data" / "outputs" / "eval_clasificacion_observaciones.json"
CACHE_B = RAIZ / "data" / "outputs" / "eval_clasificacion_observaciones_b.json"

# Se pide una observacion FISICA, sin el termino con el que la FIA archivo el asunto. El objetivo es
# reproducir lo que un modelo de vision reporta: que se ve, no como se tipifica.
# Segunda formulacion, para validar. El conjunto A se uso para DEDUCIR los alias en espanol, asi que
# medir solo sobre el esta optimista. El conjunto B se genera con otro encargo y **no se toca nada
# despues de mirarlo**: si el arreglo solo funcionara en A, aqui se caeria.
PROMPT_B = (
    "Eres comisario de Formula 1 y describes por radio lo que acabas de ver en el video, para que "
    "otro comisario decida. Cuenta el hecho fisico: quien, donde, y que paso.\n\n"
    "En espanol, 2 o 3 frases. No nombres la infraccion ni cites articulos del reglamento.\n\n"
    "Lo que ha pasado: {facto}\n\n"
    "Responde solo con la descripcion."
)

PROMPT = (
    "Eres un observador que describe lo que se ve en un incidente de Formula 1, para que un comisario "
    "decida. Describe SOLO lo fisico: quien, donde y que paso (contacto, salida de pista, adelantamiento, "
    "entrada a boxes...).\n\n"
    "Escribe en espanol, en 1 o 2 frases, como si lo estuvieras viendo en el video.\n"
    "NO uses el nombre legal de la infraccion ni cites articulos: describe el hecho, no como se tipifica.\n\n"
    "Incidente: {facto}\n\n"
    "Responde SOLO con la descripcion, sin preambulo."
)


def _normalizar_texto(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def generar_observacion(facto: str, llm, prompt: str = PROMPT) -> str | None:
    """Pide la observacion estilo vision. Devuelve None si el modelo no contesta (no se cachea)."""
    respuesta = llm.invoke(prompt.format(facto=facto))
    # `message_text`, no `.content`: la API de Responses (la que sirve `gpt-6-luna`) devuelve el
    # contenido como LISTA de bloques, y hacer `.strip()` sobre eso revienta con un AttributeError.
    # Medido: las 45 generaciones fallaron por esto antes de usar el helper.
    return _normalizar_texto(message_text(respuesta)) or None


def cargar_observaciones(regenerar: bool, ruta: Path = CACHE) -> dict[str, str]:
    if regenerar or not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def guardar_observaciones(obs: dict[str, str], ruta: Path = CACHE) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(obs, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--regenerar", action="store_true",
                        help="ignora la cache y vuelve a pedir las observaciones al modelo")
    parser.add_argument("--conjunto", choices=["a", "b"], default="a",
                        help="a = el conjunto usado para deducir los alias; b = validacion independiente")
    args = parser.parse_args()

    decisiones = [json.loads(line) for line in DECISIONS.read_text(encoding="utf-8").splitlines()]
    casos = []
    sin_etiqueta = 0
    for d in decisiones:
        etiqueta = T.normalizar(d.get("doc_id") or "")
        if not etiqueta:
            sin_etiqueta += 1
            continue
        casos.append({"doc_id": d.get("doc_id"), "fact": _normalizar_texto(d.get("fact") or ""),
                      "etiqueta": etiqueta})

    print(f"CONJUNTO {args.conjunto.upper()}"
          + ("  (el que se uso para deducir los alias: el numero esta optimista)"
             if args.conjunto == "a" else "  (validacion independiente: NO se toca nada despues)")
          )
    print(f"decisiones en el corpus: {len(decisiones)}")
    print(f"con etiqueta (del nombre del fichero de la FIA): {len(casos)}")
    if sin_etiqueta:
        print(f"descartadas por no poder etiquetarlas: {sin_etiqueta}  <- se declaran, no se esconden")
    print()

    # ---- Brazo A: el fact oficial (CIRCULAR) -------------------------------------------------
    aciertos_a = [c for c in casos if (T.clasificar(c["fact"]) or [(None, 0)])[0][0] == c["etiqueta"]]

    # ---- Brazo B: observacion estilo vision, en espanol --------------------------------------
    ruta_cache = CACHE_B if args.conjunto == "b" else CACHE
    prompt = PROMPT_B if args.conjunto == "b" else PROMPT
    if args.regenerar and ruta_cache.exists():
        ruta_cache.unlink()
    cache = cargar_observaciones(args.regenerar, ruta_cache)
    pendientes = [c for c in casos if c["doc_id"] not in cache]
    if pendientes:
        print(f"generando {len(pendientes)} observaciones (una llamada por caso)...")
        # Rol `rag_answer`: es el rol de generacion de texto del proyecto (los validos son
        # rag_answer, judge, router, translation, agent, vision). Aqui no hay pregunta ni citas, pero
        # lo que se pide es TEXTO a partir de datos, que es exactamente lo que hace ese rol.
        llm = chat_model("rag_answer", temperature=0, max_tokens=300, timeout=60)
        fallos = 0
        for c in pendientes:
            try:
                texto = generar_observacion(c["fact"], llm, prompt)
            except Exception as exc:  # noqa: BLE001 - un fallo de red no puede tumbar la medida
                print(f"   fallo generando {c['doc_id'][:50]}: {type(exc).__name__}")
                fallos += 1
                continue
            if texto:
                cache[c["doc_id"]] = texto
            else:
                fallos += 1
                print(f"   el modelo no contesto para {c['doc_id'][:50]}")
        guardar_observaciones(cache, ruta_cache)
        if fallos:
            print(f"   {fallos} sin observacion: NO se cachean, se reintentaran")
        print()

    con_texto = [c for c in casos if cache.get(c["doc_id"])]
    # Una respuesta que dice "no tengo informacion" NO es una clasificacion fallida: no hay nada que
    # clasificar. Contarla como fallo mezcla un problema de generacion con uno de clasificacion, y
    # hunde el numero por algo que la taxonomia no puede arreglar. Se separa y se declara.
    negativas = [c for c in con_texto if T.sin_observacion(cache[c["doc_id"]])]
    casos_b = [c for c in con_texto if not T.sin_observacion(cache[c["doc_id"]])]
    aciertos_b = [
        c for c in casos_b
        if (T.clasificar(cache[c["doc_id"]]) or [(None, 0)])[0][0] == c["etiqueta"]
    ]

    # ---- Informe ------------------------------------------------------------------------------
    def pct(n, total):
        return f"{100 * n / total:.0f} %" if total else "n/d"

    print("=" * 78)
    print(f"BRAZO A - el `fact` oficial      : {len(aciertos_a)}/{len(casos)} = {pct(len(aciertos_a), len(casos))}")
    print("   ** CIRCULAR **: el fact contiene los terminos de la taxonomia ('allegedly causing a")
    print("   collision'), asi que este numero mide que las palabras coinciden, no que el sistema")
    print("   reconozca un incidente. Esta aqui para que la distancia con B se vea.")
    print()
    n_b = f"{len(aciertos_b)}/{len(casos_b)} = {pct(len(aciertos_b), len(casos_b))}"
    print(f"BRAZO B - observacion estilo vision: {n_b}")
    print("   Este es el numero honesto: la entrada es lo que el sistema recibe de verdad.")
    if negativas:
        print(f"   Ademas, {len(negativas)} casos en que el modelo respondio que NO TIENE informacion")
        print('   ("No se proporciona informacion visual del incidente..."). No cuentan como fallo de')
        print("   clasificacion: no hay observacion que clasificar. Sobre los 45 serian")
        print(f"   {len(aciertos_b)}/{len(casos)} = {pct(len(aciertos_b), len(casos))}.")
    print()

    por_categoria: dict[str, list[int]] = {}
    for c in casos:
        por_categoria.setdefault(c["etiqueta"], [0, 0])[1] += 1
    for c in aciertos_b:
        por_categoria[c["etiqueta"]][0] += 1

    print("Por categoria (brazo B):")
    print(f"  {'categoria':<34} {'acierto':>8} {'n':>4}")
    for cat, (ok, total) in sorted(por_categoria.items(), key=lambda x: -x[1][1]):
        print(f"  {cat:<34} {ok:>4}/{total:<3} {pct(ok, total):>6}")

    fallos_b = [c for c in casos_b if c not in aciertos_b]
    print()
    print(f"Casos donde falla el brazo B: {len(fallos_b)}  <- se publican, valen mas que los aciertos")
    for c in fallos_b[:10]:
        obs = cache[c["doc_id"]]
        dicho = (T.clasificar(obs) or [("(nada)", 0)])[0][0]
        print(f"  esperado {c['etiqueta']:<28} dijo {dicho:<28}")
        print(f"     observacion: {obs[:96]!r}")
    if len(fallos_b) > 10:
        print(f"  ... y {len(fallos_b) - 10} mas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
