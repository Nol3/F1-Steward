"""Tests de "una prueba por afirmacion" (Hito 3.12).

Lo que se protege aqui
----------------------
Que el informe pueda ser **auditado**, no solo creido. Es el hermano de `verify_citations` para las
imagenes: si el sistema afirma "en t=14.90 el coche aparece cruzado", tiene que haber un fotograma en
ese instante — y si no lo hay, el informe lo dice.

El fallo que esto evita es el mas caro de todos en este proyecto: **una afirmacion que parece
respaldada por una imagen y no lo esta**. Es la version visual de "una respuesta incorrecta con la
misma apariencia que una correcta".
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import frames as F  # noqa: E402
from src.project3_forensic_steward import vision as V  # noqa: E402
from src.project3_forensic_steward.pruebas import (  # noqa: E402
    instantes_citados,
    resumen_pruebas,
    verify_frame_claims,
)


def _fotogramas(instantes: list[float]) -> list[F.Fotograma]:
    return [F.Fotograma(Path(f"f{i}.png"), t, 0.0) for i, t in enumerate(instantes)]


def _obs(**campos) -> V.Observacion:
    return V.Observacion(
        datos=V.ObservacionEstructurada(**campos), categoria=None, modelo="m",
        tokens_in=0, tokens_out=0, coste_usd=None, intentos=1,
        finish_reason="stop", latencia_s=0.0, estructurado=True,
    )


# ---------------------------------------------------------------------------------------------
# Extraer los instantes del texto
# ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("En t=14.90 el coche aparece cruzado", [14.9]),
        ("entre t=14.90-15.60 se solapan", [14.9, 15.6]),
        ("a las 17,00 el coche esta fuera", [17.0]),          # coma decimal (espanol)
        ("t = 8.76 muy proximos", [8.76]),                     # espacios alrededor del igual
        ("sin ningun instante", []),
        ("el coche 43 se cruza", []),                          # un dorsal NO es un instante
    ],
)
def test_los_instantes_se_extraen_del_texto(texto, esperado):
    """Un dorsal ("43") no puede confundirse con un instante: el patron exige decimales."""
    assert instantes_citados(texto) == pytest.approx(esperado)


# ---------------------------------------------------------------------------------------------
# Sustentada o no
# ---------------------------------------------------------------------------------------------

def test_una_afirmacion_con_fotograma_en_su_instante_esta_sustentada():
    obs = _obs(indicios=["En t=14.90 el coche negro aparece muy cerca y en angulo"])
    afirmaciones = verify_frame_claims(obs, _fotogramas([14.20, 14.90, 15.60]))
    assert len(afirmaciones) == 1
    assert afirmaciones[0].sustentada is True
    assert afirmaciones[0].fotograma == pytest.approx(14.90)


def test_una_afirmacion_que_cita_un_instante_sin_fotograma_NO_esta_sustentada():
    """El caso que da sentido a todo esto: el modelo cita un instante que no se le envio.

    Puede ser un desliz de redondeo o algo peor. En cualquier caso el informe tiene que decirlo, no
    darlo por bueno.
    """
    obs = _obs(indicios=["En t=7.33 se ve el impacto"])
    afirmaciones = verify_frame_claims(obs, _fotogramas([0.0, 5.0, 10.0]))
    assert afirmaciones[0].sustentada is False
    assert afirmaciones[0].veredicto == "NO SUSTENTADA"


def test_una_afirmacion_sin_instante_se_marca_como_tal_y_no_como_falsa():
    """No citar un instante NO es lo mismo que citar uno que no existe.

    Confundirlos seria castigar al sistema por no dar una precision que nadie le pidio.
    """
    obs = _obs(indicios=["Se aprecian restos en la pista"])
    afirmaciones = verify_frame_claims(obs, _fotogramas([0.0, 1.0, 2.0]))
    assert afirmaciones[0].sustentada is False
    assert afirmaciones[0].veredicto == "sin instante citado"
    assert afirmaciones[0].instantes == []


def test_un_rango_se_sustenta_si_UNO_de_sus_extremos_tiene_fotograma():
    """El modelo suele dar un rango ("entre t=14.90 y 15.60"). Exigir los dos extremos seria
    demasiado estricto para lo que el sistema promete."""
    obs = _obs(indicios=["entre t=14.90 y 15.60 el coche se solapa"])
    afirmaciones = verify_frame_claims(obs, _fotogramas([0.0, 14.90, 20.0]))
    assert afirmaciones[0].sustentada is True


def test_el_contacto_declarado_es_una_afirmacion_mas():
    """Es la afirmacion mas fuerte del informe, asi que tambien tiene que tener su fotograma."""
    obs = _obs(contacto=True, instante_contacto=1.50)
    afirmaciones = verify_frame_claims(obs, _fotogramas([0.0, 1.50, 3.0]))
    assert afirmaciones[0].origen == "contacto"
    assert afirmaciones[0].sustentada is True


def test_sin_fotogramas_no_hay_nada_que_comprobar():
    """Sin imagenes no se puede sustentar nada, y no se inventa un veredicto."""
    assert verify_frame_claims(_obs(indicios=["algo"]), []) == []


def test_las_etiquetas_derivadas_no_cuentan_como_afirmaciones_del_modelo():
    """`vision.py` suma a `indicios` las consecuencias que `taxonomy` deduce de la prosa.

    Esas NO son afirmaciones sobre un instante: son senales detectadas en un texto. Contarlas como
    "no sustentadas" llenaba el informe de reproches a afirmaciones que el modelo nunca hizo
    (medido con el caso A real: 6 de 9 filas de la tabla eran etiquetas derivadas).

    El test usa una etiqueta real del vocabulario de `taxonomy` ("polvo o humo"), no una inventada:
    si el vocabulario cambia, esto tiene que fallar para que alguien lo mire.
    """
    obs = _obs(
        resumen="Se ve polvo en la pista y un coche cruzado",
        indicios=["En t=1.00 hay contacto", "polvo o humo"],
    )
    afirmaciones = verify_frame_claims(obs, _fotogramas([0.0, 1.0, 2.0]))
    textos = [a.texto for a in afirmaciones]

    assert "polvo o humo" not in textos, "una etiqueta derivada no es una afirmacion del modelo"
    assert "En t=1.00 hay contacto" in textos, "la afirmacion del modelo SI tiene que comprobarse"


# ---------------------------------------------------------------------------------------------
# El resumen que va al informe
# ---------------------------------------------------------------------------------------------

def test_el_resumen_cuenta_las_tres_categorias_por_separado():
    obs = _obs(
        instante_contacto=1.0,
        indicios=["En t=1.00 contacto", "Se ven restos", "En t=99.0 algo imposible"],
    )
    afirmaciones = verify_frame_claims(obs, _fotogramas([0.0, 1.0, 2.0]))
    cuenta = resumen_pruebas(afirmaciones)

    assert cuenta["total"] == 4
    assert cuenta["sustentadas"] == 2          # el contacto y el indicio con fotograma
    assert cuenta["no_sustentadas"] == 2
    assert cuenta["sin_instante_citado"] == 1  # "Se ven restos"
    assert cuenta["sustentadas"] + cuenta["no_sustentadas"] == cuenta["total"]


# ---------------------------------------------------------------------------------------------
# Y en el informe
# ---------------------------------------------------------------------------------------------

def test_el_expediente_dice_cuantas_afirmaciones_tienen_fotograma(tmp_path):
    """El numero tiene que llegar al informe: es lo que permite auditarlo sin ver el video."""
    from PIL import Image

    from src.project3_forensic_steward.case_file import (
        Expediente,
        guardar,
        tira_de_fotogramas,
    )

    fotos = []
    for i, t in enumerate([0.0, 1.0, 2.0]):
        ruta = tmp_path / f"f{i}.png"
        Image.new("RGB", (320, 180), (i * 60, 40, 90)).save(ruta)
        fotos.append(F.Fotograma(ruta, t, 0.2))

    obs = _obs(contacto=True, instante_contacto=1.0,
               indicios=["En t=1.00 hay contacto", "En t=99.0 algo imposible"])
    analisis = F.Analisis(video=tmp_path / "v.mp4", duracion=9.0, ventana=(0.0, 2.0),
                          clave="k", finos=fotos)
    tira = tira_de_fotogramas(fotos, destino=tmp_path / "tira.png", contacto=1.0)
    exp = Expediente(video=tmp_path / "v.mp4", analisis=analisis, observacion=obs, tira=tira)
    md, _ = guardar(exp, destino=tmp_path / "exp")

    texto = md.read_text(encoding="utf-8")
    assert "Prueba por afirmacion" in texto
    assert "2 de 3" in texto, "el contacto y un indicio tienen fotograma; el otro no"
    assert "NO SUSTENTADA" in texto, "la afirmacion sin fotograma tiene que quedar marcada"
