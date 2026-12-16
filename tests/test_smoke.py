"""Smoke suite: lo que tiene que pasar antes de llamar "released" a nada.

Que es y que no es
------------------
No sustituye a los 240 tests: los resuelve en 60 s. Esto es el subconjunto **critico** que se ejecuta
antes de una release, antes de grabar una demo y antes de publicar un numero en el README. Si algo de
aqui falla, lo demas no importa.

Cubre el CAMINO CRITICO de las tres piezas (RAG, agente, steward forense) y, a proposito, los
defectos de mayor severidad del registro (`docs/qa/defect_register.md`). Cada test lleva su BUG-xxx:
un smoke suite que no protege los fallos que ya ocurrieron no sirve de mucho.

Requisitos: ninguno. Sin red, sin claves, sin corpus indexado, sin ffmpeg. Por eso puede correr en
cualquier maquina antes de una release.

    uv run pytest tests/test_smoke.py -q          # ~5 s
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from src.common.llm import ROLES, ResolvedModel, resolve  # noqa: E402
from src.project1_virtual_steward.hybrid_retriever import RetrievedChunk  # noqa: E402
from src.project1_virtual_steward.rag_chain import verify_citations  # noqa: E402
from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward import taxonomy as T  # noqa: E402
from src.project3_forensic_steward import vision as V  # noqa: E402

# ---------------------------------------------------------------------------------------------
# 1. Configuracion: los roles resuelven y el de vision NO hereda el modelo de texto (BUG: HTTP 400)
# ---------------------------------------------------------------------------------------------

def _roles_configurados_sin_depender_del_env_local(monkeypatch):
    """Fija un proveedor con defaults completos (openCode) y vacia los overrides del `.env`.

    Sin esto, el test pasaba en la maquina de desarrollo porque el `.env` local definia
    `LLM_PROVIDER=opencode`, y fallaba en un clon limpio (y en CI) donde el proveedor por defecto
    (Groq) no tiene modelo de vision. `load_dotenv` no pisa variables ya definidas: dejarlas en
    cadena vacia las neutraliza de forma determinista.
    """
    monkeypatch.setenv("LLM_PROVIDER", "opencode")
    for var in (
        "LLM_MODEL", "LLM_RAG_ANSWER_MODEL", "LLM_RAG_ANSWER_PROVIDER", "LLM_JUDGE_MODEL",
        "LLM_JUDGE_PROVIDER", "LLM_ROUTER_MODEL", "LLM_ROUTER_PROVIDER", "LLM_TRANSLATION_MODEL",
        "LLM_TRANSLATION_PROVIDER", "LLM_AGENT_MODEL", "LLM_AGENT_PROVIDER", "LLM_VISION_MODEL",
        "LLM_VISION_PROVIDER", "GROQ_MODEL", "EVAL_LLM_MODEL", "EVAL_LLM_PROVIDER",
        "AGENT_LLM_MODEL",
    ):
        monkeypatch.setenv(var, "")


def test_todos_los_roles_resuelven_sin_tocar_codigo(monkeypatch):
    """Si un rol no resuelve, el sistema arranca y falla en la primera llamada real."""
    _roles_configurados_sin_depender_del_env_local(monkeypatch)
    for rol in ROLES:
        resuelto = resolve(rol)
        assert resuelto.model, f"el rol {rol} no resolvio modelo"
        assert resuelto.base_url


def test_vision_no_hereda_el_modelo_de_texto(monkeypatch):
    """El rol de vision heredaba `LLM_MODEL` (un modelo de TEXTO) y devolvia HTTP 400.

    El sintoma era un 400 en la primera llamada, no en el arranque. Se protege aqui porque un modelo
    de vision equivocado no se nota hasta que hay una imagen delante.
    """
    _roles_configurados_sin_depender_del_env_local(monkeypatch)
    vision = resolve("vision")
    texto = resolve("rag_answer")
    assert vision.model != texto.model, (
        "vision no puede compartir modelo con un rol de texto: daria HTTP 400 al mandar una imagen"
    )


# ---------------------------------------------------------------------------------------------
# 2. Taxonomia: clasifica de verdad, y NO convierte una negacion en una acusacion (BUG-008)
# ---------------------------------------------------------------------------------------------

def test_la_taxonomia_clasifica_una_decision_real():
    texto = "FIA STEWARDS: 10 SECOND TIME PENALTY FOR CAR 43 (COL) - CAUSING A COLLISION"
    assert T.normalizar(texto) == "causing_a_collision"


@pytest.mark.parametrize(
    "texto",
    [
        "los coches circulan con normalidad, sin que se aprecie un choque claro",
        "no se observa contacto entre los monoplazas en movimiento",
        "the cars circulate normally without any contact between them",
    ],
)
def test_una_negacion_no_es_una_acusacion(texto):
    """BUG-008: el informe decia "sin choque" y la categoria salia "Provocar una colision".

    El sistema se contradecia a si mismo en el mismo documento. Es el error mas caro que puede
    cometer: una negacion leida como acusacion.
    """
    assert T.normalizar(texto) != "causing_a_collision"


def test_las_consecuencias_se_ven_aunque_no_se_vea_el_golpe():
    """BUG-005: "un coche trompea o se cruza" describia el incidente y el sistema lo descartaba."""
    assert "trompo o giro" in T.consecuencias("un coche trompea o se cruza en la pista")
    # Y una negacion no cuenta como prueba de que se ve: el modelo enumera lo que NO ve.
    assert T.consecuencias("no se ve polvo ni restos en las imagenes") == []


def test_los_precedentes_cuentan_los_casos_de_verdad():
    """Un `Counter(dict(tuplas))` colapsaba la multiplicidad y dejaba las estadisticas en 1."""
    pr = T.precedentes("causing_a_collision")
    assert pr.n_decisiones >= 10, "el corpus real tiene 11 colisiones; un recuento menor es un bug"
    assert sum(n for _, n in pr.sanciones) == pr.n_decisiones


# ---------------------------------------------------------------------------------------------
# 3. Anti-alucinacion: la cita inventada se separa de la real (BUG-014)
# ---------------------------------------------------------------------------------------------

def _chunk(sub: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"c-{sub}", doc_id="doc", year=2026, section="B", section_name="Sporting",
        article="B1", article_title="On-track conduct", sub_article=sub, page=1, score=1.0,
        text=f"texto de {sub}",
    )


def test_las_citas_inventadas_se_separan_de_las_reales():
    """El sistema cita un articulo que no esta en las fuentes: tiene que marcarse, no darse por bueno."""
    validas, inventadas = verify_citations(
        "Segun el Art. B1.9.1 y tambien el Art. B9.9.9", [_chunk("B1.9.1")]
    )
    assert [v.lower() for v in validas] == ["b1.9.1"]
    assert any("9.9.9" in i for i in inventadas), "una cita inventada tiene que aparecer como invalida"


@pytest.mark.parametrize(
    "citado, fuente, valido",
    [
        # Contrato REAL, documentado en el docstring de `citation_matches`:
        ("B1.6.3a", "B1.6.3", True),    # la letra es el APARTADO dentro del chunk: si esta cubierto
        ("B1.6.3", "B1.6.3", True),     # el mismo articulo
        ("B1.6", "B1.6.3", True),       # piden el padre, y el chunk es un hijo suyo
        ("B1.1.2", "B1.6.3", False),    # RAMA DISTINTA: esto es lo que hay que cazar
        ("B9.9.9", "B1.6.3", False),    # inventado
    ],
)
def test_el_contrato_de_las_citas(citado, fuente, valido):
    """BUG-014: la comparacion por PREFIJO de texto hacia que `"b1.6.3a".startswith("b1")` fuera True,
    asi que citar `B1` casaba con TODOS los chunks de la seccion B y la comprobacion anti-alucinacion
    pasaba con el articulo equivocado.

    Lo que NO es un bug, y por eso esta en la tabla: que `B1.6.3a` case con un chunk `B1.6.3`. La letra
    es un apartado DENTRO de ese chunk, asi que la fuente lo cubre. Confundir esto con un defecto lleva
    a "arreglar" algo correcto.
    """
    validas, _ = verify_citations(f"Art. {citado}", [_chunk(fuente)])
    assert bool(validas) is valido, f"{citado} contra fuente {fuente}"


def test_una_letra_de_seccion_suelta_no_cuenta_como_cita():
    """`B1` a secas NO se extrae como cita: el patron exige al menos un punto.

    Es una decision de diseno, no un olvido: sin el punto, cualquier `B1` suelto en el texto (una
    referencia a la seccion, un numero de pagina) entraria como articulo citado y la comprobacion
    anti-alucinacion daria falsos positivos. Se fija aqui para que nadie lo "arregle".
    """
    validas, inventadas = verify_citations("Segun la seccion B1 del reglamento", [_chunk("B1.1.2")])
    assert validas == [] and inventadas == []


# ---------------------------------------------------------------------------------------------
# 4. Vision: el fallo silencioso es un ERROR (BUG-001) — el test mas importante del proyecto
# ---------------------------------------------------------------------------------------------

def _fotogramas(tmp_path, n=3):
    from PIL import Image

    salida = []
    for i in range(n):
        r = tmp_path / f"f{i}.png"
        Image.new("RGB", (32, 18), (i * 40, 50, 60)).save(r)
        salida.append(F.Fotograma(r, float(i) * 0.1, 0.2))
    return salida


@pytest.fixture
def modelo_falso(monkeypatch):
    monkeypatch.setattr(
        V, "resolve",
        lambda role, model=None, provider=None: ResolvedModel(
            role="vision", provider="opencode", model=model or "modelo-de-prueba",
            base_url="https://ejemplo/v1", key_env="OPENCODE_API_KEY", source="test",
        ),
    )
    monkeypatch.setenv("OPENCODE_API_KEY", "x")


def test_no_contestar_es_un_error_no_una_observacion_vacia(tmp_path, monkeypatch, modelo_falso):
    """BUG-001: HTTP 200 con contenido vacio se leia como "no hay nada".

    Si esto falla, el sistema puede decir "no se aprecia contacto" SIN HABER MIRADO. Un fallo de
    correccion disfrazado de resultado.
    """
    def vacio(url, headers=None, json=None, timeout=None):
        return type("R", (), {
            "status_code": 200,
            "json": lambda self: {
                "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": json["max_tokens"]},
            },
        })()

    monkeypatch.setattr(V.requests, "post", vacio)
    with pytest.raises(V.FalloVision):
        V.analizar(_fotogramas(tmp_path))


def test_la_observacion_se_extrae_aunque_venga_con_vallas_markdown():
    datos, estructurado = V._extraer_json('```json\n{"resumen": "x", "contacto": true}\n```')
    assert estructurado is True
    assert datos.contacto is True


# ---------------------------------------------------------------------------------------------
# 5. Seleccion de fotogramas: la cobertura tiene que cubrir el contacto (BUG-009, BUG-010)
# ---------------------------------------------------------------------------------------------

def test_la_ventana_del_incidente_cubre_el_contacto():
    """BUG-010: el pico de movimiento va 0,72 s ANTES del contacto. Anclar ahi lo deja fuera."""
    # Movimiento que sube y luego se desploma: la firma de un golpe (aproximacion -> parada).
    tiempos = [i * 0.1 for i in range(40)]
    metricas = [0.0] + [1.0] * 8 + [30.0] + [2.0] * 30
    ventana = F.ventana_incidente(tiempos, metricas, duracion=4.0)
    assert ventana is not None, "un episodio claro de movimiento tiene que dar ventana"
    ini, fin = ventana
    assert ini < fin
    assert fin > 0.8, "la ventana tiene que alargarse hacia delante: lo forense es lo de despues"


def test_los_fotogramas_finos_cubren_mas_que_el_pico():
    """BUG-009: la ventana cubria 2 s de un clip de 18 y se perdieron dos incidentes reales."""
    cobertura = (4 - 1) * F.PASO_FINO
    assert cobertura >= 2.0, (
        "con 4 fotogramas y paso 0,7 s la cobertura tiene que superar los 2 s, "
        "o el contacto medido (+0,72 s tras el pico) queda fuera"
    )


# ---------------------------------------------------------------------------------------------
# 6. Sincronizacion: la calibracion se lee, y si no esta se DICE (BUG-016, BUG-017)
# ---------------------------------------------------------------------------------------------

def test_sin_sincronizacion_automatica_se_avisa(monkeypatch, tmp_path):
    """BUG-016/017: el cortador dejo de encontrar la calibracion y siguio usando la de a mano,
    en silencio. Un desfase equivocado no da error: da un clip de otro momento."""
    from scripts.cortar_incidentes import OFFSET_VIDEO, calibracion_automatica

    monkeypatch.setattr("scripts.cortar_incidentes.RAIZ", tmp_path)
    cal = calibracion_automatica()
    assert cal["offset_video"] == OFFSET_VIDEO
    assert cal["veredicto"] == "", "sin sincronizacion, el veredicto vacio es lo que dispara el aviso"


def test_la_calibracion_automatica_se_usa_cuando_existe(monkeypatch, tmp_path):
    import json

    carpeta = tmp_path / "data" / "outputs" / "sincronizacion"
    carpeta.mkdir(parents=True)
    (carpeta / "sincronizacion_carrera.json").write_text(
        json.dumps({"ajuste": {"offset": 2892.5, "pendiente": 1.0, "dispersion": 14.5},
                    "veredicto": "ACEPTABLE CON AVISO: incertidumbre de 14s."}),
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.cortar_incidentes.RAIZ", tmp_path)
    from scripts.cortar_incidentes import calibracion_automatica

    cal = calibracion_automatica()
    assert cal["offset_video"] == pytest.approx(2892.5)
    assert cal["incertidumbre"] == pytest.approx(14.5)


# ---------------------------------------------------------------------------------------------
# 7. API: el contrato responde (camino critico del Proyecto 2)
# ---------------------------------------------------------------------------------------------

def test_health_responde_sin_dependencias_externas():
    """Si /health no responde, no hay release que verificar."""
    try:
        from fastapi.testclient import TestClient
    except ImportError:  # pragma: no cover
        pytest.skip("httpx no instalado")

    try:
        from src.project2_race_engineer.api import app
    except Exception as exc:  # pragma: no cover - depende del grupo `agent` instalado
        pytest.skip(f"la API no se puede importar en este entorno: {type(exc).__name__}")

    respuesta = TestClient(app).get("/health")
    assert respuesta.status_code == 200
    assert "status" in respuesta.json()


# ---------------------------------------------------------------------------------------------
# 8. Informe: las secciones van seguidas (BUG-027) y el expediente se genera entero
# ---------------------------------------------------------------------------------------------

def test_el_expediente_numera_las_secciones_seguidas(tmp_path):
    """BUG-027: las secciones saltaban de la 3 a la 6 cuando faltaba una opcional."""
    from src.project3_forensic_steward.case_file import Expediente, guardar

    analisis = F.Analisis(video=tmp_path / "v.mp4", duracion=9.5, ventana=(1.0, 3.0), clave="k")
    observacion = V.Observacion(
        datos=V.ObservacionEstructurada(resumen="prueba de humo", contacto=False),
        categoria=None, modelo="modelo-de-prueba",
        tokens_in=0, tokens_out=0, coste_usd=None, intentos=1,
        finish_reason="stop", latencia_s=0.0, estructurado=True,
    )
    expediente = Expediente(video=tmp_path / "v.mp4", analisis=analisis, observacion=observacion)
    md, js = guardar(expediente, destino=tmp_path / "exp")

    assert md.exists() and js.exists(), "el expediente tiene que generar markdown Y json"
    texto = md.read_text(encoding="utf-8")
    numeros = [
        int(linea.split(".")[0].replace("## ", ""))
        for linea in texto.splitlines()
        if linea.startswith("## ") and linea.split(".")[0].replace("## ", "").isdigit()
    ]
    assert numeros == list(range(1, len(numeros) + 1)), f"secciones no consecutivas: {numeros}"
    assert "Lo que NO se ha podido determinar" in texto, "un informe forense sin limites no es forense"


# ---------------------------------------------------------------------------------------------
# 9. Accesibilidad del informe (WCAG 2.1) — estaba declarada como hueco y aqui se cierra
# ---------------------------------------------------------------------------------------------

def _luminancia(rgb: tuple[int, int, int]) -> float:
    def canal(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (canal(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contraste(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = _luminancia(a), _luminancia(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


@pytest.mark.parametrize(
    "nombre, color, minimo",
    [
        # WCAG 2.1: 4,5:1 para texto normal (1.4.3 AA), 3:1 para elementos graficos (1.4.11 AA).
        ("etiqueta del fotograma", (230, 230, 230), 4.5),
        ("etiqueta de contacto declarado", (255, 125, 125), 4.5),
        ("recuadro del fotograma de contacto", (255, 80, 80), 3.0),
        # La linea de movimiento (hito 3.12): dos colores nuevos, medidos al anadirlos.
        ("barra de movimiento", (120, 170, 255), 3.0),
        ("barra y etiqueta del pico", (255, 200, 90), 4.5),
    ],
)
def test_el_contraste_de_las_anotaciones_pasa_wcag_aa(nombre, color, minimo):
    """El informe se lee en pantalla: un rotulo que no se distingue no es informacion.

    Medido: la etiqueta de contacto estaba en (255,120,120) = 6,92:1, que pasa AA pero se queda a
    0,08 del umbral AAA (7:1). Con (255,125,125) son 7,15:1. El test fija el minimo AA para que
    nadie lo baje sin enterarse.
    """
    fondo = (24, 24, 28)  # fondo real de la tira, en `case_file.tira_de_fotogramas`
    ratio = _contraste(color, fondo)
    assert ratio >= minimo, f"{nombre}: {ratio:.2f}:1, por debajo del minimo {minimo}:1"


def test_el_fotograma_de_contacto_no_se_marca_solo_con_color():
    """WCAG 1.4.1: el color no puede ser el UNICO portador del significado.

    El fotograma de contacto lleva recuadro rojo Y una etiqueta de texto. Sin la etiqueta, quien no
    distingue el rojo no sabe cual es, y esa marca es el nucleo del informe.
    """
    fuente = (ROOT / "src" / "project3_forensic_steward" / "case_file.py").read_text(encoding="utf-8")
    assert "contacto declarado" in fuente, "la marca del contacto necesita texto, no solo color"


def test_la_prueba_del_informe_tiene_texto_alternativo_que_describe(tmp_path):
    """WCAG 1.1.1: el alt tiene que transmitir lo que la imagen APORTA.

    `![tira de fotogramas](tira.png)` nombra la imagen pero no dice nada: quien no la ve se queda sin
    la prueba entera del informe. El alt tiene que llevar los hechos (cuantos fotogramas, que tramo,
    cual se declaro contacto).
    """
    from src.project3_forensic_steward.case_file import (
        Expediente,
        guardar,
        tira_de_fotogramas,
    )

    fotos = _fotogramas(tmp_path, n=3)
    analisis = F.Analisis(
        video=tmp_path / "v.mp4", duracion=9.5, ventana=(0.0, 0.4), clave="k", finos=fotos
    )
    observacion = V.Observacion(
        datos=V.ObservacionEstructurada(resumen="prueba", contacto=True, instante_contacto=0.2),
        categoria="causing_a_collision", modelo="modelo-de-prueba",
        tokens_in=0, tokens_out=0, coste_usd=None, intentos=1,
        finish_reason="stop", latencia_s=0.0, estructurado=True,
    )
    destino = tmp_path / "exp"
    tira = tira_de_fotogramas(fotos, destino=destino / "tira.png", contacto=0.2)
    expediente = Expediente(
        video=tmp_path / "v.mp4", analisis=analisis, observacion=observacion, tira=tira
    )
    md, _ = guardar(expediente, destino=destino)

    texto = md.read_text(encoding="utf-8")
    alt = [linea for linea in texto.splitlines() if linea.startswith("![")]
    assert alt, "el informe tiene que incluir su prueba grafica"
    descripcion = alt[0].split("](")[0][2:]
    assert descripcion != "tira de fotogramas", "un alt generico no describe la prueba"
    assert "fotogramas" in descripcion and "t=" in descripcion, (
        f"el alt tiene que dar los hechos del informe, no solo nombrar la imagen: {descripcion!r}"
    )
