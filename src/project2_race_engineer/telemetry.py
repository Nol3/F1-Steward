"""Hito 2.1 - Capa de datos de telemetria (Proyecto 2: F1 Race Engineer).

Principio de diseno que gobierna TODO este modulo
-------------------------------------------------
**La telemetria cruda nunca entra en el contexto del LLM.** Una vuelta son ~700 muestras x 8
canales; una sesion completa, cientos de miles de filas. Meter eso en un prompt es caro, lento e
inutil: el LLM no necesita los datos, necesita las conclusiones.

Reparto de responsabilidades:

    pandas (aqui)  ->  calcula los agregados y dibuja el PNG
    el LLM         ->  recibe ~10 numeros y la RUTA del PNG, y explica que significan

Asi el calculo es deterministico, testeable sin red y sin LLM, y reproducible.

Nota sobre FastF1: no es una API oficial de la F1, scrapea el timing publico. La primera carga
descarga y tarda decenas de segundos; con la cache en disco, ~2 s (medido en el Hito 0.1:
10,4 s en frio frente a 1,8 s en caliente, 5,8x).
"""

from __future__ import annotations

import logging
import re
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # sin ventana: obligatorio para que funcione dentro de un agente/servidor
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.project2_race_engineer.config import CACHE_DIR, PLOTS_DIR, ROOT  # noqa: E402

# Ganancia de tiempo por vuelta debida al combustible quemado. Un F1 arranca con ~100 kg y gasta
# 1,5-2 kg por vuelta; a ~0,03 s/kg son ~0,05 s/vuelta de tiempo "regalado". Se usa para separar
# esa ganancia de la degradacion real del neumatico (ver `stint_degradation`).
FUEL_GAIN_S_PER_LAP = 0.05

import fastf1  # noqa: E402

# FastF1 es muy hablador en los niveles INFO/DEBUG y ensucia la salida del agente.
# OJO con los nombres: FastF1 crea sus loggers con `getChild(__name__)`, asi que el logger real de
# `fastf1/events.py` se llama **`fastf1.fastf1.events`**, no `fastf1.events`. Silenciar
# 'fastf1.events' no hace nada; la via correcta es la API publica `set_log_level`.
fastf1.set_log_level("WARNING")
for _logger in ("fastf1", "fastf1.fastf1", "fastf1.fastf1.core", "fastf1.fastf1.events"):
    logging.getLogger(_logger).setLevel(logging.WARNING)
warnings.filterwarnings("ignore", category=FutureWarning, module="fastf1")

_cache_enabled = False


# FastF1 "corrige" nombres de GP con coincidencia difusa y lo avisa por su propio log:
# "Correcting user input 'GP Inventado' to 'British Grand Prix'". Se captura ese mensaje en lugar
# de adivinar comparando cadenas de texto: comparar a mano daba FALSOS positivos ('Monza' no
# aparece en 'Italian Grand Prix', pero es el mismo GP y FastF1 no lo considera una correccion).
_GP_CORRECTIONS: dict[tuple[int, str, str], str] = {}


class _CorrectionCatcher(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.mensaje: str | None = None

    def emit(self, record: logging.LogRecord) -> None:
        texto = record.getMessage()
        if "Correcting user input" in texto:
            self.mensaje = texto


def _clave_sesion(year: int, gp: str, session_code: str) -> tuple[int, str, str]:
    return (year, gp.strip().lower(), session_code.strip().upper())


def aviso_de_gp(year: int, gp: str, session_code: str, session) -> str | None:
    """Aviso si FastF1 tuvo que CORREGIR el nombre del GP, es decir si el resultado puede no ser el
    que se pidio.

    Existe porque el mecanismo estaba a medias: `gp_correction()` capturaba la correccion y **nadie
    la leia**. El sistema detectaba que iba a analizar otra carrera y no se lo decia a nadie.

    Y no es hipotetico: medido con FastF1 real, `'Spa'` (que todo el mundo usa para el GP de BELGICA)
    se corrige a **'Spanish Grand Prix'**, y `'zzz'` a 'Italian Grand Prix'. Un nombre plausible
    puede resolver a una carrera **de otro pais**, con numeros que parecen correctos.

    La herramienta no puede distinguir una correccion acertada (`'Italy'` -> Italian GP) de una
    erronea (`'Spa'` -> Spanish GP). Por eso no la esconde: **la dice**, y quien decide es quien sabe
    que carrera queria.
    """
    correccion = gp_correction(year, gp, session_code)
    if not correccion:
        return None
    real = session.event["EventName"] if hasattr(session, "event") else "otro GP"
    return (
        f"OJO: se pidio el GP {gp!r} y se ha analizado {real!r} ({correccion}). "
        f"Comprueba que es la carrera que querias: el nombre no era exacto."
    )


def gp_correction(year: int, gp: str, session_code: str = "R") -> str | None:
    """Mensaje de FastF1 si sustituyo el GP pedido por otro. None si se cargo el correcto."""
    return _GP_CORRECTIONS.get(_clave_sesion(year, gp, session_code))


def enable_cache() -> Path:
    """Activa la cache en disco. Es la diferencia entre un agente usable y uno que tarda minutos."""
    global _cache_enabled
    if not _cache_enabled:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        fastf1.Cache.enable_cache(str(CACHE_DIR))
        _cache_enabled = True
    return CACHE_DIR


class SessionError(RuntimeError):
    """Error al cargar una sesion, con el motivo en lenguaje claro para el agente.

    Se distingue de un fallo de programacion a proposito: el agente debe poder contarle al usuario
    *por que* no hay datos ("ese GP no existe", "esa sesion no se disputo") en vez de un traceback.
    """


# Sesion ya cargada en este proceso. Cargar una sesion es lo mas caro de todo el flujo, y en una
# conversacion se repite ("compara a Norris y Verstappen... y ahora en el segundo sector").
#
# Se guarda tambien si la telemetria esta cargada. Sin ese dato, una consulta barata sin telemetria
# (resultados, pilotos) dejaba la sesion en cache y la siguiente comparacion de telemetria fallaba
# con `DataNotLoadedError`: la cache "envenenada" por la llamada anterior.
_SESSION_CACHE: dict[tuple[int, str, str], tuple[object, bool]] = {}
_SESSION_CACHE_MAX = 3  # las sesiones de FastF1 ocupan bastante RAM; no conviene acumularlas


def load_session(year: int, gp: str, session_code: str = "R", *, telemetry: bool = True):
    """Carga una sesion con cache en memoria y en disco.

    `session_code`: R (carrera), Q (clasificacion), FP1/FP2/FP3, S (sprint), SQ (sprint quali).
    """
    clave = (year, gp.strip().lower(), session_code.strip().upper())
    entrada = _SESSION_CACHE.get(clave)
    if entrada is not None:
        session, telemetria_cargada = entrada
        if telemetria_cargada or not telemetry:
            return session
        # Se pidio telemetria y la cacheada no la tiene: se completa (FastF1 la saca de la cache
        # en disco, asi que es rapido) en vez de devolver un objeto incompleto.
        session.load(telemetry=True, weather=False, messages=False)
        _SESSION_CACHE[clave] = (session, True)
        return session

    enable_cache()
    catcher = _CorrectionCatcher()
    # El logger real esta anidado bajo 'fastf1' (ver nota de arriba). Se engancha al padre para no
    # depender del nombre exacto del hijo, que cambia entre versiones.
    eventos_logger = logging.getLogger("fastf1")
    nivel_previo = eventos_logger.level
    eventos_logger.addHandler(catcher)
    eventos_logger.setLevel(logging.WARNING)  # el handler necesita ver el WARNING
    try:
        session = fastf1.get_session(year, gp, session_code)
    except Exception as exc:  # GP inexistente o codigo de sesion invalido
        raise SessionError(
            f"No encuentro la sesion '{session_code}' del GP '{gp}' de {year}. "
            f"Comprueba el nombre del GP y el codigo de sesion (R, Q, FP1-FP3, S, SQ). "
            f"Detalle: {type(exc).__name__}: {exc}"
        ) from exc
    finally:
        eventos_logger.removeHandler(catcher)
        eventos_logger.setLevel(nivel_previo)
    if catcher.mensaje:
        _GP_CORRECTIONS[_clave_sesion(year, gp, session_code)] = catcher.mensaje
    try:
        session.load(telemetry=telemetry, weather=False, messages=False)
    except Exception as exc:
        raise SessionError(
            f"La sesion {year} {gp} {session_code} existe pero no se pudo cargar "
            f"(suele ser falta de datos publicados o un fallo temporal del servidor de F1). "
            f"Detalle: {type(exc).__name__}: {exc}"
        ) from exc

    if len(_SESSION_CACHE) >= _SESSION_CACHE_MAX:
        _SESSION_CACHE.pop(next(iter(_SESSION_CACHE)))
    _SESSION_CACHE[clave] = (session, telemetry)
    return session


def driver_codes(session) -> list[str]:
    """Codigos de 3 letras de los pilotos de la sesion ('VER', 'HAM', ...).

    Ojo: `session.drivers` devuelve NUMEROS de coche ("16", "81"), no codigos. Usarlo directamente
    hacia que `list_drivers` devolviera numeros y que `resolve_driver` no encontrara nunca un
    codigo de 3 letras. Hay que pasar por `get_driver()["Abbreviation"]`.
    """
    codigos: list[str] = []
    for numero in session.drivers:
        try:
            info = session.get_driver(numero)
            codigo = str(info.get("Abbreviation") or "").strip()
        except Exception:
            continue
        if codigo:
            codigos.append(codigo)
    return codigos


def driver_aliases(session) -> dict[str, str]:
    """Mapa alias (en minusculas) -> codigo de 3 letras.

    Incluye el codigo, el nombre completo, el apellido y cada palabra del nombre, porque la gente
    escribe cualquiera de ellos ('VER', 'Verstappen', 'max').
    """
    alias: dict[str, str] = {}
    for code in driver_codes(session):
        alias[code.lower()] = code
        try:
            info = session.get_driver(code)
        except Exception:
            continue
        for campo in ("FullName", "LastName", "BroadcastName"):
            valor = str(info.get(campo, "") or "").strip()
            if not valor:
                continue
            alias[valor.lower()] = code
            for palabra in valor.lower().split():
                if len(palabra) > 2:
                    alias.setdefault(palabra, code)
    return alias


def find_driver_in_text(session, texto: str) -> str | None:
    """Piloto mencionado en un texto libre. None si no se menciona ninguno.

    Se usa en el nodo de estrategia: en "merece la pena que Verstappen pare?" hay que responder
    sobre VER aunque la conversacion viniera hablando de otro piloto.

    Los codigos de 3 letras se buscan **en mayusculas y tal cual**: compararlos en minusculas hacia
    que "quiero ver la telemetria" activara a VER (Verstappen). Los nombres, en cambio, se buscan
    sin distinguir mayusculas, porque ahi no hay ambiguedad.
    """
    # Codigos, respetando mayusculas y limites de palabra.
    for code in driver_codes(session):
        if re.search(rf"\b{re.escape(code)}\b", texto):
            return code

    # Nombres, del mas largo al mas corto: asi 'max verstappen' gana a 'max'.
    bajo = texto.lower()
    alias = driver_aliases(session)
    for nombre in sorted(alias, key=len, reverse=True):
        if len(nombre) > 3 and re.search(rf"\b{re.escape(nombre)}\b", bajo):
            return alias[nombre]
    return None


def resolve_driver(session, name: str) -> str:
    """Convierte lo que escriba el usuario ('Verstappen', 'max', 'VER') en el codigo de 3 letras.

    Los LLM alucinan nombres con facilidad y los usuarios escriben apellidos completos. En vez de
    fallar, se resuelve y, si no hay coincidencia clara, el error incluye las opciones validas
    para que el agente pueda corregirse en el siguiente intento.
    """
    import difflib

    disponibles = driver_codes(session)
    if not disponibles:
        raise SessionError("La sesion no tiene pilotos cargados.")

    texto = name.strip()
    candidatos = driver_aliases(session)

    if texto.upper() in disponibles:
        return texto.upper()
    if texto.lower() in candidatos:
        return candidatos[texto.lower()]

    parecidos = difflib.get_close_matches(texto.lower(), list(candidatos), n=3, cutoff=0.6)
    if parecidos:
        resueltos = sorted({candidatos[p] for p in parecidos})
        if len(resueltos) == 1:
            return resueltos[0]
        raise SessionError(
            f"'{name}' es ambiguo. Quiza te refieras a: {', '.join(resueltos)}. "
            f"Usa el codigo de 3 letras."
        )

    raise SessionError(
        f"No encuentro al piloto '{name}' en esta sesion. "
        f"Pilotos disponibles: {', '.join(disponibles)}."
    )


# --------------------------------------------------------------------------- #
# Agregados: lo unico que vera el LLM
# --------------------------------------------------------------------------- #

def aggregate_telemetry(tel: pd.DataFrame, driver: str, lap_number: int) -> dict:
    """Reduce una vuelta completa (~700 filas x 8 canales) a ~12 numeros."""
    brake = tel["Brake"].astype(bool)
    brake_events = int((brake & ~brake.shift(1, fill_value=False)).sum())
    return {
        "driver": driver,
        "lap_number": int(lap_number),
        "samples": int(len(tel)),
        "lap_distance_m": round(float(tel["Distance"].max()), 1),
        "max_speed_kph": round(float(tel["Speed"].max()), 1),
        "avg_speed_kph": round(float(tel["Speed"].mean()), 1),
        "avg_throttle_pct": round(float(tel["Throttle"].mean()), 1),
        "full_throttle_pct": round(float((tel["Throttle"] >= 99).mean() * 100), 1),
        "brake_events": brake_events,
        "braking_time_pct": round(float(brake.mean() * 100), 1),
        "drs_open_pct": round(float((tel["DRS"] > 0).mean() * 100), 1),
        "max_gear": int(tel["nGear"].max()),
    }


def segment_deltas(tel_a: pd.DataFrame, tel_b: pd.DataFrame, n_segments: int = 3) -> dict:
    """Diferencia de velocidad media y de acelerador por tercios de la vuelta.

    Se comparan por DISTANCIA, no por tiempo: dos vueltas no duran lo mismo, asi que indexar por
    tiempo compararia puntos distintos de la pista. Se interpola sobre una rejilla comun de
    distancia.
    """
    import numpy as np

    total = min(float(tel_a["Distance"].max()), float(tel_b["Distance"].max()))
    if total <= 0:
        return {}
    rejilla = np.linspace(0, total, n_segments * 100)
    a_speed = np.interp(rejilla, tel_a["Distance"], tel_a["Speed"])
    b_speed = np.interp(rejilla, tel_b["Distance"], tel_b["Speed"])
    a_thr = np.interp(rejilla, tel_a["Distance"], tel_a["Throttle"])
    b_thr = np.interp(rejilla, tel_b["Distance"], tel_b["Throttle"])

    salida: dict = {}
    tam = len(rejilla) // n_segments
    for i in range(n_segments):
        ini, fin = i * tam, (i + 1) * tam
        salida[f"segment_{i + 1}"] = {
            "distance_range_m": [round(float(rejilla[ini]), 0), round(float(rejilla[fin - 1]), 0)],
            "speed_delta_kph": round(float(a_speed[ini:fin].mean() - b_speed[ini:fin].mean()), 2),
            "throttle_delta_pct": round(float(a_thr[ini:fin].mean() - b_thr[ini:fin].mean()), 2),
        }
    return salida


def plot_lap_comparison(laps: dict[str, pd.DataFrame], title: str, out_path: Path) -> Path:
    """PNG comparativo: velocidad vs distancia + trazas de freno/acelerador."""
    fig, (ax_speed, ax_inputs) = plt.subplots(2, 1, figsize=(12, 8), sharex=True)

    for driver, tel in laps.items():
        ax_speed.plot(tel["Distance"], tel["Speed"], label=driver, linewidth=1.6)
        ax_inputs.plot(tel["Distance"], tel["Throttle"], linewidth=1.2, label=f"{driver} throttle")
        ax_inputs.plot(
            tel["Distance"],
            tel["Brake"].astype(int) * 100,
            linewidth=1.0,
            linestyle="--",
            label=f"{driver} brake",
        )

    ax_speed.set_ylabel("Speed (km/h)")
    ax_speed.set_title(title)
    ax_speed.legend(loc="lower right")
    ax_speed.grid(alpha=0.3)

    ax_inputs.set_xlabel("Lap distance (m)")
    ax_inputs.set_ylabel("Throttle % / Brake")
    ax_inputs.legend(loc="upper right", ncol=2, fontsize=8)
    ax_inputs.grid(alpha=0.3)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def safe_slug(text: str) -> str:
    """Nombre de fichero seguro a partir de texto libre (evita rutas raras o caracteres invalidos)."""
    limpio = "".join(c if c.isalnum() or c in "-_" else "_" for c in text.strip())
    return "_".join(filter(None, limpio.split("_"))) or "plot"


# --------------------------------------------------------------------------- #
# Las tres consultas de negocio (Hito 2.1)
# --------------------------------------------------------------------------- #

def compare_telemetry(
    year: int, gp: str, session_code: str, driver_1: str, driver_2: str
) -> dict:
    """Compara la vuelta rapida de dos pilotos y genera un PNG.

    Devuelve solo agregados + la ruta del PNG: nunca la telemetria cruda.
    """
    session = load_session(year, gp, session_code)
    code_1 = resolve_driver(session, driver_1)
    code_2 = resolve_driver(session, driver_2)

    laps: dict[str, pd.DataFrame] = {}
    resumenes: dict[str, dict] = {}
    for code in (code_1, code_2):
        try:
            fastest = session.laps.pick_drivers(code).pick_fastest()
        except Exception as exc:
            raise SessionError(f"{code} no tiene vueltas validas en esta sesion: {exc}") from exc
        if fastest is None or fastest.isnull().all():
            raise SessionError(f"{code} no tiene ninguna vuelta valida en esta sesion.")
        tel = fastest.get_telemetry()
        if tel is None or tel.empty:
            raise SessionError(f"No hay telemetria publicada para {code} en esta sesion.")
        laps[code] = tel
        resumen = aggregate_telemetry(tel, code, fastest["LapNumber"])
        resumen["lap_time_s"] = round(float(fastest["LapTime"].total_seconds()), 3)
        resumen["compound"] = str(fastest["Compound"])
        resumenes[code] = resumen

    nombre_evento = str(session.event["EventName"])
    # FastF1 sustituye un GP mal escrito por otro con coincidencia difusa, sin fallar. Si lo hizo,
    # se dice cual se cargo: sin este aviso el modelo responderia sobre una carrera que nadie pidio.
    aviso = aviso_de_gp(year, gp, session_code, session)

    # El PNG es el entregable visual: el LLM recibe su RUTA, no los datos.
    png = (PLOTS_DIR / safe_slug(f"compare_{year}_{gp}_{session_code}_{code_1}_vs_{code_2}")).with_suffix(".png")
    plot_lap_comparison(
        laps,
        f"{nombre_evento} {year} - {session_code} - fastest lap: {code_1} vs {code_2}",
        png,
    )

    delta = round(resumenes[code_2]["lap_time_s"] - resumenes[code_1]["lap_time_s"], 3)
    salida = {
        "event": nombre_evento,
        "year": year,
        "session": session_code,
        "laps": resumenes,
        "lap_time_delta_s": {f"{code_2}_minus_{code_1}": delta},
        "segment_deltas": segment_deltas(laps[code_1], laps[code_2]),
        "plot_path": str(png.relative_to(ROOT)),
        "note": (
            "segment_deltas: diferencia por tercios de vuelta comparando velocidad media y "
            "acelerador medio (positivo = el primer piloto va mas rapido o usa mas el acelerador). "
            "drs_open_pct puede ser 0 de forma legitima: la vuelta rapida suele hacerse en aire "
            "limpio y el DRS solo se activa con un coche a menos de 1 s. "
            "La telemetria cruda no se incluye: la grafica esta en plot_path."
        ),
    }
    # Si el nombre venia escrito de otra forma ('Verstapen', 'max', 'Hamilton'), se dice cual se
    # uso. Corregir en silencio esta bien; hacerlo sin decirlo, no: el usuario debe poder notar
    # que se hablo de otro piloto del que el creia.
    interpretados = {
        original: code
        for original, code in ((driver_1, code_1), (driver_2, code_2))
        if original.strip().upper() != code
    }
    if interpretados:
        salida["resolved_drivers"] = interpretados
    if aviso:
        salida["warning"] = aviso
    return salida


def stint_degradation(year: int, gp: str, driver: str, session_code: str = "R") -> dict:
    """Degradacion por vuelta agrupada por stint y compuesto.

    Se descartan las vueltas que no son representativas: entrada/salida de boxes y vueltas bajo
    coche de seguridad o bandera amarilla. Incluirlas dispararia la "degradacion" artificialmente
    y seria una conclusion falsa.
    """
    session = load_session(year, gp, session_code, telemetry=False)
    code = resolve_driver(session, driver)
    laps = session.laps.pick_drivers(code)

    if laps is None or laps.empty:
        raise SessionError(f"{code} no tiene vueltas registradas en esta sesion.")

    stints: dict[str, dict] = {}
    vueltas_descartadas = {"pit": 0, "track_status": 0, "sin_tiempo": 0}

    for stint_num, stint_laps in laps.groupby("Stint", dropna=True):
        valido = stint_laps[stint_laps["LapTime"].notna()].copy()
        if valido.empty:
            continue

        compound = str(valido["Compound"].iloc[0])

        # Vueltas de entrada/salida de boxes: no representan el ritmo del compuesto.
        # En FastF1 3.x las columnas son PitInTime/PitOutTime (marcas de tiempo), no booleanos.
        con_box = valido[valido["PitInTime"].notna() | valido["PitOutTime"].notna()]
        vueltas_descartadas["pit"] += len(con_box)
        valido = valido.drop(con_box.index)

        # Bajo SC/VSC/amarilla el ritmo no es comparable.
        if "TrackStatus" in valido.columns:
            con_bandera = valido[valido["TrackStatus"].astype(str) != "1"]
            vueltas_descartadas["track_status"] += len(con_bandera)
            valido = valido.drop(con_bandera.index)

        if len(valido) < 2:
            continue

        tiempos = valido["LapTime"].dt.total_seconds()
        numeros = valido["LapNumber"].astype(float)
        base = float(tiempos.iloc[:2].mean())  # las 2 primeras vueltas, para no depender de la primera
        deltas = [round(t - base, 3) for t in tiempos]

        # Pendiente por regresion lineal: MUCHO mas robusta que "media menos primera vuelta". Una
        # primera vuelta atipica (trafico, salida de boxes, bandera) envenenaba el resultado.
        pendiente = float(np.polyfit(numeros, tiempos, 1)[0]) if len(valido) >= 3 else None

        # Ojo con la interpretacion: la pendiente cruda NO es degradacion de neumatico. El coche se
        # aligera ~1,5-2 kg por vuelta y eso regala tiempo, asi que la pendiente puede salir
        # NEGATIVA (el piloto va mas rapido) aunque el neumatico se este degradando. Para aislar el
        # neumatico se suma la ganancia por combustible.
        degradacion_neta = (
            round(pendiente + FUEL_GAIN_S_PER_LAP, 3) if pendiente is not None else None
        )

        stints[f"stint_{int(stint_num)}"] = {
            "compound": compound,
            "laps": int(len(valido)),
            "lap_numbers": [int(n) for n in valido["LapNumber"]],
            "first_lap_s": round(float(tiempos.iloc[0]), 3),
            "reference_lap_s": round(base, 3),
            "mean_lap_s": round(float(tiempos.mean()), 3),
            "lap_time_slope_s_per_lap": round(pendiente, 3) if pendiente is not None else None,
            "tyre_degradation_s_per_lap": degradacion_neta,
            "delta_vs_reference_s": deltas,
        }

    if not stints:
        raise SessionError(
            f"No hay stints con vueltas validas para {code} en {year} {gp} {session_code} "
            f"(descartadas: {vueltas_descartadas})."
        )

    return {
        "event": str(session.event["EventName"]),
        "year": year,
        "session": session_code,
        "driver": code,
        "stints": stints,
        "discarded_laps": vueltas_descartadas,
        "warning": aviso_de_gp(year, gp, session_code, session),
        "note": (
            "lap_time_slope_s_per_lap es la pendiente cruda del ritmo (incluye combustible y "
            "evolucion de la pista). tyre_degradation_s_per_lap suma la ganancia por combustible "
            f"(+{FUEL_GAIN_S_PER_LAP} s/vuelta) para aproximar la degradacion del neumatico. "
            "Se excluyen vueltas de boxes y de coche de seguridad."
        ),
    }


def session_results(year: int, gp: str, session_code: str = "R", limit: int = 20) -> dict:
    """Clasificacion de la sesion, en dicts ligeros (nada de DataFrames)."""
    session = load_session(year, gp, session_code, telemetry=False)
    results = session.results
    if results is None or results.empty:
        raise SessionError(
            f"La sesion {year} {gp} {session_code} no tiene resultados publicados todavia."
        )

    columnas = [
        "Position",
        "Abbreviation",
        "FullName",
        "TeamName",
        "GridPosition",
        "Status",
        "Points",
        "Time",
    ]
    columnas = [c for c in columnas if c in results.columns]
    filas = results[columnas].head(limit).to_dict(orient="records")
    for fila in filas:  # Timedelta/NaT no son serializables en JSON, y 3.0 no es una posicion valida
        for clave, valor in list(fila.items()):
            if isinstance(valor, pd.Timedelta):
                # "0 days 01:14:40.727000" es ruido para el LLM: se deja "1:14:40.727".
                total = valor.total_seconds()
                horas, resto = divmod(int(total), 3600)
                minutos, segundos = divmod(resto, 60)
                fila[clave] = f"{horas}:{minutos:02d}:{segundos:02d}.{int((total % 1) * 1000):03d}"
            elif pd.isna(valor):
                fila[clave] = None
            elif clave in ("Position", "GridPosition") and isinstance(valor, float):
                fila[clave] = int(valor)
    return {
        "event": str(session.event["EventName"]),
        "year": year,
        "session": session_code,
        "total_classified": int(len(results)),
        "results": filas,
        "warning": aviso_de_gp(year, gp, session_code, session),
    }


def list_drivers(year: int, gp: str, session_code: str = "R") -> dict:
    """Pilotos disponibles (util para que el agente corrija un nombre mal escrito)."""
    session = load_session(year, gp, session_code, telemetry=False)
    pilotos = []
    for code in driver_codes(session):
        try:
            info = session.get_driver(code)
            pilotos.append(
                {
                    "code": code,
                    "full_name": str(info.get("FullName", "")),
                    "team": str(info.get("TeamName", "")),
                }
            )
        except Exception:
            pilotos.append({"code": code, "full_name": "", "team": ""})
    return {
        "year": year,
        "gp": gp,
        "session": session_code,
        "event": str(session.event["EventName"]),
        "drivers": pilotos,
        # Los cuatro tools tienen que avisar igual: si uno lo hace y los otros no, el modelo
        # respondera sobre la carrera equivocada segun cual haya llamado.
        "warning": aviso_de_gp(year, gp, session_code, session),
    }
