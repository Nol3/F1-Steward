"""Corta los clips de los incidentes de una carrera a partir de los datos de FastF1 (Hito 3.6).

Que problema resuelve
---------------------
Tienes la carrera entera (2 h 10 min, 1,87 GB). Los incidentes estan en FastF1 con su hora, pero no
en que segundo del video. Esta herramienta hace la cadena completa:

  1. **Localizar** los incidentes con datos ($0): los mensajes de direccion de carrera de la FIA.
  2. **Convertir** su hora a segundo del video, con una calibracion medida una sola vez.
  3. **Cortar** con ffmpeg ($0): solo los segundos alrededor de cada incidente.
  4. **Etiquetar** gratis: el mensaje de la FIA y su decision final son el ground truth, asi que cada
     clip sale ya convertido en **caso de evaluacion**.

Tres trampas de los datos, todas medidas
---------------------------------------
1. **La columna `Lap` de los mensajes es la vuelta cuando se EMITIO el mensaje, no la del incidente.**
   Los mensajes de "NOTED" e "UNDER INVESTIGATION" se emiten minutos despues, asi que su vuelta es
   posterior a la del incidente (medido: el incidente del turno 1 fue en la vuelta ~35 y los mensajes
   que lo describen dicen vuelta 38-42).
2. **La hora fiable es la que va entre parentesis**: `(16:11:31)`. Se repite identica en todos los
   mensajes del mismo incidente y es la hora local del circuito (UTC+4 en Baku).
3. **`track_status` da tiempos de SESION exactos**, y las banderas se emiten en tiempo real (a
   diferencia de las notas de los comisarios). Son la mejor huella de donde hubo algo.

Como se calibra (una vez por video)
-----------------------------------
- **Desfase video**: se lee el contador de vueltas en pantalla y se busca el momento exacto en que
  cambia de vuelta (`scripts/sincronizar_video.py`). Medido aqui: la vuelta 28 empieza en t=3437 s del
  video y en 6327,7 s de la sesion -> `OFFSET_VIDEO = 2890,7 s`.
- **Desfase de hora local**: se cruza un safety car de `track_status` (tiempo de sesion) con su hora
  local. Medido aqui: `OFFSET_LOCAL = -36418 s`, validado de forma independiente porque la bandera
  amarilla que el video muestra en t=4596 s coincide con la que la FIA registro 14 s antes.

Aviso de derechos: un clip de retransmision sirve para MEDIR y desarrollar, no para publicarlo. Los
videos de demo para LinkedIn deben salir de grabacion propia en simulador o de la reconstruccion.

Uso:
    uv run python scripts/cortar_incidentes.py --listar
    uv run python scripts/cortar_incidentes.py --cortar 4
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "data" / "outputs" / "clips"
VIDEOS = RAIZ / "videos"

# --- Calibracion medida para este video (ver docstring). Cambiar de video = volver a medirlas. ---
OFFSET_VIDEO = 2890.7   # video_t = session_t - OFFSET_VIDEO
# OJO con la hora: la de parentesis es LOCAL del circuito (UTC+4 en Baku) y la de `track_status` es
# de sesion. El desfase se derivo como `sesion = UTC_segundos - 36418`, y como UTC = local - 14400,
# queda `sesion = local_segundos - 50818`. La primera version uso -36418 y los clips salian de 0 KB
# porque pedia el segundo 19000 de un video de 7804: mezclar las dos horas cuesta 4 horas exactas.
OFFSET_LOCAL = -50818.0  # session_t = local_segundos + OFFSET_LOCAL
# Margen de seguridad del corte: la calibracion tiene ~15 s de error medido, asi que el clip tiene
# que ser mas ancho que eso o el incidente se queda fuera.
ANTES_S = 15.0
DESPUES_S = 15.0
# Duracion del video: se MIDE, no se fija. Estaba a mano (7804,34) y eso solo valia para ese video;
# con cualquier otro, los cortes se pedirian fuera de rango.
DURACION_VIDEO = 7804.34  # valor de referencia; `duracion_video()` lo mide de verdad
# La retransmision EN DIRECTO no suele estar enfocando el incidente cuando ocurre: el realizador esta
# en otra parte. Medido en este video: la colision del turno 1 fue en t=4582 s y el directo mostraba
# una vista fija de la pista sin coches; la repeticion ("REPLAY" en pantalla) llego en t=4740-4780 s.
# Para tener evidencia VISUAL hay que cortar tambien la repeticion.
REPLAY_DESFASE_S = 160.0
REPLAY_ANTES_S = 10.0
REPLAY_DESPUES_S = 30.0


@dataclass
class Incidente:
    """Un incidente con su hora real, sus coches y la decision de los comisarios."""

    clave: str
    hora_local: str
    # Vuelta del MENSAJE. OJO: es la vuelta en que se emitio, no la del incidente (medido: el del
    # Turn 1 salio en la 38 y ocurrio en la 36). Se guarda para poder buscar por vuelta, informando
    # siempre de que vuelta traia el mensaje para no fingir una precision que no hay.
    vuelta: int | None = None
    coches: list[str] = field(default_factory=list)
    lugar: str = ""
    tipo: str = ""
    mensajes: list[str] = field(default_factory=list)
    decision: str | None = None
    t_video: float | None = None
    clip: str | None = None
    # Bandera mas cercana: da CONTEXTO y es una segunda referencia de tiempo. Se distingue si es
    # POSTERIOR (la carrera reacciono al incidente) o ANTERIOR (el incidente ocurrio con la bandera ya
    # activa, tipico de un relanzamiento de safety car), porque significan cosas distintas.
    bandera: str | None = None
    bandera_desfase_s: float | None = None

    def como_dict(self) -> dict:
        return asdict(self)

    def texto(self) -> str:
        coches = ", ".join(self.coches) if self.coches else "?"
        t = f"video t={self.t_video:.0f}s" if self.t_video is not None else "sin sincronizar"
        v = f"v{self.vuelta}" if self.vuelta else "v?"
        return f"{self.hora_local}  {v:4s} {t:16s}  {self.lugar or 'incidente':8s} coches {coches}"


def video() -> Path:
    for patron in ("*.mp4", "*.mkv", "*.mov", "*.avi"):
        ficheros = sorted(VIDEOS.glob(patron))
        if ficheros:
            return ficheros[0]
    raise SystemExit(f"no hay videos en {VIDEOS}")


def duracion_video(v: Path) -> float:
    """Duracion real del video en segundos, medida con ffmpeg."""
    salida = subprocess.run(["ffmpeg", "-i", str(v)], capture_output=True, text=True).stderr
    for linea in salida.splitlines():
        if "Duration:" in linea:
            h, m, s = linea.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def _segundos(hhmmss: str) -> float:
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return h * 3600 + m * 60 + s


def _coches(mensaje: str) -> list[str]:
    """Todos los coches del mensaje, no solo el primero.

    BUG CORREGIDO: la version anterior era `re.findall(r"\bCAR[S]?\s+(\d+)", ...)`, que en
    "CARS 1 (NOR), 10 (GAS) AND 43 (COL)" solo capturaba el 1: los otros dos van detras de una coma,
    sin repetir la palabra "car". Se daba por bueno un dato incompleto en un expediente forense.
    """
    texto = re.sub(r"\(\d{2}:\d{2}:\d{2}\)", " ", mensaje.upper())
    m = re.search(r"\bCARS?\s+(.+)", texto)
    if not m:
        return []
    # La lista de coches termina donde empieza la siguiente frase del mensaje.
    cola = re.split(
        r"\b(?:NOTED|UNDER|INVOLVING|WILL|REVIEWED|CAUSING|YELLOW|PENALTY|FAILING|SECOND|FOR|AND\s+FIA)\b",
        m.group(1),
    )[0]
    return sorted(set(re.findall(r"\b(\d{1,2})\b", cola)), key=int)


def _lugar(mensaje: str) -> str:
    m = re.search(r"\b(TURN\s+\d+|PIT\s+LANE|SECTOR\s+\d+)\b", mensaje.upper())
    return m.group(1).title() if m else ""


def calibracion_automatica(video: Path | None = None) -> dict:
    """Desfase medido por `sincronizar_automatico.py`, si existe para este video.

    Antes el desfase estaba ESCRITO en este fichero (`OFFSET_VIDEO = 2890,7`), medido a mano una vez, y
    solo valia para esa grabacion: cambiar de carrera obligaba a recalibrar a ojo. Ahora se lee de la
    sincronizacion automatica, que ademas mide la PENDIENTE: si el video no fuera tiempo real (grabado
    con fotogramas perdidos, o acelerado), la recta no tendria pendiente 1 y dividir por ella es lo que
    mantiene el corte en su sitio a lo largo de dos horas.
    """
    carpeta = RAIZ / "data" / "outputs" / "sincronizacion"
    candidatos = sorted(carpeta.glob("sincronizacion_*.json"))
    if video is not None:
        nombre = video.stem.replace(" ", "_")
        candidatos = [c for c in candidatos if nombre in c.name] or candidatos
    for ruta in candidatos:
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        ajuste = datos.get("ajuste") or {}
        # El campo se llama `offset` (desfase por mediana). Se acepta tambien `b` por los ficheros
        # escritos antes de cambiar el metodo de ajuste: el cortador se quedo leyendo `b` y dejo de
        # encontrar la sincronizacion automatica sin decir nada.
        desfase = ajuste.get("offset", ajuste.get("b"))
        if desfase is None:
            continue
        return {
            "offset_video": float(desfase),
            "pendiente": float(ajuste.get("pendiente", ajuste.get("a")) or 1.0),
            "origen": f"automatica ({ruta.name})",
            # Se devuelve el veredicto tal cual y decide quien lo lee: "FIABLE" y "ACEPTABLE CON
            # AVISO" no son lo mismo, y tratarlos igual seria justo el tipo de simplificacion que
            # convierte un aviso en un dato.
            "veredicto": str(datos.get("veredicto", "")),
            "incertidumbre": ajuste.get("dispersion"),
            "max_residuo": ajuste.get("max_residuo"),
        }
    return {
        "offset_video": OFFSET_VIDEO,
        "pendiente": 1.0,
        "origen": "manual (valor escrito en el codigo)",
        "veredicto": "",
        "incertidumbre": None,
        "max_residuo": None,
    }


def local_a_video(
    hora_local: str,
    offset_local: float = OFFSET_LOCAL,
    offset_video: float = OFFSET_VIDEO,
    pendiente: float = 1.0,
) -> float:
    """Hora local del incidente -> segundo del video.

    `sesion = local + OFFSET_LOCAL` y `sesion = pendiente * video + offset_video`, asi que
    `video = (local + OFFSET_LOCAL - offset_video) / pendiente`.
    """
    return (_segundos(hora_local) + offset_local - offset_video) / pendiente


def incidentes_de_mensajes(sesion) -> list[Incidente]:
    """Agrupa los mensajes por la HORA REAL del incidente (la de parentesis), no por la vuelta.

    Los mensajes del mismo incidente comparten esa hora exacta, asi que agrupar por ella une el
    "NOTED", el "UNDER INVESTIGATION" y la sancion final en UN caso.
    """
    rcm = getattr(sesion, "race_control_messages", None)
    if rcm is None or rcm.empty:
        return []

    patron = re.compile(r"incident|collision|noted|investigat|penalty|damage", re.I)
    grupos: dict[str, Incidente] = {}

    for _, fila in rcm.iterrows():
        mensaje = str(fila.get("Message") or "")
        if not patron.search(mensaje) or "PRACTICE START INFRINGEMENT" in mensaje.upper():
            continue
        m = re.search(r"\((\d{2}:\d{2}:\d{2})\)", mensaje)
        if not m:
            continue  # sin hora real no se puede situar el incidente en el video
        hora = m.group(1)
        coches = _coches(mensaje)
        clave = f"{hora.replace(':', '')}_{'_'.join(coches) or 'na'}"

        # OJO: pandas devuelve la vuelta como float (38.0), y un `str(x).isdigit()` la rechaza. Se
        # convierte por float, que ademas cubre el caso de NaN.
        vuelta = fila.get("Lap")
        try:
            vuelta = int(float(vuelta)) if vuelta is not None else None
        except (TypeError, ValueError):
            vuelta = None
        inc = grupos.setdefault(
            clave,
            Incidente(clave=clave, hora_local=hora, vuelta=vuelta, coches=coches, lugar=_lugar(mensaje)),
        )
        if inc.vuelta is None and vuelta is not None:
            inc.vuelta = vuelta
        inc.mensajes.append(mensaje)
        if re.search(r"NO FURTHER ACTION|PENALTY|REPRIMAND|REVIEWED|WILL BE INVESTIGATED", mensaje, re.I):
            inc.decision = mensaje
        if not inc.tipo:
            t = re.search(r"CAUSING A COLLISION|YELLOW FLAG INFRINGEMENT|FAILING TO FOLLOW", mensaje, re.I)
            inc.tipo = t.group(0).title() if t else ""
        if not inc.lugar:
            inc.lugar = _lugar(mensaje)

    return sorted(grupos.values(), key=lambda i: _segundos(i.hora_local))


def enlazar_banderas(incidentes: list[Incidente], banderas: list[dict], tolerancia_s: float = 120.0) -> None:
    """Asocia a cada incidente la bandera mas cercana en el tiempo.

    Cruza las DOS fuentes: el mensaje dice que hubo un incidente y cuando; la bandera dice que la
    carrera reacciono y con que. Un incidente con amarilla 5 s despues es una cosa; uno sin ninguna
    bandera es otra (y suele ser un toque leve). Ademas, el tiempo de la bandera viene de
    `track_status`, que es mas preciso, asi que sirve de contraste.
    """
    for inc in incidentes:
        t_sesion = _segundos(inc.hora_local) + OFFSET_LOCAL
        cercanas = [(abs(b["t_sesion"] - t_sesion), b) for b in banderas]
        if not cercanas:
            continue
        desfase, b = min(cercanas, key=lambda par: par[0])
        if desfase <= tolerancia_s:
            inc.bandera = b["estado"]
            inc.bandera_desfase_s = round(b["t_sesion"] - t_sesion, 1)


def ventanas_de_bandera(sesion) -> list[dict]:
    """Episodios de bandera/safety car, con su tiempo de SESION (exacto) y su segundo del video."""
    ts = getattr(sesion, "track_status", None)
    if ts is None or ts.empty:
        return []
    nombres = {"2": "bandera amarilla", "4": "safety car", "5": "bandera roja",
               "6": "virtual safety car", "7": "fin de VSC"}
    ventanas = []
    previo = None
    for _, fila in ts.iterrows():
        estado = str(int(fila["Status"]))
        if estado != previo and estado != "1":
            t_sesion = float(fila["Time"].total_seconds())
            t_video = t_sesion - OFFSET_VIDEO
            ventanas.append({
                "t_sesion": round(t_sesion, 1),
                "t_video": round(t_video, 1) if t_video >= 0 else None,
                "estado": nombres.get(estado, estado),
                # La sesion de datos empieza antes que la grabacion: hay banderas que NO estan en el
                # video. Un tiempo negativo en la lista parece un error de calculo y no lo es.
                "en_el_video": t_video >= 0,
            })
        previo = estado
    return ventanas


def cortar_replay(
    v: Path,
    t_incidente: float,
    destino: Path,
    sin_recodificar: bool = True,
    duracion_video: float | None = None,
) -> Path | None:
    """Corta la REPETICION del incidente, que es donde suele estar la evidencia visual.

    El directo casi nunca esta mirando donde ocurre el incidente. La repeticion llega un par de
    minutos despues, y es la unica parte del metraje que sirve para que el modelo de vision describa
    que paso.
    """
    return cortar(
        v, t_incidente + REPLAY_DESFASE_S, destino,
        antes=REPLAY_ANTES_S, despues=REPLAY_DESPUES_S,
        sin_recodificar=sin_recodificar, duracion_video=duracion_video,
    )


def fotogramas_clave(v: Path, desde: float = 0.0, hasta: float | None = None) -> list[float]:
    """Instantes (segundos) de los fotogramas clave del video.

    Un corte SIN recodificar solo puede empezar en un fotograma clave: si se pide otro instante,
    ffmpeg retrocede al clave anterior y el clip empieza antes de lo pedido. Saber donde estan
    permite avisar de cuanto se desvia el corte, que es lo que hace LosslessCut al enseñar los
    fotogramas clave en la linea de tiempo.
    """
    proceso = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-skip_frame", "nokey",
         "-show_entries", "frame=pkt_pts_time", "-of", "csv=p=0", str(v)],
        capture_output=True, text=True,
    )
    marcas: list[float] = []
    for linea in proceso.stdout.splitlines():
        try:
            t = float(linea.strip().split(",")[0])
        except ValueError:
            continue
        if t >= desde and (hasta is None or t <= hasta):
            marcas.append(t)
    return sorted(marcas)


def cortar(
    v: Path,
    t_centro: float,
    destino: Path,
    antes: float = ANTES_S,
    despues: float = DESPUES_S,
    sin_recodificar: bool = True,
    duracion_video: float | None = None,
) -> Path | None:
    """Extrae el clip.

    **Sin recodificar** (por defecto, como LosslessCut): copia los streams, es instantaneo y no pierde
    calidad, pero el inicio se ajusta al fotograma clave anterior. Se informa de la desviacion en vez
    de esconderla.

    **Recodificando**: el corte cae exactamente donde se pide, pero tarda y vuelve a comprimir.
    Para extraer FOTOGRAMAS da igual una u otra; para entregarle el clip a una persona o subirlo a
    LinkedIn, la copia es mejor.
    """
    dur = duracion_video or DURACION_VIDEO
    if t_centro < 0 or t_centro > dur - 5:
        # Un clip vacio es peor que un error: parece que funciono. Se avisa.
        print(f"    t={t_centro:.0f}s fuera del video (duracion {dur:.0f}s): no se corta")
        return None
    inicio = max(0.0, t_centro - antes)
    orden = ["ffmpeg", "-y", "-ss", f"{inicio:.2f}", "-i", str(v), "-t", f"{antes + despues:.2f}"]
    if sin_recodificar:
        orden += ["-c", "copy", "-avoid_negative_ts", "make_zero"]
        # Se avisa de cuanto se adelanta el corte por el ajuste al fotograma clave.
        claves = fotogramas_clave(v, max(0.0, inicio - 6), inicio + 1)
        if claves:
            desvio = inicio - claves[-1]
            if desvio > 0.1:
                print(f"    (sin recodificar: el corte empieza {desvio:.2f}s antes, en el fotograma clave)")
    else:
        orden += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-an"]
    orden += [str(destino), "-loglevel", "error"]

    proceso = subprocess.run(orden, capture_output=True, text=True)
    if proceso.returncode != 0 or not destino.exists() or destino.stat().st_size == 0:
        # Un fichero de 0 bytes parece un exito en un `ls`. Se comprueba el tamano, no solo el codigo.
        print(f"    ffmpeg fallo: {proceso.stderr.strip()[-160:]}")
        return None

    # El clip DEJA ESCRITO donde esta el incidente.
    #
    # Sin esto, el analisis busca el pico de movimiento en todo el clip y lo que gana es un corte de
    # camara: medido en el clip de los McLaren, 62,5 s de error frente a 2,7 s usando este dato. Quien
    # corta el clip SABE donde esta el incidente (lo corta alrededor); tirarlo es lo que hacia que la
    # ventana excluyera el incidente que el propio clip contenia.
    #
    # Se escribe en un fichero AL LADO y no en el nombre: el nombre lo lee gente y un sufijo raro
    # acaba borrado en el primer renombrado.
    inicio_efectivo = inicio
    if sin_recodificar:
        claves = fotogramas_clave(v, max(0.0, inicio - 6), inicio + 1)
        if claves:
            inicio_efectivo = claves[-1]  # el corte sin recodificar empieza en el fotograma clave
    datos = {
        "t_esperado": round(t_centro - inicio_efectivo, 2),
        "t_centro_sesion": round(t_centro, 2),
        "inicio_efectivo": round(inicio_efectivo, 2),
        "antes_pedido": antes,
        "despues_pedido": despues,
        "nota": "t_esperado es el instante del incidente DENTRO del clip; se lo pasa al analisis "
                "para que no busque el pico de movimiento a ciegas",
    }
    destino.with_suffix(".json").write_text(json.dumps(datos, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
    return destino


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--gp", default="Azerbaijan")
    parser.add_argument("--sesion", default="R")
    parser.add_argument("--listar", action="store_true")
    parser.add_argument("--cortar", type=int, default=0)
    parser.add_argument("--antes", type=float, default=ANTES_S)
    parser.add_argument("--despues", type=float, default=DESPUES_S)
    parser.add_argument("--recodificar", action="store_true",
                        help="recodificar para que el corte caiga exacto (por defecto se copia, como LosslessCut)")
    parser.add_argument("--con-replay", action="store_true",
                        help="cortar tambien la repeticion (+160 s), que es donde se ve el incidente")
    args = parser.parse_args()

    import fastf1

    v = video()
    dur = duracion_video(v)
    print(f"video: {v.name} | duracion {dur:.0f}s ({dur / 60:.1f} min)")
    sesion = fastf1.get_session(args.year, args.gp, args.sesion)
    sesion.load(laps=True, telemetry=False, weather=False, messages=True)
    print(f"sesion: {sesion.event['EventName']} {sesion.date}")
    if args.cortar and not args.recodificar:
        print("corte SIN recodificar (copia los streams, como LosslessCut): instantaneo y sin perdida")

    incidentes = incidentes_de_mensajes(sesion)
    banderas = ventanas_de_bandera(sesion)
    enlazar_banderas(incidentes, banderas)
    cal = calibracion_automatica(v)
    print(f"calibracion: {cal['origen']}")
    print(f"  sesion = {cal['pendiente']:.6f} * video + {cal['offset_video']:.1f}"
          + (f" | residuo maximo {cal['max_residuo']:.1f}s" if cal["max_residuo"] is not None else ""))
    if cal["incertidumbre"] is not None:
        print(f"  incertidumbre del corte: {cal['incertidumbre']:.1f}s")
    if cal["veredicto"].startswith("NO FIABLE"):
        print("  OJO: la sincronizacion automatica se marco NO FIABLE. Los cortes pueden estar "
              "desplazados; revisa antes de usarlos.")
    elif cal["veredicto"].startswith("ACEPTABLE"):
        print("  aviso: sincronizacion aceptable pero con incertidumbre. Sirve para clips largos; "
              "para un clip corto, amplia el margen.")
    if not cal["veredicto"]:
        print("  OJO: no hay sincronizacion automatica para este video. Se usa el valor medido a mano,")
        print("  que solo vale para la grabacion concreta con la que se midio.")

    for inc in incidentes:
        inc.t_video = local_a_video(
            inc.hora_local, offset_video=cal["offset_video"], pendiente=cal["pendiente"]
        )

    print(f"\n=== EPISODIOS DE BANDERA / SAFETY CAR ({len(banderas)}) ===")
    dentro = [b for b in banderas if b["en_el_video"]]
    fuera = len(banderas) - len(dentro)
    for b in dentro:
        print(f"  t_sesion={b['t_sesion']:8.1f}s -> video t={b['t_video']:7.1f}s   {b['estado']}")
    if fuera:
        print(f"  ({fuera} episodio(s) anteriores al inicio de la grabacion: no estan en el video)")

    print(f"\n=== INCIDENTES CON HORA REAL ({len(incidentes)}) ===")
    for inc in incidentes:
        print(f"  {inc.texto()}")
        if inc.tipo:
            print(f"      tipo: {inc.tipo}")
        if inc.bandera and inc.bandera_desfase_s is not None:
            d = inc.bandera_desfase_s
            if d >= 0:
                print(f"      bandera: {inc.bandera} {d:.0f}s despues (la carrera reacciono)")
            else:
                # Una bandera ANTERIOR es otra cosa: el incidente ocurrio con la bandera ya activa
                # (tipico en relanzamientos de safety car). Decirlo al reves seria confuso.
                print(f"      bandera: {inc.bandera} ya activa {abs(d):.0f}s antes")
        if inc.decision:
            print(f"      decision: {inc.decision[:110]}")

    if args.cortar:
        SALIDA.mkdir(parents=True, exist_ok=True)
        print(f"\n=== cortando los {args.cortar} primeros ===")
        for inc in incidentes[: args.cortar]:
            destino = SALIDA / f"{inc.clave}.mp4"
            ruta = cortar(v, inc.t_video or 0.0, destino, args.antes, args.despues,
                          sin_recodificar=not args.recodificar, duracion_video=dur)
            if ruta:
                inc.clip = str(ruta.relative_to(RAIZ))
                print(f"  {ruta.relative_to(RAIZ)}  {ruta.stat().st_size // 1024} KB   {inc.texto()}")
            if args.con_replay:
                destino_r = SALIDA / f"{inc.clave}_replay.mp4"
                ruta_r = cortar_replay(v, inc.t_video or 0.0, destino_r, sin_recodificar=not args.recodificar,
                                       duracion_video=dur)
                if ruta_r:
                    print(f"  {ruta_r.relative_to(RAIZ)}  {ruta_r.stat().st_size // 1024} KB   "
                          f"(repeticion, t={inc.t_video + REPLAY_DESFASE_S:.0f}s)")

    SALIDA.mkdir(parents=True, exist_ok=True)
    manifiesto = SALIDA / f"incidentes_{args.year}_{args.gp}.json"
    manifiesto.write_text(
        json.dumps(
            {
                "sesion": f"{args.year} {args.gp} {args.sesion}",
                "video": str(v),
                "calibracion": {"offset_video_s": OFFSET_VIDEO, "offset_local_s": OFFSET_LOCAL},
                "calibracion_nota": (
                    "El desfase video se mide leyendo el contador de vueltas en pantalla "
                    "(scripts/sincronizar_video.py); el de hora local, cruzando un safety car de "
                    "track_status con su hora. Error medido: ~15 s, de ahi el margen del corte."
                ),
                "banderas": banderas,
                "incidentes": [i.como_dict() for i in incidentes],
                "generado": datetime.now().isoformat(timespec="seconds"),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nmanifiesto: {manifiesto.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
