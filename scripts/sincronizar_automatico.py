"""Sincroniza un video de carrera con los tiempos de FastF1 SIN analizarlo entero.

El problema
-----------
Tienes la carrera grabada (2 h, 1,87 GB) y los datos de FastF1 con los tiempos de sesion. Para cortar
un clip del incidente hay que saber en que SEGUNDO DEL VIDEO ocurre algo que los datos situan en un
tiempo de sesion. La version anterior lo hacia leyendo el contador de vueltas a mano y dejando el
desfase escrito en el codigo (`OFFSET_LOCAL`, `OFFSET_VIDEO`), que solo vale para ESE video.

La idea
-------
El contador de vueltas de la retransmision cambia UNA vez por vuelta. Asi que:

  1. **Extraer solo esa franja** (200x30 px de la esquina) a 0,5 fps, en UNA pasada de ffmpeg.
  2. **Detectar los cambios** por diferencia de pixeles: local, determinista y gratis. Cada pico es un
     cambio de vuelta, y su precision la da el video (2 s), no un modelo.
  3. **Preguntar al modelo solo unas pocas veces** para anclar QUE numero de vuelta es cada tramo.
     Leer el numero no se puede hacer por pixeles (hay que reconocer digitos), pero solo hacen falta
     ~50 lecturas de una imagen de 200x30, no 400 lecturas del fotograma entero.
  4. **Ajustar** la recta tiempo_de_sesion = a * tiempo_de_video + b y REPORTAR los residuos.

El paso 4 es el que convierte esto en una herramienta y no en un truco: si los residuos son grandes o
la pendiente se aleja de 1, la sincronizacion no vale y hay que decirlo, no usarla.

    uv run python scripts/sincronizar_automatico.py --video "videos/2026-09-26 12-56-24.mp4"
    uv run python scripts/sincronizar_automatico.py --video ... --desde 3000 --hasta 3700  # validar
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import requests  # noqa: E402
from PIL import Image  # noqa: E402

from src.common.llm import load_env, resolve  # noqa: E402
from src.project3_forensic_steward.vision import _cabeceras  # noqa: E402

# Franja del contador de vueltas, medida sobre un fotograma real: es la linea "LAP n/m" que corona la
# clasificacion vertical de la izquierda. Recortar SOLO esa linea importa: si el recorte incluye la
# fila del lider, la clasificacion cambia cada pocos segundos y los picos de diferencia dejan de ser
# cambios de vuelta.
FRANJA = (0, 88, 200, 118)

SALIDA = RAIZ / "data" / "outputs" / "sincronizacion"
PREGUNTA = "Que numero de vuelta muestra? Responde solo: LAP n/m"
# n/m con holgura: el modelo a veces escribe "LAP 35 / 51" o "35/51".
PATRON_LAP = re.compile(r"\bLAP\s*(\d{1,2})\s*/\s*(\d{1,3})\b", re.I)


def duracion(video: Path) -> float:
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(salida)


def extraer_franja(
    video: Path, destino: Path, fps: float, desde: float = 0.0, hasta: float | None = None
) -> list[tuple[float, Path]]:
    """Extrae la franja del contador en UNA pasada de ffmpeg. Devuelve [(segundo, ruta)].

    Una sola pasada y un recorte diminuto: es lo que hace que esto sea viable en una grabacion de dos
    horas. Extraer el fotograma entero costaria ~1,9 GB de PNG y horas.
    """
    destino.mkdir(parents=True, exist_ok=True)
    for viejo in destino.glob("*.png"):
        viejo.unlink()
    x0, y0, x1, y1 = FRANJA
    orden = [
        "ffmpeg", "-y",
        *(["-ss", f"{desde:.3f}"] if desde else []),
        "-i", str(video),
        *(["-t", f"{hasta - desde:.3f}"] if hasta else []),
        # `showinfo` imprime el instante REAL de cada fotograma. Antes se ASUMIA que los fotogramas
        # caian en desde + i/fps, y no es cierto: `fps` decide en funcion de los timestamps de entrada
        # y puede descartar o repetir fotogramas. Con esa suposicion, los tiempos salian irregulares
        # (saltos de 150, 76, 118 s donde las vueltas duran 108 s fijos) y el ajuste se iba a 1,09 de
        # pendiente. Los instantes hay que LEERLOS, no calcularlos.
        "-vf", f"crop={x1 - x0}:{y1 - y0}:{x0}:{y0},fps={fps},showinfo",
        "-loglevel", "info",
        str(destino / "f_%06d.png"),
    ]
    proceso = subprocess.run(orden, capture_output=True, text=True, errors="replace")
    instantes = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", proceso.stderr)]
    rutas = sorted(destino.glob("f_*.png"))
    if len(instantes) < len(rutas):
        # Si faltan instantes, mejor decirlo que emparejar mal: un desfase de un fotograma desplaza TODO.
        print(f"    OJO: {len(rutas)} imagenes pero {len(instantes)} instantes; se usa el calculo")
        return [(desde + i / fps, r) for i, r in enumerate(rutas)]
    # `fps` puede emitir una linea de mas (el fotograma de cierre): se recorta a lo que hay.
    instantes = instantes[: len(rutas)]
    # Con -ss, ffmpeg reescribe los timestamps a partir de 0: hay que devolverlos al video original.
    return [(desde + t, r) for t, r in zip(instantes, rutas, strict=True)]


# Umbral de brillo para quedarse con el TEXTO del contador y tirar el fondo.
#
# Medido: los graficos de la F1 son SEMITRANSPARENTES, asi que detras del "LAP 35/51" se ven los
# coches moviendose y el recorte cambia todo el rato. Comparando en crudo, la mediana de diferencia
# entre fotogramas era 25 y el cambio de vuelta solo llegaba a 62: un ratio de 2,5, indistinguible del
# ruido. Quedandose solo con los pixeles claros (>180) la mediana baja a 24 y el cambio de vuelta sube
# a 1371: ratio 57. El cambio de vuelta pasa de invisible a inequivoco.
UMBRAL_TEXTO = 180


def _vector(ruta: Path) -> np.ndarray:
    """Mascara de los pixeles CLAROS: el texto del contador, sin el fondo semitransparente."""
    with Image.open(ruta) as img:
        gris = np.asarray(img.convert("L"), dtype=np.float32)
    return (gris > UMBRAL_TEXTO).astype(np.float32)


# Suelo absoluto del umbral, en pixeles de texto cambiados. Medido a 1 fps: los fotogramas estaticos
# dan una mediana de 16 y los que contienen un cambio de vuelta pasan de 600. Sin este suelo, el
# umbral relativo (mediana * factor) se desploma cuando el contador esta quieto la mayor parte del
# tiempo — que es justo lo normal — y entonces TODO parece un cambio: 155 "cambios" en 700 s donde
# solo hay 7 vueltas.
UMBRAL_MINIMO = 200
# Un cambio de vuelta anima el grafico durante unos segundos, asi que aparece como una RACHA de
# muestras altas consecutivas, no como un pico suelto. Se agrupan y se toma el inicio de la racha,
# que es cuando el contador empieza a cambiar.
HUECO_MAXIMO_S = 3.0


def cambios(
    franjas: list[tuple[float, Path]], factor: float = 8.0
) -> tuple[list[float], list[float]]:
    """Instantes en que CAMBIA el contador, por diferencia de pixeles (gratis y local).

    Devuelve el inicio de cada racha de cambio. El umbral combina un criterio relativo (la propia
    serie) con un suelo absoluto, porque el relativo solo es fragil.
    """
    if len(franjas) < 3:
        return [], []
    vectores = [_vector(r) for _, r in franjas]
    # Con la mascara binaria, la diferencia util es CUANTOS pixeles de texto cambian, no la media.
    difs = [float(np.abs(vectores[i] - vectores[i - 1]).sum()) for i in range(1, len(vectores))]
    umbral = max(float(np.median(difs)) * factor, UMBRAL_MINIMO)

    instantes: list[float] = []
    fuerzas: list[float] = []
    inicio_racha: float | None = None
    fuerza_racha = 0.0
    anterior: float | None = None

    def _cerrar(t_inicio: float, fuerza: float) -> None:
        instantes.append(t_inicio)
        fuerzas.append(fuerza)

    for i, d in enumerate(difs):
        t = franjas[i + 1][0]
        if d > umbral:
            if inicio_racha is None:
                inicio_racha = t
                fuerza_racha = 0.0
            # La FUERZA de la racha es su cambio mas grande: distingue la transicion real (los digitos
            # cambian, cientos de pixeles) de un falso positivo (el fondo deja pasar brillo, unos
            # pocos). Medido en el video completo: 397 "cambios" para 51 vueltas.
            fuerza_racha = max(fuerza_racha, d)
            anterior = t
        elif inicio_racha is not None and anterior is not None and t - anterior > HUECO_MAXIMO_S:
            _cerrar(inicio_racha, fuerza_racha)
            inicio_racha = None
    if inicio_racha is not None:
        _cerrar(inicio_racha, fuerza_racha)
    return instantes, fuerzas, difs


def leer_vuelta(
    ruta: Path, modelo: str, cache: dict, t_video: float | None = None, timeout: float = 120.0
) -> tuple[int, int] | None:
    """Lee "LAP n/m" de la franja. Con cache en disco: releer es gratis.

    La clave de cache es el INSTANTE DEL VIDEO, no el nombre del fichero. Los recortes se numeran
    desde 0 en cada extraccion, asi que `f_000001.png` es t=0 en un analisis del video entero y t=3000
    en un analisis de un segmento: con el nombre como clave, la segunda ejecucion reutilizaria las
    lecturas de la primera y daria por buenas vueltas que no corresponden a esos fotogramas.
    """
    clave = f"{ruta.parent.name}@{t_video:.1f}" if t_video is not None else f"{ruta.parent.name}/{ruta.name}"
    if clave in cache:
        valor = cache[clave]
        return tuple(valor) if valor else None

    resuelto = resolve("vision", model=modelo)
    # Se agranda: 200x30 px es legible para una persona, pero ampliado el modelo falla menos.
    grande = ruta.with_name(ruta.stem + "_big.png")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(ruta), "-vf", "scale=1000:-1", "-loglevel", "error", str(grande)],
        capture_output=True,
    )
    fuente = grande if grande.exists() else ruta
    try:
        b64 = base64.b64encode(fuente.read_bytes()).decode()
        # Se reutiliza `_cabeceras` del modulo de vision en vez de armar las cabeceras aqui: el
        # proveedor exige la de sesion y duplicar esa logica es la forma de que se desincronicen.
        resp = requests.post(
            f"{resuelto.base_url.rstrip('/')}/chat/completions",
            headers=_cabeceras(resuelto, f"f1-sync-{int(time.time())}"),
            json={
                "model": resuelto.model,
                "max_tokens": 200,
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": PREGUNTA},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ]}],
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        cuerpo = resp.json()
        texto = ((cuerpo.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    except Exception as exc:  # noqa: BLE001 - una lectura que falla no puede tumbar la sincronizacion
        print(f"    fallo leyendo {ruta.name}: {type(exc).__name__}")
        texto = ""
    finally:
        grande.unlink(missing_ok=True)

    m = PATRON_LAP.search(texto)
    valor = (int(m.group(1)), int(m.group(2))) if m else None
    # OJO: los fallos NO se guardan. La primera version cacheaba tambien el fallo, asi que un error
    # transitorio (o un bug de la propia llamada) quedaba congelado para siempre: la siguiente
    # ejecucion leia "no hay lectura" de la cache y no volvia a intentarlo. Solo se cachea lo que se
    # leyo bien; un fallo se reintenta en la siguiente pasada.
    if valor:
        cache[clave] = list(valor)
    return valor


def vueltas_de_fastf1(gp: str, year: int, sesion_tipo: str) -> dict[int, float]:
    """Segundo de sesion en que EMPIEZA cada vuelta, segun FastF1."""
    import fastf1

    sesion = fastf1.get_session(year, gp, sesion_tipo)
    sesion.load(laps=True, telemetry=False, weather=False, messages=False)
    inicio: dict[int, float] = {}
    for _, fila in sesion.laps.iterrows():
        lap = fila.get("LapNumber")
        t = fila.get("LapStartTime")
        if lap is None or t is None or lap != lap or t != t:
            continue
        lap = int(lap)
        segundos = t.total_seconds() if hasattr(t, "total_seconds") else float(t)
        # La PRIMERA vez que aparece la vuelta: en una vuelta con parada en boxes hay varias filas.
        if lap not in inicio or segundos < inicio[lap]:
            inicio[lap] = segundos
    return inicio


def ajustar(pares: list[tuple[float, float]], duracion_s: float = 0.0) -> dict:
    """Desfase entre el video y la sesion, por MEDIANA, con su incertidumbre.

    Por que no un ajuste por minimos cuadrados
    ------------------------------------------
    Se probo, y con pocos pares y un outlier se va entero: daba pendientes de 0,92 o 1,09 y residuos
    de 20-170 s, cuando el desfase real de cada par era casi constante. Con 6-8 puntos, un solo par
    malo arrastra la recta y con ella TODOS los cortes.

    Lo que si es robusto: cada par da un desfase (`inicio_de_vuelta - t_video`) y el desfase verdadero
    es el mismo para todos. La MEDIANA de esos desfases no se mueve por un par malo, y la desviacion
    absoluta mediana (MAD) dice cuanto se dispersan: esa es la incertidumbre real del corte.

    La pendiente solo se estima si hay linea base para hacerlo. Con pares repartidos en 700 s, la
    pendiente no es medible; afirmarla seria inventarla.
    """
    if len(pares) < 2:
        return {"n": len(pares), "offset": None, "dispersion": None, "pendiente": 1.0,
                "pendiente_medida": False, "max_residuo": None, "mediana_residuo": None}

    desfases = [s - t for t, s in pares]
    mediana = float(np.median(desfases))
    mad = float(np.median(np.abs(np.array(desfases) - mediana)))
    residuos = np.array([d - mediana for d in desfases])

    # ¿Se puede medir la pendiente? Solo si los pares cubren tiempo suficiente: con menos de ~1500 s
    # de linea base, un error de 5 s en un extremo ya inventa una pendiente del 1%.
    t_min, t_max = min(t for t, _ in pares), max(t for t, _ in pares)
    linea_base = t_max - t_min
    pendiente, medida = 1.0, False
    if linea_base > 1500 and mad < 10:
        x = np.array([t for t, _ in pares], dtype=float)
        y = np.array([s for _, s in pares], dtype=float)
        pendiente = float(np.polyfit(x, y, 1)[0])
        medida = True

    return {
        "n": len(pares),
        "offset": mediana,
        "dispersion": mad,
        "pendiente": pendiente,
        "pendiente_medida": medida,
        "linea_base_s": linea_base,
        "residuos": [round(float(r), 2) for r in residuos],
        "max_residuo": float(np.abs(residuos).max()),
        "mediana_residuo": float(np.median(np.abs(residuos))),
        "desfases": [round(d, 1) for d in desfases],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--gp", default="Azerbaiyan")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--sesion", default="R")
    # 1 fps y no 0,5: la franja es diminuta y la extraccion de un segmento de 700 s tarda 8 s, asi que
    # doblar la frecuencia es casi gratis, y la precision de cada transicion pasa de +-2 s a +-1 s.
    parser.add_argument("--fps", type=float, default=1.0, help="muestras por segundo de la franja")
    parser.add_argument("--desde", type=float, default=0.0)
    parser.add_argument("--hasta", type=float, default=None)
    parser.add_argument("--modelo", default=None)
    parser.add_argument("--anclas", type=int, default=0, help="0 = leer todas las vueltas (mas fiable)")
    args = parser.parse_args()

    load_env()
    dur = duracion(args.video)
    print(f"video: {args.video.name} | {dur:.0f}s ({dur / 60:.1f} min)")
    print(f"franja del contador: {FRANJA} | {args.fps} fps")

    destino = SALIDA / args.video.stem.replace(" ", "_")
    t0 = time.time()
    franjas = extraer_franja(args.video, destino, args.fps, args.desde, args.hasta)
    print(f"extraidos {len(franjas)} recortes en {time.time() - t0:.0f}s")
    if len(franjas) < 3:
        print("no hay suficientes recortes: revisa --desde/--hasta y que el video tenga la franja")
        return 1

    instantes, fuerzas, difs = cambios(franjas)
    print(f"cambios del contador detectados: {len(instantes)}")
    if not instantes:
        print("no se detecto ningun cambio: el video puede no tener la franja en esa posicion")
        return 1

    # Cada cambio marca el paso a la vuelta siguiente. Se lee el numero DENTRO de cada tramo (en el
    # medio, lejos del cambio, para no pillar la transicion a medias).
    tramos: list[tuple[float, float]] = []
    bordes = [franjas[0][0], *instantes, franjas[-1][0]]
    for i in range(len(bordes) - 1):
        tramos.append((bordes[i], bordes[i + 1]))

    cache_ruta = SALIDA / "cache_lecturas.json"
    cache: dict = json.loads(cache_ruta.read_text(encoding="utf-8")) if cache_ruta.exists() else {}

    modelo = args.modelo or resolve("vision").model
    print(f"modelo de lectura: {modelo}\n")

    # NO se lee en todos los tramos. Un cambio detectado por pixeles puede ser un parpadeo del
    # grafico, y eso crea tramos de pocos segundos. Una vuelta de F1 no dura menos de 40 s, asi que un
    # tramo corto no puede ser una vuelta: leerlo cuesta una llamada y no aporta nada. Filtrarlo por
    # esta regla del dominio es lo que hace viable analizar dos horas de video (de ~400 lecturas a ~60).
    MIN_DURACION_VUELTA_S = 40.0
    lecturas: list[tuple[float, int, int]] = []  # (t_video del centro, vuelta, total)
    ultima_lectura = -1e9
    for i, (ini, fin) in enumerate(tramos):
        centro = (ini + fin) / 2
        if centro - ultima_lectura < MIN_DURACION_VUELTA_S:
            continue
        mas_cerca = min(franjas, key=lambda par: abs(par[0] - centro))
        valor = leer_vuelta(mas_cerca[1], modelo, cache, t_video=mas_cerca[0])
        ultima_lectura = mas_cerca[0]
        if valor:
            lecturas.append((mas_cerca[0], valor[0], valor[1]))
            print(f"  tramo {i:3d}  t={mas_cerca[0]:7.1f}s  ->  LAP {valor[0]}/{valor[1]}")
        else:
            print(f"  tramo {i:3d}  t={mas_cerca[0]:7.1f}s  ->  sin lectura")

    cache_ruta.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    if len(lecturas) < 2:
        print("\nmenos de dos lecturas: no se puede ajustar")
        return 1

    # EMPAREJAMIENTO: el cambio DETECTADO, no el centro del tramo.
    #
    # Aqui estuvo el error de metodo de la primera version: se leia la vuelta en el CENTRO del tramo
    # (para no pillar la transicion a medias) y luego se emparejaba ESE instante con el inicio de
    # vuelta de los datos. Pero el centro esta media vuelta despues del inicio, y como las vueltas
    # duran entre 76 y 150 s, ese desfase variaba y el ajuste salia con residuos de 25 s.
    #
    # Lo que marca el inicio de una vuelta es el CAMBIO del contador. Asi que se lee en el centro
    # (para leer bien) pero se empareja el BORDE del tramo.
    inicio_datos = vueltas_de_fastf1(args.gp, args.year, args.sesion)

    # MONOTONIA: el contador de vueltas NUNCA baja en una retransmision en directo. Medido: las
    # lecturas salian 23, 24, 24, 25, 24, 25, 26, 25... y esos retrocesos son errores de lectura del
    # modelo (el hueco del contador a veces muestra otra cosa). Filtrarlos por una regla del dominio es
    # mas fiable que intentar leer mejor: la fisica de la carrera ya dice que no puede bajar.
    lecturas_ordenadas: list[tuple[float, int, int]] = []
    maximo_visto = 0
    for t, vuelta, total in sorted(lecturas, key=lambda x: x[0]):
        if vuelta < maximo_visto:
            continue
        maximo_visto = vuelta
        lecturas_ordenadas.append((t, vuelta, total))
    pares: list[tuple[float, float]] = []
    dudosos: list[tuple[float, int]] = []
    descartes: list[str] = []
    for i in range(1, len(lecturas_ordenadas)):
        t_antes, vuelta_antes, _ = lecturas_ordenadas[i - 1]
        t_ahora, vuelta_ahora, _ = lecturas_ordenadas[i]
        # Solo hay transicion si la vuelta CAMBIA. Si dos tramos seguidos dan la misma vuelta, el
        # cambio que los separa era un parpadeo del grafico, no una vuelta nueva.
        if vuelta_ahora == vuelta_antes:
            descartes.append(f"t={t_ahora:.0f}s: el contador no cambio (vuelta {vuelta_ahora} repetida)")
            continue
        # El borde del tramo es el cambio MAS FUERTE entre las dos lecturas, no el ultimo.
        #
        # Medido en el video completo: se detectan 397 cambios para 51 vueltas, asi que elegir "el
        # ultimo antes de la lectura" coge un falso positivo la mayoria de las veces y desplaza el
        # corte. La transicion real mueve cientos de pixeles de texto; un falso positivo, unos pocos.
        candidatos = [
            (t, fza) for t, fza in zip(instantes, fuerzas, strict=True) if t_antes < t <= t_ahora
        ]
        if not candidatos:
            continue
        # Se toma el cambio MAS FUERTE del intervalo, y se cuenta aparte si el intervalo tenia varios.
        #
        # Se probo a descartar los intervalos ambiguos (mas de un cambio) y es peor: con 397 cambios
        # detectados para 51 vueltas, casi TODOS los intervalos son ambiguos, y el filtro dejo el
        # analisis con UN solo par. La fuerza tampoco separa (los falsos positivos son tan fuertes como
        # las transiciones). Asi que se usa el mas fuerte y se informa de cuantos eran ambiguos: es una
        # senal de calidad, no un criterio para tirar datos.
        if len(candidatos) > 1:
            dudosos.append((candidatos[0][0], len(candidatos)))
        borde = max(candidatos, key=lambda par: par[1])[0]
        if vuelta_ahora not in inicio_datos:
            descartes.append(f"t={borde:.0f}s: la vuelta {vuelta_ahora} no esta en FastF1")
            continue
        pares.append((borde, inicio_datos[vuelta_ahora]))
    sin_dato = len(descartes)
    for d in descartes:
        print(f"  descartado: {d}")

    print(f"\npares (video, datos): {len(pares)}"
          + (f" | descartados por no estar en FastF1: {sin_dato}" if sin_dato else "")
          + (f" | intervalos ambiguos (varios cambios): {len(dudosos)}" if dudosos else ""))
    ajuste = ajustar(pares, dur)
    if ajuste["offset"] is None:
        print("no hay pares suficientes para ajustar")
        return 1

    print(f"  desfases por par: {ajuste['desfases']}")
    print(f"  desfase (mediana): {ajuste['offset']:.1f}s | incertidumbre (MAD): {ajuste['dispersion']:.1f}s")
    print(f"  residuo maximo: {ajuste['max_residuo']:.2f}s | mediana: {ajuste['mediana_residuo']:.2f}s")
    if ajuste["pendiente_medida"]:
        deriva = (ajuste["pendiente"] - 1) * dur
        print(f"  pendiente medida: {ajuste['pendiente']:.6f} sobre {ajuste['linea_base_s']:.0f}s "
              f"-> deriva {deriva:+.1f}s en todo el video")
    else:
        deriva = 0.0
        print(f"  pendiente: NO MEDIBLE con {ajuste['linea_base_s']:.0f}s de linea base. Se asume 1 "
              f"(tiempo real) y se dice, en vez de inventar un numero.")

    # Veredicto explicito: una sincronizacion imprecisa NO se usa, se dice.
    if ajuste["dispersion"] > 15:
        veredicto = (f"NO FIABLE: los desfases se dispersan {ajuste['dispersion']:.0f}s. "
                     f"No sirve para cortar clips.")
    elif ajuste["dispersion"] > 5:
        veredicto = (f"ACEPTABLE CON AVISO: incertidumbre de {ajuste['dispersion']:.0f}s. Sirve para "
                     f"cortar clips de mas de {2 * ajuste['dispersion']:.0f}s, no para menos.")
    elif abs(deriva) > 30:
        veredicto = f"REVISAR: deriva de {deriva:+.0f}s. Puede haber fotogramas perdidos."
    else:
        veredicto = f"FIABLE: incertidumbre de {ajuste['dispersion']:.1f}s."
    print(f"\nVEREDICTO: {veredicto}")

    resultado = {
        "video": str(args.video),
        "duracion_s": dur,
        "franja": FRANJA,
        "fps": args.fps,
        "cambios_detectados": len(instantes),
        "lecturas": [{"t_video": t, "vuelta": v, "total": n} for t, v, n in lecturas],
        "ajuste": ajuste,
        "deriva_s": deriva,
        "offset_video": ajuste["offset"],
        "veredicto": veredicto,
    }
    salida = SALIDA / f"sincronizacion_{args.video.stem.replace(' ', '_')}.json"
    salida.write_text(json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nguardado: {salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
