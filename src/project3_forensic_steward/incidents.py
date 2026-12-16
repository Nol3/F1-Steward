"""Detector de incidentes candidatos desde los datos de posicion (Hito 3.1, Fase 2).

Que hace y que NO hace
----------------------
Encuentra **momentos que merecen mirarse**: dos coches muy proximos, un coche fuera de la
trayectoria habitual. Es el paso que **invierte el flujo**: en vez de esperar a que alguien pregunte
por un incidente, el sistema los busca. Todo determinista, sin LLM, coste $0.

Y no hace algo que es tentador prometer: **no confirma un contacto**. Medido antes de escribirlo:

  - Las coordenadas de FastF1 estan en **decimetros** (escala medida 9,94). Sin dividir por 10,
    cualquier distancia sale **diez veces mayor**.
  - La resolucion efectiva es de **11,8 m entre muestras** (p90 26,3 m) a velocidad de carrera. Un
    coche mide 5,6 m, asi que **un contacto no es detectable de forma fiable** con estos datos.
  - El **8,9 %** de las muestras estan en (0,0) (sin posicion). Sin filtrarlas, TODAS las parejas de
    coches dan "contacto a 0,00 m" en el mismo instante: fue el primer resultado del spike, y era
    falso.

Por eso cada candidato lleva un campo `no_confirmable` diciendo que no se puede afirmar. Un detector
que no declara la resolucion de sus datos convierte ruido en acusaciones.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# --- Constantes MEDIDAS, no supuestas (ver scripts/spike_3_1_posiciones.py) ---
ESCALA = 10.0            # decimetros -> metros (medido 9,94 sobre una vuelta lanzada de Monza)
RESOLUCION_M = 11.8      # separacion mediana entre muestras de posicion, en metros
RESOLUCION_P90_M = 26.3  # percentil 90: el peor caso habitual
LARGO_COCHE_M = 5.6
# Un acercamiento por debajo de esto es "muy proximo". No es un contacto: es lo mas cerca que estos
# datos permiten afirmar con sentido.
UMBRAL_PROXIMIDAD_M = 25.0
# Sin posicion valida. FastF1 marca estas muestras como "OnTrack", asi que hay que filtrarlas por
# coordenada, no por estado.
SIN_POSICION_M = 1.0
# Dos coches NO pueden estar en el mismo punto exacto. Cuando la posicion de un piloto falta, el canal
# de posiciones REPITE la de otro coche: medido, los pilotos 14 y 31 compartian (-1289, 296) en el
# mismo instante. Sin descartarlo, el detector daba "contactos" de 0,00 m durante 33 minutos.
EPSILON_DUPLICADO_M = 0.05


@dataclass
class Candidato:
    """Un momento que merece mirarse, con lo que se puede y lo que NO se puede afirmar."""

    tipo: str
    t: float
    pilotos: list[str]
    detalle: str
    vuelta: int | None = None
    distancia_m: float | None = None
    desviacion_m: float | None = None
    confianza: str = "media"
    no_confirmable: str = ""
    datos: dict = field(default_factory=dict)

    def como_dict(self) -> dict:
        return {
            "tipo": self.tipo,
            "t": round(self.t, 3),
            "vuelta": self.vuelta,
            "pilotos": self.pilotos,
            "detalle": self.detalle,
            "distancia_m": round(self.distancia_m, 2) if self.distancia_m is not None else None,
            "desviacion_m": round(self.desviacion_m, 2) if self.desviacion_m is not None else None,
            "confianza": self.confianza,
            "no_confirmable": self.no_confirmable,
            "datos": self.datos,
        }

    def texto(self) -> str:
        donde = f"vuelta {self.vuelta}, " if self.vuelta else ""
        return f"[{self.tipo}] {donde}t={self.t:.1f}s · {', '.join(self.pilotos)} · {self.detalle}"


AVISO_RESOLUCION = (
    f"Con {RESOLUCION_M:.1f} m entre muestras de posicion (p90 {RESOLUCION_P90_M:.1f} m) y un coche de "
    f"{LARGO_COCHE_M} m, NO se puede confirmar ni descartar un contacto: solo que los coches estaban "
    f"muy proximos."
)


# --------------------------------------------------------------------------------------------
# Limpieza y escala
# --------------------------------------------------------------------------------------------

def posiciones(sesion) -> dict[str, dict[str, np.ndarray]]:
    """Posiciones de cada piloto en METROS y sin las muestras invalidas.

    Dos trampas que se resuelven aqui y no en cada llamante:
      1. las coordenadas vienen en decimetros -> se dividen por 10;
      2. las muestras sin posicion vienen como (0,0) marcadas como "OnTrack" -> se descartan.
    """
    salida: dict[str, dict[str, np.ndarray]] = {}
    for piloto, d in (getattr(sesion, "pos_data", None) or {}).items():
        if d is None or d.empty or "X" not in d or "Y" not in d or "SessionTime" not in d:
            continue
        x = d["X"].to_numpy(dtype=float) / ESCALA
        y = d["Y"].to_numpy(dtype=float) / ESCALA
        t = d["SessionTime"].dt.total_seconds().to_numpy(dtype=float)
        valido = (np.abs(x) > SIN_POSICION_M) | (np.abs(y) > SIN_POSICION_M)
        valido &= np.isfinite(x) & np.isfinite(y) & np.isfinite(t)
        if valido.sum() < 10:
            continue
        salida[str(piloto)] = {
            "t": t[valido], "x": x[valido], "y": y[valido],
            # FRESCURA. Cuando al canal le falta el dato, REPITE la ultima posicion: medido en el
            # sprint de Singapur 2026, entre el 58 % y el 92 % de las muestras de cada coche estan
            # congeladas (mediana 59,5 %; en Azerbaiyan, 30,8 %). Una distancia calculada entre dos
            # posiciones repetidas no dice donde estan los coches, dice donde ESTABAN.
            #
            # Con este array, `proximidad` puede exigir que el episodio se haya medido con posiciones
            # que de verdad cambiaron, en vez de dar por buena una cercania entre datos viejos.
            "fresco": _frescura(x[valido], y[valido]),
        }
    return salida


def _frescura(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """True donde la posicion CAMBIO respecto a la muestra anterior (no es un dato repetido).

    La primera muestra se marca fresca: no hay anterior con la que compararla, y descartarla dejaria
    al coche sin ninguna muestra valida al principio de la sesion.
    """
    if x.size == 0:
        return np.zeros(0, dtype=bool)
    paso = np.hypot(np.diff(x), np.diff(y))
    fresco = np.r_[True, paso > PASO_CONGELADO_M]
    return fresco


def frescura_de_la_sesion(pos: dict[str, dict[str, np.ndarray]]) -> dict:
    """Resumen de calidad de los datos de posicion de la sesion.

    Existe porque **el detector no puede ser mejor que el dato que lee**. Medido en el sprint de
    Singapur 2026: 59,5 % de mediana de muestras congeladas, y el detector producia 402 candidatos
    para 6 incidentes reales. Publicar la calidad junto al resultado evita que ese ruido se lea como
    hallazgos.
    """
    por_coche = {}
    for piloto, d in pos.items():
        fresco = d.get("fresco")
        if fresco is None or fresco.size == 0:
            continue
        por_coche[piloto] = round(float(100 * (1 - fresco.mean())), 1)
    if not por_coche:
        return {"congelado_pct_mediana": None, "por_coche": {}}
    valores = list(por_coche.values())
    return {
        "congelado_pct_mediana": round(float(np.median(valores)), 1),
        "congelado_pct_min": min(valores),
        "congelado_pct_max": max(valores),
        "por_coche": por_coche,
    }


# --------------------------------------------------------------------------------------------
# Trayectoria normal de la pista (sin mapa del circuito)
# --------------------------------------------------------------------------------------------

def linea_normal(sesion, max_vueltas: int = 24, tramo_m: float = 10.0) -> dict:
    """Trayectoria habitual de la pista, deducida de las vueltas lanzadas.

    No hace falta mapa del circuito: la linea normal **son los propios coches**. Se toma la mediana
    de la posicion en cada tramo de 10 m de vuelta. Desviarse mucho de ella es, por definicion, salir
    de lo habitual — que es lo que se busca.

    `get_telemetry()` es CARO en FastF1, y aqui estaba el cuello de botella del detector: la primera
    version pedia `max_vueltas * 20` vueltas (800) y tardaba **148 s** en total. Se muestrean
    `max_vueltas` vueltas repartidas por la carrera, que para una mediana es de sobra.
    """
    vueltas = sesion.laps
    # Se descartan las de boxes y las anormalmente lentas (salida, safety car): no describen la
    # linea de carrera y ensuciarian la mediana.
    try:
        vueltas = vueltas.pick_wo_box()
    except Exception:  # noqa: BLE001 - si la version de FastF1 no lo soporta, se sigue con todas
        pass
    try:
        if len(vueltas) > 3:
            tiempos = vueltas["LapTime"].dt.total_seconds()
            limite = float(tiempos.median()) * 1.15
            vueltas = vueltas[tiempos <= limite]
    except (KeyError, AttributeError, TypeError):
        # Una sesion sin tiempos de vuelta sigue sirviendo para la linea normal: no se filtra.
        pass

    puntos_x: list[float] = []
    puntos_y: list[float] = []
    puntos_d: list[float] = []
    n = min(max_vueltas, len(vueltas))
    indices = np.linspace(0, len(vueltas) - 1, n).astype(int) if n else []
    for i in indices:
        vuelta = vueltas.iloc[int(i)]
        # Se vuelve a comprobar por si el muestreo no pudo filtrarlas antes.
        if pd.notna(vuelta.get("PitInTime")) or pd.notna(vuelta.get("PitOutTime")):
            continue
        try:
            tel = vuelta.get_telemetry()
        except Exception:  # noqa: BLE001 - una vuelta sin telemetria no debe cortar el analisis
            continue
        if tel is None or tel.empty or "Distance" not in tel:
            continue
        x = tel["X"].to_numpy(dtype=float) / ESCALA
        y = tel["Y"].to_numpy(dtype=float) / ESCALA
        dist = tel["Distance"].to_numpy(dtype=float)
        m = np.isfinite(x) & np.isfinite(y) & np.isfinite(dist)
        puntos_x.extend(x[m].tolist())
        puntos_y.extend(y[m].tolist())
        puntos_d.extend(dist[m].tolist())

    if not puntos_x:
        return {"x": np.array([]), "y": np.array([]), "d": np.array([]), "largo": 0.0}

    x = np.array(puntos_x)
    y = np.array(puntos_y)
    d = np.array(puntos_d)
    largo = float(d.max())
    n = int(largo / tramo_m) + 1
    idx = np.clip((d / tramo_m).astype(int), 0, n - 1)
    lx = np.full(n, np.nan)
    ly = np.full(n, np.nan)
    ld = np.arange(n) * tramo_m
    for t in range(n):
        sel = idx == t
        if sel.sum() >= 5:
            lx[t] = np.median(x[sel])
            ly[t] = np.median(y[sel])
    ok = np.isfinite(lx)
    linea = {"x": lx[ok], "y": ly[ok], "d": ld[ok], "largo": largo}
    # El umbral se calibra aqui, que es donde estan los puntos crudos: percentil 99 de la desviacion
    # de la conduccion normal respecto a su propia linea mediana.
    if linea["x"].size >= 10:
        muestra = slice(None, None, max(1, len(x) // 20000))  # submuestra: sobra para un percentil
        desv = desviacion_a_la_linea(x[muestra], y[muestra], linea)
        desv = desv[np.isfinite(desv)]
        if desv.size:
            linea["dispersion_m"] = float(np.median(desv))
            linea["umbral_m"] = float(np.percentile(desv, 99))
    return linea


def desviacion_a_la_linea(x: np.ndarray, y: np.ndarray, linea: dict) -> np.ndarray:
    """Distancia (m) de cada punto a la trayectoria normal.

    Busqueda del vecino mas cercano por fuerza bruta en bloques: con ~580 puntos de linea y decenas de
    miles de muestras son decenas de millones de operaciones, que numpy hace en una fraccion de
    segundo. Un KD-tree seria mas rapido y anadiria una dependencia que no hace falta.
    """
    lx, ly = linea["x"], linea["y"]
    if lx.size == 0:
        return np.full(x.shape, np.nan)
    salida = np.empty(x.shape, dtype=float)
    bloque = 4096
    for i in range(0, len(x), bloque):
        xb = x[i : i + bloque, None]
        yb = y[i : i + bloque, None]
        dist = np.hypot(xb - lx[None, :], yb - ly[None, :])
        salida[i : i + bloque] = dist.min(axis=1)
    return salida


def umbral_desviacion(linea: dict, minimo_m: float = 12.0) -> float:
    """Umbral de "fuera de lo habitual", calibrado con la dispersion REAL de los coches.

    La primera version medía el paso a lo largo de la propia linea (50 m por construccion, al
    comparar tramos separados 5 posiciones) y devolvia **124 m**: un umbral tan alto que no detectaba
    nada. Lo que hay que medir es cuanto se apartan los coches de la linea, y eso lo calcula
    `linea_normal`, que tiene los puntos crudos.

    Criterio: se marca como inusual lo que supera el **percentil 99** de la desviacion normal. No es
    un numero elegido a ojo, sale de la distribucion de los propios datos.
    """
    umbral = linea.get("umbral_m")
    if umbral is None or not np.isfinite(umbral):
        return minimo_m
    return float(max(minimo_m, umbral))


# --------------------------------------------------------------------------------------------
# Detectores
# --------------------------------------------------------------------------------------------

# Dos coches no pueden ir a menos de un metro durante mas de un minuto: en carrera, ir rueda con
# rueda dura segundos, no minutos. Y a 11,8 m entre muestras, una distancia de decimas de metro no es
# medible. Cuando aparecen las dos cosas juntas, el origen de datos esta repitiendo la posicion de un
# coche para los dos: se midio un caso de 1.893 s a 0,1 m.
MAX_DURACION_PROXIMIDAD_S = 60.0
DISTANCIA_SOSPECHOSA_M = 2.0
# Si el desfase entre los dos coches se mueve menos que esto, van por la MISMA trayectoria: dato
# duplicado. Un adelantamiento real cambia el desfase continuamente.
VARIACION_DESFASE_MINIMA_M = 0.5
# Durante cuanto tiempo hay que mantener el desfase constante para concluir que es el mismo dato.
DURACION_MINIMA_DESFASE_S = 5.0
# Posiciones congeladas: cuando al canal le falta el dato, REPITE la ultima posicion conocida. Se
# midio un caso de 1.812 s con velocidad implicita de 0 km/h en los dos coches. Es el artefacto mas
# frecuente y el que mas falsos positivos generaba.
VELOCIDAD_CONGELADA_MS = 1.4  # 5 km/h
# Cuanto tiene que moverse una posicion entre muestras para contar como dato NUEVO. El canal, cuando no
# tiene el dato, repite el anterior: medido en el sprint de Singapur 2026, entre el 58 % y el 92 % de
# las muestras de cada coche son repeticiones (mediana 59,5 %). A 11,8 m entre muestras reales, un
# movimiento de menos de 10 cm es una repeticion, no un coche parado.
PASO_CONGELADO_M = 0.1
# Segundos minimos de datos FRESCOS DE LOS DOS COCHES para poder afirmar una cercania.
#
# Se pide una DURACION y no una FRACCION del episodio, y la diferencia importa: con el 59,5 % de
# muestras congeladas por coche, la probabilidad de que los DOS tengan dato fresco en el mismo instante
# es ~16 %, asi que exigir "el 50 % del episodio con dato fresco" no lo cumple casi ningun episodio
# real y **borra los incidentes verdaderos junto con el ruido** (medido: recall 2/6 -> 0/6).
# Lo que se necesita no es que el episodio entero sea fresco, sino tener suficientes instantes frescos
# para MEDIR la distancia. Se mide solo con esos.
FRESCURA_MINIMA_S = 1.0
# Cuanto puede tener una posicion para seguir contando como "actual". Las muestras llegan cada ~0,1 s;
# con la mediana de congelado del 59,5 %, entre dato y dato fresco pasan ~0,25 s. Un segundo es holgado
# para el muestreo y sigue descartando los tramos de posicion repetida.
EDAD_MAXIMA_S = 1.0


def _motivo_artefacto(
    dx: np.ndarray,
    dy: np.ndarray,
    dmed: float,
    duracion: float,
    velocidad_menor_ms: float | None = None,
) -> str | None:
    """Devuelve el motivo por el que un acercamiento es un artefacto de datos, o None si es real.

    LA FIRMA DEL DATO DUPLICADO ES LA TRAYECTORIA, NO LA DISTANCIA. Cuando al canal de posiciones le
    falta la posicion de un coche, repite la de otro con un desfase pequeno y **constante**. Medido:
    los pilotos 1 y 77 aparecian a 2,2 m de media durante 1.812 s (media hora). Ningun par de coches
    mantiene su separacion con precision de decimetros durante media hora.

    La primera version de esta funcion comprobaba las trayectorias identicas DENTRO del caso
    "distancia menor de 2 m", asi que un desfase de 2,2 m se colaba entero. El desfase constante es
    sospechoso en si mismo, sea de 2 m o de 20.
    """
    if dmed < EPSILON_DUPLICADO_M:
        return "coordenadas identicas: posicion duplicada en el origen de datos"

    # 1) POSICIONES CONGELADAS. El artefacto mas frecuente: sin dato, el canal repite la ultima
    #    posicion conocida y los dos coches aparecen quietos y pegados durante minutos.
    if velocidad_menor_ms is not None and duracion > DURACION_MINIMA_DESFASE_S:
        if velocidad_menor_ms < VELOCIDAD_CONGELADA_MS:
            return (
                f"posiciones congeladas durante {duracion:.0f} s (velocidad implicita "
                f"{velocidad_menor_ms * 3.6:.1f} km/h): el canal repite la ultima posicion conocida"
            )

    # 2) Misma trayectoria con desfase constante. Se usa el RANGO INTERCUARTILICO y no el rango total:
    #    medido, un caso congelado tenia ptp de 45 m (unos pocos saltos reales lo inflan) pero un IQR
    #    de 0,00 m. El rango total no distingue "constante con saltos" de "variable".
    variacion = float(max(np.percentile(dx, 75) - np.percentile(dx, 25),
                          np.percentile(dy, 75) - np.percentile(dy, 25)))
    if variacion < VARIACION_DESFASE_MINIMA_M and duracion > DURACION_MINIMA_DESFASE_S:
        return (
            f"trayectorias identicas durante {duracion:.0f} s (desfase constante de {dmed:.1f} m, "
            f"rango intercuartilico {variacion:.2f} m): el origen de datos repite la posicion de un "
            f"coche para los dos"
        )

    # 2) Separacion imposible de mantener: dos coches no van a menos de 2 m durante mas de unos
    #    segundos, y a 11,8 m entre muestras una distancia de decimetros tampoco es medible.
    if dmed < DISTANCIA_SOSPECHOSA_M:
        sostenido = float(np.sum(np.hypot(dx, dy) < DISTANCIA_SOSPECHOSA_M)) * 0.1
        if sostenido > 3.0:
            return (
                f"{sostenido:.1f} s seguidos a menos de {DISTANCIA_SOSPECHOSA_M:.0f} m de media "
                f"({dmed:.2f} m): imposible en carrera, y por debajo de la resolucion de "
                f"{RESOLUCION_M:.1f} m"
            )
    return None


def _edad_desde_fresco(rejilla: np.ndarray, t: np.ndarray, fresco: np.ndarray | None) -> np.ndarray:
    """Segundos transcurridos desde el ultimo dato FRESCO, en cada instante de la rejilla.

    Es una magnitud continua, asi que se puede interpolar; el booleano de frescura no. Un `inf` en la
    rejilla significa que ese coche aun no habia dado ninguna posicion valida.
    """
    if fresco is None or fresco.size != t.size or not fresco.any():
        return np.full(rejilla.shape, np.inf)
    # Tiempo del ultimo dato fresco hasta cada muestra: acumular el maximo de (t donde fresco, -inf).
    ultimo = np.maximum.accumulate(np.where(fresco, t, -np.inf))
    edad = np.where(np.isfinite(ultimo), t - ultimo, np.inf)
    return np.interp(rejilla, t, edad)


def proximidad(
    pos: dict[str, dict[str, np.ndarray]],
    umbral_m: float = UMBRAL_PROXIMIDAD_M,
    paso_s: float = 0.1,
    t_max: float | None = None,
    descartes: list[dict] | None = None,
    distancia_maxima_m: float = RESOLUCION_M,
) -> list[Candidato]:
    """Momentos en que dos coches estan a menos de `umbral_m`.

    Se agrupan los instantes contiguos para no devolver mil candidatos del mismo episodio: un
    adelantamiento dura segundos, no una muestra.
    """
    pilotos = sorted(pos)
    candidatos: list[Candidato] = []
    # Parametro de SALIDA: los descartes se informan en vez de esconderse.
    descartes = descartes if descartes is not None else []
    for i, a in enumerate(pilotos):
        ta, xa, ya = pos[a]["t"], pos[a]["x"], pos[a]["y"]
        for b in pilotos[i + 1 :]:
            tb, xb, yb = pos[b]["t"], pos[b]["x"], pos[b]["y"]
            t_ini = max(ta.min(), tb.min())
            t_fin = min(ta.max(), tb.max())
            if t_max:
                t_fin = min(t_fin, t_ini + t_max)
            if t_fin <= t_ini:
                continue
            rejilla = np.arange(t_ini, t_fin, paso_s)
            if rejilla.size < 3:
                continue
            # Se guardan las interpolaciones: hacen falta para medir el DESFASE entre los dos coches,
            # que es lo que distingue un adelantamiento real de un dato duplicado.
            xa_i = np.interp(rejilla, ta, xa)
            ya_i = np.interp(rejilla, ta, ya)
            xb_i = np.interp(rejilla, tb, xb)
            yb_i = np.interp(rejilla, tb, yb)
            # FRESCURA en la rejilla. Se interpola la EDAD (segundos desde el ultimo dato que de verdad
            # cambio), no el booleano: interpolar True/False no significa nada.
            fa_i = _edad_desde_fresco(rejilla, ta, pos[a].get("fresco"))
            fb_i = _edad_desde_fresco(rejilla, tb, pos[b].get("fresco"))
            dist = np.hypot(xa_i - xb_i, ya_i - yb_i)
            cerca = dist < umbral_m
            if not cerca.any():
                continue
            # Agrupar instantes contiguos en episodios.
            inicios = np.flatnonzero(cerca & ~np.r_[False, cerca[:-1]])
            for ini in inicios:
                fin = ini
                while fin + 1 < len(cerca) and cerca[fin + 1]:
                    fin += 1
                if fin - ini < 3:  # menos de 0,3 s: roce de interpolacion, no un episodio
                    continue
                tramo = dist[ini : fin + 1]
                duracion = (fin - ini) * paso_s
                # LA DISTANCIA QUE SE REPORTA ES LA MEDIANA, no el minimo.
                # Medido: a 11,8 m entre muestras, el minimo lo fabrica la interpolacion al cruzarse
                # las trayectorias (daba 0,06 m entre dos coches que iban a 6 m de media). El minimo
                # NO es una medida de nada a esta resolucion; la mediana del episodio si.
                dmed = float(np.median(tramo))
                dmin = float(tramo.min())
                # Velocidad implicita del mas lento: si es ~0, las posiciones estan congeladas.
                vel_a = np.hypot(np.diff(xa_i[ini : fin + 1]), np.diff(ya_i[ini : fin + 1])) / paso_s
                vel_b = np.hypot(np.diff(xb_i[ini : fin + 1]), np.diff(yb_i[ini : fin + 1])) / paso_s
                vel_menor = float(min(np.median(vel_a), np.median(vel_b))) if vel_a.size else None
                motivo = _motivo_artefacto(
                    xa_i[ini : fin + 1] - xb_i[ini : fin + 1],
                    ya_i[ini : fin + 1] - yb_i[ini : fin + 1],
                    dmed,
                    duracion,
                    vel_menor,
                )
                if motivo:
                    descartes.append(
                        {"t": round(float(rejilla[ini]), 1), "pilotos": [a, b],
                         "duracion_s": round(duracion, 1), "distancia_mediana_m": round(dmed, 2),
                         "motivo": motivo}
                    )
                    continue
                # FRESCURA. Va DESPUES del chequeo de artefactos a proposito: aquel nombra el motivo
                # especifico ("posiciones congeladas durante N s") y solo actua en episodios largos
                # (>5 s). Este caza lo que se le escapa: episodios CORTOS cuya distancia se calculo
                # entre dos posiciones repetidas.
                #
                # La distancia que se reporta se recalcula SOLO con los instantes en que los dos coches
                # tienen dato fresco. Medir donde el dato es real es mas honesto que promediar todo y
                # avisar despues.
                fresco_ep = ((fa_i[ini : fin + 1] <= EDAD_MAXIMA_S)
                             & (fb_i[ini : fin + 1] <= EDAD_MAXIMA_S))
                segundos_frescos = float(fresco_ep.sum()) * paso_s
                if segundos_frescos < FRESCURA_MINIMA_S:
                    descartes.append(
                        {"t": round(float(rejilla[ini]), 1), "pilotos": [a, b],
                         "duracion_s": round(duracion, 1), "distancia_mediana_m": round(dmed, 2),
                         "motivo": (f"solo {segundos_frescos:.1f} s del episodio tienen posicion "
                                    f"fresca de los DOS coches (minimo {FRESCURA_MINIMA_S:.1f} s): "
                                    f"la distancia no se puede afirmar, se calculo entre datos "
                                    f"repetidos")}
                    )
                    continue
                dmed = float(np.median(tramo[fresco_ep]))
                dmin = float(tramo[fresco_ep].min())
                if dmed > distancia_maxima_m:
                    # El episodio se detecta con un umbral amplio (para no perder el instante), pero
                    # solo se REPORTA si de verdad van cerca. Con umbral 25 m salian 2.292 episodios y
                    # ninguno era revisable.
                    continue
                t_ini_ep = float(rejilla[ini])
                candidatos.append(
                    Candidato(
                        tipo="proximidad",
                        t=t_ini_ep,
                        pilotos=[a, b],
                        detalle=(
                            f"a {dmed:.1f} m de media durante {duracion:.1f} s"
                            + (f" (minimo {dmin:.1f} m, no fiable por debajo de la resolucion)"
                               if dmin < RESOLUCION_M else "")
                        ),
                        distancia_m=dmed,
                        confianza="alta" if dmed < LARGO_COCHE_M else "media",
                        no_confirmable=AVISO_RESOLUCION,
                        datos={
                            "duracion_s": round(duracion, 2),
                            "distancia_minima_m": round(dmin, 2),
                            "umbral_m": umbral_m,
                        },
                    )
                )
    candidatos.sort(key=lambda c: c.t)
    return candidatos


def salidas_de_pista(
    sesion,
    pos: dict[str, dict[str, np.ndarray]],
    linea: dict,
    umbral_m: float | None = None,
    minimo_s: float = 0.5,
) -> list[Candidato]:
    """Episodios en que un coche se aparta de la trayectoria habitual.

    `minimo_s` evita señalar picos de una sola muestra: con 11,8 m entre muestras, un pico aislado es
    indistinguible del ruido de interpolacion.
    """
    if umbral_m is None:
        umbral_m = umbral_desviacion(linea)
    candidatos: list[Candidato] = []
    for piloto, d in pos.items():
        desv = desviacion_a_la_linea(d["x"], d["y"], linea)
        fuera = np.isfinite(desv) & (desv > umbral_m)
        if not fuera.any():
            continue
        inicios = np.flatnonzero(fuera & ~np.r_[False, fuera[:-1]])
        for ini in inicios:
            fin = ini
            while fin + 1 < len(fuera) and fuera[fin + 1]:
                fin += 1
            duracion = float(d["t"][fin] - d["t"][ini])
            if duracion < minimo_s:
                continue
            pico = int(ini + np.nanargmax(desv[ini : fin + 1]))
            candidatos.append(
                Candidato(
                    tipo="salida_de_pista",
                    t=float(d["t"][ini]),
                    pilotos=[piloto],
                    detalle=(
                        f"{duracion:.1f} s a mas de {umbral_m:.0f} m de la trayectoria habitual "
                        f"(pico {desv[pico]:.0f} m)"
                    ),
                    desviacion_m=float(desv[pico]),
                    confianza="media",
                    no_confirmable=(
                        f"Una desviacion de la linea habitual no implica salirse de la pista: la linea "
                        f"normal tiene su propia dispersion y el ancho de pista no se conoce. Con "
                        f"{RESOLUCION_M:.1f} m entre muestras tampoco se puede saber si las cuatro "
                        f"ruedas salieron."
                    ),
                    datos={"umbral_m": round(umbral_m, 1), "t_pico": round(float(d["t"][pico]), 2)},
                )
            )
    candidatos.sort(key=lambda c: c.t)
    return candidatos


# Clases de artefacto, por orden de comprobacion. Los motivos llevan cifras dentro (duraciones,
# distancias), asi que agrupar por el texto completo daria una entrada por caso: la primera version
# genero una lista de 120 motivos distintos para 247 descartes.
CLASES_ARTEFACTO: list[tuple[str, str]] = [
    ("posiciones congeladas", "posiciones congeladas"),
    ("coordenadas identicas", "coordenadas identicas"),
    ("trayectorias identicas", "trayectorias identicas"),
    ("seguidos a menos de", "separacion imposible de mantener"),
]


def _resumen_descartes(descartes: list[dict]) -> list[tuple[str, int]]:
    """Cuenta los descartes por CLASE de artefacto."""
    from collections import Counter

    conteo: Counter[str] = Counter()
    for d in descartes:
        motivo = (d.get("motivo") or "").lower()
        for patron, etiqueta in CLASES_ARTEFACTO:
            if patron in motivo:
                conteo[etiqueta] += 1
                break
        else:
            conteo["otro motivo"] += 1
    return conteo.most_common()


def detectar(sesion, umbral_proximidad_m: float = UMBRAL_PROXIMIDAD_M) -> dict:
    """Todos los candidatos de una sesion, con las constantes usadas y los avisos de resolucion."""
    pos = posiciones(sesion)
    linea = linea_normal(sesion)
    umbral = umbral_desviacion(linea)
    descartes: list[dict] = []
    proxis = proximidad(pos, umbral_m=umbral_proximidad_m, descartes=descartes)
    salidas = salidas_de_pista(sesion, pos, linea, umbral_m=umbral)
    todos = sorted(proxis + salidas, key=lambda c: c.t)
    return {
        "pilotos": len(pos),
        "candidatos": todos,
        "descartes": descartes,
        "umbral_proximidad_m": umbral_proximidad_m,
        "umbral_desviacion_m": round(umbral, 1),
        "escala": ESCALA,
        "resolucion_m": RESOLUCION_M,
        "avisos": [
            AVISO_RESOLUCION,
            f"Coordenadas convertidas de decimetros a metros (escala medida {ESCALA:.2f}).",
            "Muestras sin posicion (0,0) descartadas; FastF1 las marca como 'OnTrack'.",
            # El aviso se construye con los motivos REALES, no con uno fijo: la primera version
            # decia que los 247 descartes eran por "coordenadas identicas" cuando la mayoria eran
            # posiciones congeladas. Un resumen que no coincide con los datos es peor que no tenerlo.
            f"{len(descartes)} acercamiento(s) descartado(s) como artefacto de datos: "
            + ", ".join(f"{n} por {m}" for m, n in _resumen_descartes(descartes)[:3])
            + ".",
        ],
    }
