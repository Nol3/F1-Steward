"""Tests del Steward forense: fotogramas, taxonomia y observacion por vision (Fase 2).

Lo que se protege aqui, por orden de importancia:

  1. **El fallo silencioso.** Un HTTP 200 con contenido vacio (el modelo se gasto el presupuesto
     razonando) tiene que ser un ERROR, no una observacion vacia. Si esto se rompe, el sistema dira
     "no se aprecia contacto" cuando en realidad nunca miro. Es el test mas importante del fichero.
  2. **La ventana del incidente cubre el contacto.** Centrar la ventana en el pico de movimiento
     dejaba el golpe fuera (medido: pico en 0,68 s, contacto en 1,4 s).
  3. **La taxonomia no inventa.** Un texto que no encaja en ninguna categoria devuelve None en vez de
     una categoria cualquiera.
  4. **Los recuentos de precedentes son reales.** Un `Counter(dict(...))` colapsaba la multiplicidad
     y dejaba las estadisticas en 1.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import prototipo_video_incidente as proto  # noqa: E402

from src.common.llm import ResolvedModel  # noqa: E402
from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward import taxonomy as T  # noqa: E402
from src.project3_forensic_steward import vision as V  # noqa: E402

ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="ffmpeg no esta instalado",
)


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    """Video sintetico: dos coches que convergen; el contacto ocurre al 70 % de los fotogramas.

    De ambito MODULO a proposito: generarlo y analizarlo cuesta ~32 llamadas a ffmpeg, y hacerlo en
    cada test ponia el fichero en 149 s. Con el analisis compartido baja a una fraccion.
    """
    raiz = tmp_path_factory.mktemp("forense")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(proto, "OUT", raiz / "proto")
    monkeypatch.setattr(F, "CACHE_DIR", raiz / "cache")
    creado = proto.crear_video_sintetico(fps=10, segundos=2, ancho=640, alto=360)
    yield creado
    monkeypatch.undo()


@pytest.fixture(scope="module")
def analisis(video):
    """El analisis se calcula UNA vez y se comparte: es lo que tarda."""
    return F.preparar(video, n_gruesos=24, n_finos=8)


# ------------------------------------------------------------------ taxonomia

@pytest.mark.parametrize(
    "crudo, esperado",
    [
        ("2025_x_-_decision_-_car_10_-_alleged_causing_a_collision", "causing_a_collision"),
        ("allegedly causing a collision with car 31 in turn 5", "causing_a_collision"),
        ("causing a collision in the pit lane", "causing_a_collision"),  # no es exceso en el pit
        ("pit lane speeding", "pit_lane_speeding"),
        ("pit lane speeding - race 2", "pit_lane_speeding"),
        ("alleged leaving the track and gaining an advantage", "leaving_track_gaining_advantage"),
        ("off track and gained lasting advantage", "leaving_track_gaining_advantage"),
        ("leaving the track multiple times and driving in an unsafe condition", "leaving_track_gaining_advantage"),
        ("ignoring blue flags", "ignoring_blue_flags"),
        ("unnecessarily impeding of car 81", "impeding"),
        ("unsafe release in practice", "unsafe_release"),
        ("overtaking under yellow flags", "overtaking_under_yellow"),
    ],
)
def test_normaliza_las_variantes_reales(crudo, esperado):
    """Las 28 variantes de los nombres reales tienen que caer en la categoria correcta."""
    assert T.normalizar(crudo) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "los coches circulan con normalidad, sin que se aprecie un choque claro entre ellos",
        "no se observa contacto entre los monoplazas en movimiento",
        "sin colision visible",
        "the cars circulate normally without any contact between them",
    ],
)
def test_una_negacion_no_es_una_acusacion(texto):
    """Medido en una ejecucion real: el modelo escribio "sin que se aprecie un choque" y el
    clasificador sacaba "Provocar una colision". El sistema se contradecia a si mismo."""
    assert T.normalizar(texto) != "causing_a_collision"


def test_una_afirmacion_sigue_clasificando():
    """La limpieza de negaciones no puede romper los casos que SI afirman un incidente."""
    assert T.normalizar("el coche azul golpea lateralmente al rojo") == "causing_a_collision"
    assert T.normalizar("causing a collision at turn 1") == "causing_a_collision"


@pytest.mark.parametrize(
    "texto, esperado",
    [
        # El caso REAL que destapo el problema: el modelo escribio "trompea" en el resumen, dejo el
        # campo `indicios` vacio, y el sistema descarto un incidente sancionado por la FIA con 10 s.
        ("un coche rojo/blanco/azul trompea o se cruza en la pista", "trompo o giro"),
        ("el coche naranja se sale y queda fuera de pista", "fuera de pista"),
        ("hay restos de fibra de carbono en el asfalto", "restos"),
        ("se ve polvo en la zona de la curva", "polvo o humo"),
        ("un monoplaza queda detenido contra el muro", "detenido o parado"),
    ],
)
def test_las_consecuencias_se_detectan_en_la_prosa(texto, esperado):
    assert esperado in T.consecuencias(texto)


def test_una_negacion_no_es_una_consecuencia():
    """El modelo suele listar lo que NO ve. Eso no puede contar como prueba de que lo ve."""
    assert T.consecuencias("no se ve polvo ni restos en las imagenes") == []
    assert T.consecuencias("sin daño visible ni coches detenidos") == []


def test_una_carrera_normal_no_tiene_consecuencias():
    assert T.consecuencias("los coches circulan agrupados por la recta sin incidente") == []


def test_lo_que_no_encaja_no_se_clasifica():
    """Un sistema que clasifica TODO, aunque no sepa, se equivoca en silencio."""
    assert T.normalizar("el coche llevaba un aleron nuevo") is None
    assert T.normalizar("") is None


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Five seconds (5) time penalty in accordance with Article 39.", "5s"),
        ("10 second time penalty.", "10s"),
        ("No further action.", "sin_sancion"),
        ("Reprimand.", "amonestacion"),
        ("Drive through penalty.", "drive_through"),
        ("", "sin_dato"),
    ],
)
def test_normaliza_sanciones_reales(texto, esperado):
    """Las decisiones escriben la cifra en LETRA ("Five seconds"): buscar solo digitos las pierde."""
    assert T.normalizar_sancion(texto) == esperado


def test_no_confunde_una_mencion_de_tiempo_con_una_sancion():
    """"the gap was 3.2 seconds" no es una sancion de 3 segundos."""
    assert T.normalizar_sancion("The gap was 3.2 seconds at the line.") != "3s"


def test_precedentes_cuenta_todas_las_decisiones():
    """Un `Counter(dict(lista_de_tuplas))` deduplicaba por clave y dejaba los recuentos en 1."""
    if not T.DECISIONS_PATH.exists():
        pytest.skip("no hay corpus de decisiones")
    pr = T.precedentes("causing_a_collision")
    assert pr.n_decisiones >= 5
    total_articulos = sum(n for _, n in pr.articulos)
    # Puede haber decisiones sin articulos parseados, pero no puede ser 1 con 5+ decisiones.
    assert total_articulos >= pr.n_decisiones * 0.5
    assert sum(n for _, n in pr.sanciones) == pr.n_decisiones


def test_taxonomia_cubre_el_corpus():
    if not T.DECISIONS_PATH.exists():
        pytest.skip("no hay corpus de decisiones")
    r = T.resumen_corpus()
    assert r["decisiones"] >= 40
    assert r["sin_categoria"] == [], f"decisiones sin categoria: {r['sin_categoria']}"


# ------------------------------------------------------------------ fotogramas

@ffmpeg
def test_localiza_la_ventana_del_incidente(analisis):
    a = analisis
    assert a.ventana is not None, "no se localizo ninguna ventana de incidente"
    ini, fin = a.ventana
    assert fin > ini
    assert len(a.finos) >= 3


@ffmpeg
def test_la_ventana_cubre_el_contacto(analisis):
    """El fallo medido: centrar la ventana en el pico de movimiento dejaba el contacto fuera.

    El pico de diferencia de pixeles esta en la aproximacion (los coches van rapido), no en el golpe.
    En el video de prueba el contacto esta al 70 % de los fotogramas.
    """
    a = analisis
    contacto = a.duracion * 0.7
    ini, fin = a.ventana
    assert ini <= contacto <= fin, f"el contacto ({contacto:.2f}s) queda fuera de {a.ventana}"
    # Y ademas hay un fotograma razonablemente cerca del contacto, no solo dentro del intervalo.
    mas_cerca = min(abs(f.t - contacto) for f in a.finos)
    assert mas_cerca <= 0.25, f"el fotograma mas cercano al contacto esta a {mas_cerca:.2f}s"


@ffmpeg
def test_localizar_no_gasta_tokens(analisis):
    """El sentido de la pasada gruesa: encontrar el incidente es gratis."""
    a = analisis
    assert a.coste_local == 0
    assert len(a.gruesos) == 24


@ffmpeg
def test_extrae_cerca_del_final_sin_fallar(analisis):
    """Pedir un fotograma pegado al final de un video FALLA de verdad en ffmpeg."""
    assert analisis.gruesos[-1].t <= analisis.duracion


def test_deduplicar_quita_identicos():
    """Enviar dos veces la misma imagen cuesta tokens y no aporta informacion."""
    fps = [
        F.Fotograma(Path("a.png"), 0.0, 0.0),
        F.Fotograma(Path("b.png"), 0.1, 0.0),   # identico al anterior
        F.Fotograma(Path("c.png"), 0.2, 0.5),
        F.Fotograma(Path("d.png"), 0.3, 0.0),   # identico al anterior
        F.Fotograma(Path("e.png"), 0.4, 0.3),
    ]
    unicos = F.deduplicar(fps)
    assert [f.ruta.name for f in unicos] == ["a.png", "c.png", "e.png"]


def test_movimiento_cero_entre_imagenes_iguales(tmp_path):
    from PIL import Image

    ruta = tmp_path / "x.png"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(ruta)
    otra = tmp_path / "y.png"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(otra)
    distinta = tmp_path / "z.png"
    Image.new("RGB", (64, 64), (250, 250, 250)).save(distinta)

    m = F.movimiento_entre([ruta, otra, distinta])
    assert m[0] == 0.0
    assert m[1] == pytest.approx(0.0)  # identicas
    assert m[2] > 10                  # muy distintas


@ffmpeg
def test_clave_de_cache_es_estable(video, tmp_path):
    assert F.clave_de_cache(video) == F.clave_de_cache(video)
    otra = tmp_path / "otro.mp4"
    otra.write_bytes(video.read_bytes() + b"x")
    assert F.clave_de_cache(otra) != F.clave_de_cache(video)


# ------------------------------------------------------------------ vision

class RespuestaFalsa:
    def __init__(self, status: int, cuerpo: dict):
        self.status_code = status
        self._cuerpo = cuerpo
        self.text = str(cuerpo)[:200]

    def json(self) -> dict:
        return self._cuerpo


def _respuesta(texto: str, tokens_in: int = 900, tokens_out: int = 300, finish: str = "stop") -> RespuestaFalsa:
    return RespuestaFalsa(
        200,
        {
            "choices": [{"message": {"content": texto, "reasoning_content": ""}, "finish_reason": finish}],
            "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out},
        },
    )


def _respuesta_vacia(tokens_out: int = 4000) -> RespuestaFalsa:
    """El caso medido: HTTP 200, sin contenido, presupuesto entero gastado razonando."""
    return RespuestaFalsa(
        200,
        {
            "choices": [
                {"message": {"content": "", "reasoning_content": "x" * 5000}, "finish_reason": "length"}
            ],
            "usage": {"prompt_tokens": 900, "completion_tokens": tokens_out},
        },
    )


@pytest.fixture
def modelo_falso(monkeypatch):
    monkeypatch.setattr(
        V, "resolve", lambda role, model=None, provider=None: ResolvedModel(
            role="vision", provider="opencode", model=model or "minimax-m3",
            base_url="https://ejemplo/v1", key_env="OPENCODE_API_KEY", source="test",
        )
    )
    monkeypatch.setenv("OPENCODE_API_KEY", "x")


def _fotogramas(tmp_path, n=3):
    from PIL import Image

    salida = []
    for i in range(n):
        r = tmp_path / f"f{i}.png"
        Image.new("RGB", (32, 18), (i * 40, 50, 60)).save(r)
        salida.append(F.Fotograma(r, float(i) * 0.1, 0.2))
    return salida


def test_respuesta_vacia_es_error_no_observacion(tmp_path, monkeypatch, modelo_falso):
    """EL TEST IMPORTANTE: no contestar no es lo mismo que no encontrar nada.

    Si esto falla, el sistema puede decir "no se aprecia contacto" sin haber mirado la imagen.
    """
    presupuestos: list[int] = []

    def falso_post(url, headers=None, json=None, timeout=None):
        presupuestos.append(json["max_tokens"])
        return _respuesta_vacia(json["max_tokens"])

    monkeypatch.setattr(V.requests, "post", falso_post)

    with pytest.raises(V.FalloVision) as exc:
        V.analizar(_fotogramas(tmp_path))
    assert "no devolvio respuesta" in str(exc.value)
    # Y el presupuesto se DOBLA antes de rendirse: el modelo se quedo sin margen razonando.
    assert presupuestos == [V.PRESUPUESTO_INICIAL, V.PRESUPUESTO_INICIAL * 2]


def test_cambia_al_modelo_de_respaldo(tmp_path, monkeypatch, modelo_falso):
    """Si el principal no contesta, se prueba el respaldo antes de rendirse."""
    modelos: list[str] = []

    def falso_post(url, headers=None, json=None, timeout=None):
        modelos.append(json["model"])
        if json["model"] == "principal":
            return _respuesta_vacia()
        return _respuesta('{"resumen": "dos coches, contacto leve", "contacto": true}')

    monkeypatch.setattr(V.requests, "post", falso_post)

    obs = V.analizar(_fotogramas(tmp_path), modelo="principal", modelo_respaldo="respaldo")
    assert obs.modelo == "respaldo"
    assert obs.datos.contacto is True
    assert "principal" in set(modelos) and "respaldo" in set(modelos)
    # Los intentos fallidos se cuentan: se pagan.
    assert obs.intentos == 3


def test_observacion_correcta_y_categoria(tmp_path, monkeypatch, modelo_falso):
    texto = (
        '{"resumen": "El coche rojo se cierra sobre el azul y hay contacto en la rueda trasera", '
        '"contacto": true, "instante_contacto": 1.4, "coches_implicados": ["rojo", "azul"], '
        '"maniobra": "cambio de trayectoria", "posible_responsable": "rojo", '
        '"no_determinable": "la intencion del piloto"}'
    )
    monkeypatch.setattr(V.requests, "post", lambda *a, **k: _respuesta(texto))

    obs = V.analizar(_fotogramas(tmp_path))
    assert obs.estructurado
    assert obs.datos.contacto is True
    assert obs.datos.instante_contacto == 1.4
    assert obs.datos.no_determinable  # el campo que declara los limites es obligatorio
    assert obs.categoria == "causing_a_collision"  # el texto menciona el contacto
    assert obs.coste_usd is not None


def test_extrae_json_con_vallas_y_prosa():
    """El modelo devuelve a veces markdown o prosa antes del JSON; eso no puede romper el analisis."""
    datos, ok = V._extraer_json('```json\n{"resumen": "x", "contacto": false}\n```')
    assert ok and datos.resumen == "x"

    datos, ok = V._extraer_json('Let me analyze the sequence:\n{"resumen": "y", "contacto": true}\nDone.')
    assert ok and datos.contacto is True


def test_texto_no_json_se_conserva_sin_romper():
    """Una respuesta en prosa sigue siendo informacion: no se descarta, se marca como no estructurada."""
    datos, ok = V._extraer_json("No puedo determinar si hubo contacto con estas imagenes.")
    assert not ok
    assert "No puedo determinar" in datos.resumen


def test_modelo_sin_precio_avisa_en_vez_de_reportar_cero(tmp_path, monkeypatch, modelo_falso):
    """Un modelo sin precio que reporta coste 0 en silencio es la peor forma de medir."""
    monkeypatch.setattr(V.requests, "post", lambda *a, **k: _respuesta('{"resumen": "x", "contacto": true}'))
    monkeypatch.setattr(V, "estimate_cost_usd", lambda *a, **k: None)

    obs = V.analizar(_fotogramas(tmp_path), modelo="sin-precio")
    assert obs.coste_usd is None
    assert any("tabla de precios" in a for a in obs.avisos)


def test_presupuesto_agotado_aborta_antes_de_llamar(tmp_path, monkeypatch, modelo_falso):
    """Un techo de gasto que solo se comprueba DESPUES de gastar no es un techo."""
    llamadas = []

    def falso_post(url, headers=None, json=None, timeout=None):
        llamadas.append(1)
        return _respuesta_vacia()

    monkeypatch.setattr(V.requests, "post", falso_post)
    presupuesto = V.Presupuesto(max_llamadas=1, max_usd=0.0)

    with pytest.raises(V.FalloVision):
        V.analizar(_fotogramas(tmp_path), presupuesto=presupuesto)
    assert len(llamadas) == 0, "no deberia haber llamado con el presupuesto ya agotado"


def test_sin_fotogramas_es_error(tmp_path, modelo_falso):
    with pytest.raises(V.FalloVision):
        V.analizar([])


# --------------------------------------------------------------------------- #
# Hito 3.14: aprobacion humana real (HITL) del expediente
# --------------------------------------------------------------------------- #

def _expediente_minimo(clave="test-clave", sancion="NO DECIDIBLE con el video") -> dict:
    """Expediente minimo, en la forma que escribe `case_file.guardar` (como_dict)."""
    return {
        "clave": clave,
        "video": "incidente.mp4",
        "categoria": None,
        "sancion_propuesta": sancion,
        "articulos": [],
        "decision_humana": None,
        "aprobado_por": None,
    }


def test_hitl_del_expediente_para_y_firma_con_la_decision(tmp_path):
    """Mecanismo completo: interrupt -> Command(resume) -> expediente firmado.

    Se prueba el flujo real (iniciar/firmar sobre `aprobacion`), con checkpointer en
    tmp_path para no tocar el fichero de produccion y sin red ni LLM.
    """
    import src.project3_forensic_steward.aprobacion as aprob

    grafo = aprob.construir_grafo(aprob.make_checkpointer(str(tmp_path / "apro.sqlite")))

    # 1) Arranca el firmado: el grafo se para y deja la propuesta pendiente.
    _, pendiente = aprob.iniciar(_expediente_minimo(), "hitl-exp-test", graph=grafo)
    assert pendiente is not None
    assert pendiente["type"] == "revision_expediente"
    assert "approve" in pendiente["opciones"] and "edit" in pendiente["opciones"]
    assert "NO DECIDIBLE" in pendiente["sancion_propuesta"]

    # 2) El comisario firma: el grafo reanuda y el expediente queda firmado.
    firmado = aprob.firmar(
        "hitl-exp-test", "approve", firmado_por="M. García", graph=grafo
    )
    assert firmado["decision_humana"] == "approve"
    assert firmado["aprobado_por"] == "M. García"
    assert "firmado_en" in firmado
    assert firmado["que_cambio"] == []  # aprobar sin corregir: no hay delta


def test_el_comisario_puede_corregir_la_sancion_y_queda_registrado(tmp_path):
    """'edit' con sancion corregida: el humano manda y el cambio queda trazado."""
    import src.project3_forensic_steward.aprobacion as aprob

    grafo = aprob.construir_grafo(aprob.make_checkpointer(str(tmp_path / "apro.sqlite")))
    original = _expediente_minimo()
    aprob.iniciar(original, "hitl-edit", graph=grafo)
    firmado = aprob.firmar(
        "hitl-edit",
        "edit",
        firmado_por="J. Ruiz",
        sancion_corregida="No procede sancion (incidente de carrera)",
        graph=grafo,
    )
    assert firmado["decision_humana"] == "edit"
    assert firmado["sancion_propuesta"] == "No procede sancion (incidente de carrera)"
    assert "sancion corregida por el humano" in firmado["que_cambio"]


def test_rechazo_deja_el_expediente_devuelto_con_su_motivo(tmp_path):
    import src.project3_forensic_steward.aprobacion as aprob

    grafo = aprob.construir_grafo(aprob.make_checkpointer(str(tmp_path / "apro.sqlite")))
    original = _expediente_minimo()
    aprob.iniciar(original, "hitl-reject", graph=grafo)
    firmado = aprob.firmar(
        "hitl-reject", "reject", firmado_por="A. Serrano", comentario="falta otra camara", graph=grafo
    )
    assert firmado["decision_humana"] == "reject"
    assert firmado["comentario_comisario"] == "falta otra camara"
    assert any("rechazado" in c for c in firmado["que_cambio"])


def test_el_mismo_thread_reanuda_su_expediente_y_no_otro(tmp_path):
    """Cada thread_id es un expediente: firmar uno no toca el otro."""
    import src.project3_forensic_steward.aprobacion as aprob

    grafo = aprob.construir_grafo(aprob.make_checkpointer(str(tmp_path / "apro.sqlite")))
    aprob.iniciar(_expediente_minimo(clave="a"), "hitl-a", graph=grafo)
    aprob.iniciar(_expediente_minimo(clave="b"), "hitl-b", graph=grafo)
    firmado_b = aprob.firmar("hitl-b", "approve", firmado_por="C. Vidal", graph=grafo)
    assert firmado_b["clave"] == "b"
    assert firmado_b["aprobado_por"] == "C. Vidal"


# --------------------------------------------------------------------------- #
# render_firma: la seccion de firma del markdown (pendiente vs firmada)
# --------------------------------------------------------------------------- #

def test_render_firma_pendiente_cuando_no_hay_decision():
    from src.project3_forensic_steward.case_file import render_firma

    lineas = render_firma({"decision_humana": None})
    assert lineas and "Pendiente de revisión" in lineas[0]


def test_render_firma_aprobada_no_menciona_correccion():
    from src.project3_forensic_steward.case_file import render_firma

    lineas = render_firma({
        "decision_humana": "approve",
        "aprobado_por": "M. García",
        "que_cambio": [],
    })
    texto = "\n".join(lineas)
    assert "Decisión:** approve" in texto
    assert "M. García" in texto
    assert "corrigió" not in texto


def test_render_firma_edit_muestra_quien_cuando_y_que_cambio():
    from src.project3_forensic_steward.case_file import render_firma

    lineas = render_firma({
        "decision_humana": "edit",
        "aprobado_por": "J. Ruiz",
        "comentario_comisario": "sin otra camara",
        "que_cambio": ["sancion corregida por el humano"],
        "sancion_corregida": "No procede sancion",
        "sancion_propuesta": "No procede sancion",
        "firmado_en": "2026-10-10T19:00:00+00:00",
    })
    texto = "\n".join(lineas)
    assert "corrigió la propuesta del sistema" in texto
    assert "J. Ruiz" in texto and "2026-10-10T19:00:00" in texto
    assert "Qué cambió respecto a la propuesta automática" in texto
    assert "Nueva sanción" in texto
