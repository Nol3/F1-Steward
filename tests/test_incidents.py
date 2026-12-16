"""Tests del detector de incidentes desde posiciones (Hito 3.1, Fase 2).

Lo que se protege aqui son las trampas que descubrio el spike, todas silenciosas:

  1. **La escala.** Las coordenadas de FastF1 estan en decimetros. Sin dividir por 10, todas las
     distancias salen diez veces mayores.
  2. **Las muestras (0,0).** El 8,9 % de las posiciones no tienen dato y vienen como (0,0) marcadas
     como "OnTrack". Sin filtrarlas, TODAS las parejas dan "contacto a 0,00 m" en el mismo instante.
  3. **Las posiciones congeladas.** Sin dato, el canal REPITE la ultima posicion conocida: se midio un
     caso de 1.812 s con velocidad implicita de 0 km/h. Es el artefacto que mas falsos positivos daba.
  4. **La honestidad.** Ningun candidato puede afirmar un contacto: con 11,8 m entre muestras no es
     afirmable. Cada candidato declara lo que NO se puede concluir.

Los dobles de estos tests usan **velocidad de carrera y unidades reales**: los primeros que escribi
iban a 1 m/s, y el propio detector los descarto, con razon, por "posiciones congeladas".
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import incidents as I  # noqa: E402

VELOCIDAD_MS = 60.0  # 216 km/h: velocidad de carrera, no un paseo


# ------------------------------------------------------------------ dobles de sesion

class VueltaFalsa:
    """Vuelta con telemetria, como la que devuelve FastF1."""

    def __init__(self, tel: pd.DataFrame, pit_in=None, pit_out=None):
        self.tel = tel
        self.PitInTime = pit_in
        self.PitOutTime = pit_out

    def get(self, clave, defecto=None):
        return getattr(self, clave, defecto)

    def get_telemetry(self) -> pd.DataFrame:
        return self.tel


class LapsFalso:
    """`session.laps` minimo: `iloc[...]`, `iterrows()`, `pick_wo_box()` y `["LapTime"]`.

    Se parece a lo que devuelve FastF1 porque el codigo real usa esas cuatro cosas; un doble mas
    pobre hace que los tests pasen por no ejercitar el camino de verdad.
    """

    def __init__(self, vueltas: list[VueltaFalsa], con_laptime: bool = True):
        self._vueltas = vueltas
        self._con_laptime = con_laptime

    @property
    def iloc(self):
        return self

    def __len__(self):
        return len(self._vueltas)

    def __getitem__(self, corte):
        """Imita a `session.laps` de FastF1, que tiene tres comportamientos distintos.

        Comprobado contra el objeto real: `laps.iloc[5]` devuelve un `Lap` (con `get_telemetry()`),
        NO una Serie de pandas. Un doble que devolviera una Serie haria fallar el codigo real por un
        motivo que no existe.
        """
        if isinstance(corte, str):
            if corte == "LapTime":
                if not self._con_laptime:
                    raise KeyError("LapTime")
                return pd.Series(pd.to_timedelta([90.0] * len(self._vueltas), unit="s"))
            raise KeyError(corte)
        if isinstance(corte, (pd.Series, np.ndarray, list)):
            mascara = np.asarray(corte, dtype=bool)
            return LapsFalso([v for v, m in zip(self._vueltas, mascara, strict=True) if m], self._con_laptime)
        if isinstance(corte, int):
            return self._vueltas[corte]  # como `Lap` en FastF1
        return LapsFalso(self._vueltas[corte], self._con_laptime)

    def pick_wo_box(self):
        return LapsFalso([v for v in self._vueltas if v.PitInTime is None and v.PitOutTime is None])

    def iterrows(self):
        return iter(list(enumerate(self._vueltas)))


class SesionFalsa:
    def __init__(self, pos_data: dict, laps: LapsFalso | None = None):
        self.pos_data = pos_data
        self.laps = laps if laps is not None else LapsFalso([])


def _pos(t: np.ndarray, x_m: np.ndarray, y_m: np.ndarray) -> pd.DataFrame:
    """pos_data con las unidades CRUDAS de FastF1: decimetros y SessionTime."""
    return pd.DataFrame(
        {
            "SessionTime": pd.to_timedelta(t, unit="s"),
            "X": np.asarray(x_m, dtype=float) * I.ESCALA,
            "Y": np.asarray(y_m, dtype=float) * I.ESCALA,
            "Status": ["OnTrack"] * len(t),
        }
    )


def _recta(x0_m: float, x1_m: float, n: int = 200, y_m: float = 0.0, velocidad: float = VELOCIDAD_MS):
    """Trayectoria recta a velocidad de carrera, de `x0_m` a `x1_m`."""
    t = np.arange(n) * 0.24  # 240 ms, el intervalo medido de pos_data
    x = x0_m + velocidad * t
    return t, x, np.full(n, y_m)


def _laps(linea_y_m: float = 0.0, n_vueltas: int = 6) -> LapsFalso:
    """Vueltas lanzadas sinteticas: telemetria sobre una recta de 1.000 m."""
    vueltas = []
    for _ in range(n_vueltas):
        dist = np.linspace(0, 1000, 300)
        tel = pd.DataFrame(
            {"Distance": dist, "X": dist * I.ESCALA, "Y": np.full(300, linea_y_m * I.ESCALA)}
        )
        vueltas.append(VueltaFalsa(tel))
    return LapsFalso(vueltas)


# ------------------------------------------------------------------ escala y limpieza

def test_las_coordenadas_se_convierten_de_decimetros_a_metros():
    """La trampa de escala: FastF1 da decimetros (medido 9,94). Sin dividir, todo sale 10x mayor."""
    t = np.arange(20) * 0.24
    s = SesionFalsa({"1": _pos(t, 60.0 * t + 5.0, np.full(20, 3.0))})
    pos = I.posiciones(s)
    assert "1" in pos
    # 60 m/s durante 0,24 s = 14,4 m entre muestras, no 144.
    paso = np.diff(pos["1"]["x"])
    assert np.median(paso) == pytest.approx(14.4, abs=0.1)


def test_muestras_sin_posicion_no_generan_contactos_falsos():
    """LA trampa del spike: (0,0) marcado como 'OnTrack' hacia que TODAS las parejas dieran 0,00 m."""
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    x2 = np.r_[np.zeros(200), x1[200:] + 5000]  # el piloto 2 empieza sin posicion
    s = SesionFalsa({"1": _pos(t, x1, y1), "2": _pos(t, x2, y1)})
    pos = I.posiciones(s)
    assert pos["2"]["x"].min() > 100, "no deberia quedar ninguna muestra en (0,0)"
    assert I.proximidad(pos) == []


def test_se_descarta_al_piloto_sin_datos_utiles():
    s = SesionFalsa({"1": _pos(np.arange(3) * 0.24, np.zeros(3), np.zeros(3))})
    assert I.posiciones(s) == {}


# ------------------------------------------------------------------ proximidad

def test_detecta_la_proximidad_y_agrupa_en_un_episodio():
    """Un adelantamiento dura segundos: devolver mil candidatos del mismo episodio no sirve."""
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    # El piloto 2 va pegado, con la distancia OSCILANDO como en una batalla real (no constante: un
    # desfase constante es la firma de un dato duplicado y el detector lo descarta, con razon).
    x2 = x1 + 3.0 + 2.0 * np.sin(t * 2.0)
    s = SesionFalsa({"1": _pos(t, x1, y1), "2": _pos(t, x2, y1)})
    cands = I.proximidad(I.posiciones(s), umbral_m=25)
    assert len(cands) == 1, f"esperaba un episodio, salieron {len(cands)}"
    assert cands[0].distancia_m == pytest.approx(3.0, abs=1.0)
    assert cands[0].confianza == "alta"


def test_un_roce_de_una_muestra_no_es_un_episodio():
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    x2 = x1 + 500
    x2[200] = x1[200] + 2  # un unico instante pegado: interpolacion, no un adelantamiento
    s = SesionFalsa({"1": _pos(t, x1, y1), "2": _pos(t, x2, y1)})
    assert I.proximidad(I.posiciones(s), umbral_m=25) == []


def test_posiciones_congeladas_no_son_un_acercamiento():
    """El artefacto que mas falsos positivos daba: medido, 1.812 s a 0 km/h y 2,2 m de distancia."""
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    # Los dos se quedan QUIETOS y a 2,2 m uno de otro: eso es lo que se midio en los datos reales
    # (1.812 s a 0 km/h). La primera version los congelaba a 500 m de distancia y entonces ni
    # siquiera habia episodio que descartar, asi que el test pasaba por el motivo equivocado.
    pausa = x1[199]
    x1_congelado = np.r_[x1[:200], np.full(200, pausa)]
    x2 = np.r_[x1[:200] + 500, np.full(200, pausa + 2.2)]
    s = SesionFalsa({"1": _pos(t, x1_congelado, y1), "2": _pos(t, x2, y1)})
    descartes: list[dict] = []
    cands = I.proximidad(I.posiciones(s), umbral_m=25, descartes=descartes)
    assert cands == [], "unas posiciones congeladas no son un acercamiento"
    assert any("congeladas" in d["motivo"] for d in descartes)


def test_todo_candidato_declara_lo_que_no_se_puede_afirmar():
    """Un detector que no declara la resolucion de sus datos convierte ruido en acusaciones."""
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    s = SesionFalsa({"1": _pos(t, x1, y1), "2": _pos(t, x1 + 3.0 + 2.0 * np.sin(t * 2.0), y1)})
    cands = I.proximidad(I.posiciones(s), umbral_m=25)
    assert cands
    for c in cands:
        assert c.no_confirmable, "cada candidato debe declarar sus limites"
        assert "contacto" in c.no_confirmable.lower()


# ------------------------------------------------------------------ linea normal

def test_linea_normal_se_deduce_de_las_vueltas():
    """No hace falta mapa del circuito: la linea normal son los propios coches."""
    s = SesionFalsa({}, laps=_laps())
    linea = I.linea_normal(s)
    assert len(linea["x"]) > 50
    assert linea["largo"] == pytest.approx(1000, abs=20)
    assert linea["x"].max() == pytest.approx(1000, abs=30)  # en metros, no en decimetros


def test_iloc_de_vueltas_devuelve_un_objeto_con_telemetria():
    """Comprobado contra FastF1: `laps.iloc[i]` devuelve un `Lap`, no una Serie de pandas.

    El codigo real llama a `get_telemetry()` sobre el resultado; si devolviera una Serie, la linea
    normal saldria vacia sin ningun error visible.
    """
    laps = _laps(n_vueltas=3)
    vuelta = laps.iloc[1]
    assert hasattr(vuelta, "get_telemetry")
    assert not vuelta.get_telemetry().empty
    assert vuelta.get("PitInTime") is None


def test_linea_normal_sigue_sin_tiempos_de_vuelta():
    """Una sesion sin `LapTime` no puede romper la linea normal: se filtra y se sigue."""
    laps = LapsFalso([VueltaFalsa(v.tel) for v in _laps(n_vueltas=4)._vueltas], con_laptime=False)
    linea = I.linea_normal(SesionFalsa({}, laps=laps))
    assert len(linea["x"]) > 50


def test_linea_normal_ignora_las_vueltas_de_boxes():
    """Una vuelta de boxes no describe la linea de carrera y ensuciaria la mediana."""
    laps = _laps(n_vueltas=4)
    laps._vueltas[0].PitInTime = pd.Timestamp("2024-09-01 15:00:00")
    s = SesionFalsa({}, laps=laps)
    assert len(I.linea_normal(s)["x"]) > 50


def test_desviacion_es_cero_sobre_la_linea_y_grande_lejos():
    s = SesionFalsa({}, laps=_laps())
    linea = I.linea_normal(s)
    sobre = I.desviacion_a_la_linea(np.array([500.0]), np.array([0.0]), linea)
    lejos = I.desviacion_a_la_linea(np.array([500.0]), np.array([80.0]), linea)
    # La linea se muestrea cada 10 m, asi que un punto dista como mucho media casilla (~5 m) del
    # punto de linea mas cercano. Es el SUELO del metodo, y por eso el umbral minimo de "desviado"
    # es 12 m y no 2: por debajo de eso no se distingue la linea de la nada.
    assert sobre[0] < 6.0
    assert lejos[0] == pytest.approx(80.0, abs=6)


def test_umbral_de_desviacion_esta_calibrado_no_elegido_a_ojo():
    """El umbral sale del percentil 99 de la desviacion real, con un minimo razonable."""
    s = SesionFalsa({}, laps=_laps())
    linea = I.linea_normal(s)
    assert "umbral_m" in linea, "el umbral se calcula donde estan los puntos crudos"
    umbral = I.umbral_desviacion(linea)
    assert 12.0 <= umbral <= 100.0, f"umbral fuera de rango razonable: {umbral}"


def test_salida_de_pista_detecta_el_episodio_y_avisa():
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    y_desviado = y1.copy()
    y_desviado[(t > 20) & (t < 30)] = 60.0  # se aparta 60 m durante 10 s
    s = SesionFalsa({"1": _pos(t, x1, y_desviado)}, laps=_laps())
    linea = I.linea_normal(s)
    cands = I.salidas_de_pista(s, I.posiciones(s), linea, umbral_m=20.0)
    assert len(cands) == 1
    c = cands[0]
    assert c.tipo == "salida_de_pista"
    assert c.desviacion_m > 20
    assert "no implica" in c.no_confirmable.lower()


def test_detectar_informa_de_las_constantes_y_avisos():
    t, x1, y1 = _recta(0.0, 1000.0, n=400)
    s = SesionFalsa(
        {"1": _pos(t, x1, y1), "2": _pos(t, x1 + 3.0 + 2.0 * np.sin(t * 2.0), y1)},
        laps=_laps(),
    )
    r = I.detectar(s)
    assert r["escala"] == I.ESCALA
    assert r["resolucion_m"] == I.RESOLUCION_M
    assert any("decimetros" in a for a in r["avisos"])
    assert any("(0,0)" in a for a in r["avisos"])
    assert any("contacto" in a.lower() for a in r["avisos"])
    for c in r["candidatos"]:
        assert c.como_dict()["no_confirmable"]
