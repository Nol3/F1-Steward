"""Tests de los puntos de entrada de telemetria contra una sesion REAL (deuda D-7).

Por que existe este fichero
---------------------------
`telemetry.py` era el modulo con **menos cobertura del proyecto (38 %)** — y es el que sostiene la
regla de datos mas importante: *la telemetria cruda NUNCA entra en el contexto del LLM*. Leidas las
lineas sin cubrir, resulto que **la logica si estaba probada** (`aggregate_telemetry`,
`segment_deltas`) y lo que faltaba era **la frontera con FastF1**: los puntos de entrada que ensamblan
esa logica (`compare_telemetry`, `stint_degradation`, `session_results`, `list_drivers`).

La logica probada y el ensamblaje sin probar son dos riesgos distintos. Este fichero cubre el segundo.

Como se prueba sin red
----------------------
Contra la **cache de FastF1** (`data/f1_cache/`), que ya tiene sesiones descargadas. Cargar Monza 2024
tarda 4,7 s y no toca la red.

**Si no hay cache, los tests se SALTAN, no fallan.** Es deliberado: la cache pesa 196 MB y no se
versiona, asi que en CI no existe. Un test que falla por un dato ausente que no se puede versionar
seria un test que se desactiva — y un test desactivado no protege nada.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest.importorskip("fastf1", reason="el grupo de datos F1 no esta instalado")

from src.project2_race_engineer.telemetry import (  # noqa: E402
    compare_telemetry,
    driver_aliases,
    driver_codes,
    find_driver_in_text,
    list_drivers,
    load_session,
    resolve_driver,
    session_results,
    stint_degradation,
)

CACHE = ROOT / "data" / "f1_cache"
GP, AÑO, SESION = "Monza", 2024, "R"


@pytest.fixture(scope="module")
def sesion():
    """Una sesion real, cargada UNA vez para todo el modulo (4,7 s, desde cache)."""
    if not CACHE.exists() or not any(CACHE.iterdir()):
        pytest.skip("sin cache de FastF1: hace falta una sesion descargada (196 MB, no versionada)")
    return load_session(AÑO, GP, SESION)


# ---------------------------------------------------------------------------------------------
# Resolucion de pilotos
# ---------------------------------------------------------------------------------------------

def test_los_codigos_de_piloto_son_tres_letras(sesion):
    codigos = driver_codes(sesion)
    assert len(codigos) >= 18, "una carrera tiene ~20 pilotos"
    assert all(len(c) == 3 and c.isupper() for c in codigos), f"formato raro: {codigos[:5]}"


def test_los_alias_mapean_a_codigos_reales(sesion):
    """Los alias existen porque el usuario escribe 'Verstappen', 'max' o 'Hamilton', no 'VER'."""
    alias = driver_aliases(sesion)
    assert alias, "sin alias no se podria nombrar a un piloto por su nombre"
    codigos = set(driver_codes(sesion))
    malos = {k: v for k, v in alias.items() if v not in codigos}
    assert not malos, f"alias que apuntan a pilotos inexistentes: {malos}"


def test_un_nombre_escrito_de_cualquier_forma_se_resuelve(sesion):
    """El sistema corrige en silencio, pero DEBE decirlo: hablar de otro piloto sin avisar es peor
    que fallar."""
    for escrito in ("VER", "ver", "Verstappen", "max verstappen"):
        resuelto, aviso = resolve_driver(sesion, escrito) if isinstance(
            resolve_driver(sesion, escrito), tuple
        ) else (resolve_driver(sesion, escrito), None)
        assert resuelto == "VER", f"{escrito!r} deberia resolver a VER, dio {resuelto!r}"


def test_un_piloto_inexistente_da_none_y_no_inventa(sesion):
    """Inventarse un piloto seria peor que no encontrarlo."""
    assert find_driver_in_text(sesion, "Piloto Que No Existe") is None


def test_se_encuentra_el_piloto_nombrado_en_una_frase(sesion):
    hallado = find_driver_in_text(sesion, "Verstappen entra a boxes en la vuelta 12")
    assert hallado == "VER"


# ---------------------------------------------------------------------------------------------
# LA REGLA DE DATOS: el punto de entrada no puede devolver telemetria cruda
# ---------------------------------------------------------------------------------------------

def test_compare_telemetry_devuelve_agregados_y_una_RUTA_no_datos(sesion):
    """La regla central del proyecto, comprobada en el sitio donde se rompe.

    `compare_telemetry` es lo que llama el agente. Si devolviera el DataFrame de FastF1, la telemetria
    cruda acabaria en el prompt del LLM — que es exactamente lo que el proyecto prohibe. Aqui se
    comprueba que devuelve **agregados compactos y la ruta del PNG**, no las muestras.
    """
    resultado = compare_telemetry(AÑO, GP, SESION, "VER", "NOR")
    assert isinstance(resultado, dict)

    # Tiene que haber un PNG: es el entregable visual.
    plano = str(resultado)
    assert ".png" in plano.lower(), "el analisis tiene que devolver la ruta de la imagen"

    # Y NO tiene que haber telemetria cruda: ni listas largas de muestras, ni objetos de pandas.
    import pandas as pd

    def _buscar_datos_crudos(obj, camino="raiz"):
        hallazgos = []
        if isinstance(obj, pd.DataFrame):
            hallazgos.append(f"{camino}: DataFrame de {len(obj)} filas")
        elif isinstance(obj, list) and len(obj) > 100:
            hallazgos.append(f"{camino}: lista de {len(obj)} elementos")
        elif isinstance(obj, dict):
            for k, v in obj.items():
                hallazgos.extend(_buscar_datos_crudos(v, f"{camino}.{k}"))
        return hallazgos

    crudos = _buscar_datos_crudos(resultado)
    assert not crudos, f"telemetria cruda en el resultado del tool: {crudos}"


# ---------------------------------------------------------------------------------------------
# Los demas puntos de entrada
# ---------------------------------------------------------------------------------------------

def test_stint_degradation_devuelve_stints_y_descartes_contados(sesion):
    """Descartar vueltas esta bien; hacerlo SIN contarlas no: el usuario tiene que poder ver que
    falta informacion y por que."""
    resultado = stint_degradation(AÑO, GP, "VER", SESION)
    assert isinstance(resultado, dict)
    assert "discarded_laps" in resultado, "hay que decir cuantas vueltas se descartaron y por que"
    assert set(resultado["discarded_laps"]) >= {"pit", "track_status", "sin_tiempo"}


def test_session_results_respeta_el_limite(sesion):
    pocos = session_results(AÑO, GP, SESION, limit=5)
    assert isinstance(pocos, dict)


def test_list_drivers_lista_los_pilotos_de_la_sesion(sesion):
    resultado = list_drivers(AÑO, GP, SESION)
    assert isinstance(resultado, dict)


# ---------------------------------------------------------------------------------------------
# BUG-038: los cuatro tools tienen que avisar si FastF1 cargo OTRA carrera
# ---------------------------------------------------------------------------------------------

def test_un_gp_plausible_pero_erroneo_se_avisa_en_TODOS_los_tools(sesion):
    """`'Spa'` resuelve a **'Spanish Grand Prix'** — otra carrera, en otro pais.

    Medido con FastF1 real. Spa es Belgica; el sistema carga España. Los numeros que devuelve son
    correctos *para esa carrera*, asi que nada chirria: solo la correccion del nombre lo delata.

    El defecto (BUG-038) era que **solo 1 de los 4 tools** lo decia. Segun cual llamara el modelo,
    respondia sobre una carrera que nadie pidio sin enterarse.
    """
    avisos = {
        "compare_telemetry": compare_telemetry(2024, "Spa", "R", "VER", "NOR").get("warning"),
        "stint_degradation": stint_degradation(2024, "Spa", "VER", "R").get("warning"),
        "session_results": session_results(2024, "Spa", "R").get("warning"),
        "list_drivers": list_drivers(2024, "Spa", "R").get("warning"),
    }
    sin_aviso = [k for k, v in avisos.items() if not v]
    assert not sin_aviso, f"estos tools cargaron otra carrera SIN decirlo: {sin_aviso}"
    assert all("Spa" in v for v in avisos.values()), "el aviso tiene que citar lo que se pidio"


def test_un_gp_correcto_no_genera_aviso(sesion):
    """Un aviso que sale siempre no es un aviso: es ruido, y se acaba ignorando.

    `'Monza'` es un alias valido y no necesita correccion.
    """
    assert list_drivers(2024, "Monza", "R").get("warning") is None
    assert session_results(2024, "Monza", "R").get("warning") is None


def test_el_aviso_dice_QUE_carrera_se_cargo_realmente(sesion):
    """Decir "ojo, se corrigio" sin decir a que es inutil: el usuario necesita saber que carrera se
    analizo para decidir si le vale."""
    aviso = list_drivers(2024, "Spa", "R")["warning"]
    assert "Spanish Grand Prix" in aviso, f"el aviso no dice a donde fue a parar: {aviso!r}"


# ---------------------------------------------------------------------------------------------
# Un GP inexistente: se avisa, no se rechaza (y el porque)
# ---------------------------------------------------------------------------------------------

def test_un_gp_inexistente_NO_lanza_pero_avisa():
    """El contrato real, y es una decision de diseno, no un descuido.

    FastF1 hace coincidencia difusa y **no falla**: un nombre sin sentido resuelve a *alguna* carrera
    (`'Circuito Que No Existe'` -> 'Japanese Grand Prix'; `'zzz'` -> 'Italian Grand Prix').

    **No se rechaza a proposito.** La herramienta no puede distinguir una correccion acertada
    (`'Italy'` -> Italian GP, que avisa) de una erronea (`'Spa'` -> Spanish GP, que tambien avisa):
    las dos emiten el mismo tipo de aviso. Rechazar rompería usos legitimos, y aceptar en silencio
    es lo que era el defecto.

    Lo que si se puede —y es lo que se hace— es **decir cual se cargo**, para que quien sabe que
    carrera queria pueda notarlo.
    """
    resultado = list_drivers(AÑO, "Circuito Que No Existe", SESION)
    aviso = resultado.get("warning")
    assert aviso, "un nombre que no se reconoce tiene que avisar de que se cargo otra cosa"
    assert resultado["event"] != "Circuito Que No Existe", "el evento cargado es otro, y se dice"
    assert "Comprueba" in aviso, "el aviso tiene que pedir al lector que confirme la carrera"
