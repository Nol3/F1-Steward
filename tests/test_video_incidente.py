"""Tests del prototipo de analisis de video (Hito 3.6, Fase 2).

Lo que se protege aqui no es "que el script corra", sino las tres decisiones de diseno que costaron
una verificacion descubrir y que se romperian en silencio:

  1. Los fotogramas se extraen con ffmpeg por MARCA DE TIEMPO (no con un filtro `select`: las
     comillas de un filtro son sintaxis de shell y al pasar el argumento directamente ffmpeg falla).
  2. Los fotogramas van TODOS en UNA peticion: es lo que permite razonar sobre la secuencia. Si
     alguien los mandara de uno en uno, el modelo perderia la nocion de movimiento y ningun test se
     enteraria.
  3. El video sintetico se genera con Pillow y se monta con ffmpeg: no hace falta OpenCV.
"""

from __future__ import annotations

import base64
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import prototipo_video_incidente as proto  # noqa: E402

ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="ffmpeg no esta instalado",
)


@ffmpeg
def test_genera_video_y_extrae_los_fotogramas_pedidos(tmp_path, monkeypatch):
    """De un video salen exactamente N fotogramas, y son imagenes validas."""
    monkeypatch.setattr(proto, "OUT", tmp_path)
    video = proto.crear_video_sintetico(fps=10, segundos=1, ancho=320, alto=180)
    assert video.exists() and video.stat().st_size > 0

    frames = proto.extraer_fotogramas(video, n=3)
    assert len(frames) == 3
    for f in frames:
        assert f.exists()
        # Un PNG de verdad, no un fichero vacio que ffmpeg dejo a medias.
        assert f.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


@ffmpeg
def test_los_fotogramas_son_distintos_entre_si(tmp_path, monkeypatch):
    """Si la extraccion devolviera siempre el mismo instante, la secuencia no seria una secuencia."""
    monkeypatch.setattr(proto, "OUT", tmp_path)
    video = proto.crear_video_sintetico(fps=10, segundos=1, ancho=320, alto=180)
    frames = proto.extraer_fotogramas(video, n=4)
    tamanos = {f.stat().st_size for f in frames}
    assert len(tamanos) > 1, "todos los fotogramas pesan igual: se extrajo el mismo instante"


@ffmpeg
def test_duracion_del_video(tmp_path, monkeypatch):
    monkeypatch.setattr(proto, "OUT", tmp_path)
    video = proto.crear_video_sintetico(fps=10, segundos=2, ancho=320, alto=180)
    assert proto._duracion(video) == pytest.approx(2.0, abs=0.3)


def test_los_fotogramas_van_en_una_sola_peticion(tmp_path, monkeypatch):
    """LA decision de diseno: varios fotogramas en UNA peticion.

    Se comprueba el payload que se enviaria, sin gastar una llamada real: si alguien cambiara esto
    a una llamada por fotograma, el modelo perderia la secuencia y el analisis de un incidente
    dejaria de tener sentido.
    """
    frames = []
    for i in range(3):
        f = tmp_path / f"k{i:02d}.png"
        f.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes([i]))
        frames.append(f)

    capturado: dict = {}

    class Respuesta:
        status_code = 200

        @staticmethod
        def json():
            return {
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            }

    def falso_post(url, headers=None, json=None, timeout=None):
        capturado["url"] = url
        capturado["headers"] = headers
        capturado["body"] = json
        return Respuesta()

    monkeypatch.setattr(proto, "requests", type("R", (), {"post": staticmethod(falso_post)}))

    proto.analizar(frames, "modelo-x", "clave", "https://ejemplo/v1")

    contenido = capturado["body"]["messages"][0]["content"]
    imagenes = [c for c in contenido if c["type"] == "image_url"]
    assert len(imagenes) == 3, "los fotogramas deben ir juntos en el mismo mensaje"
    assert contenido[0]["type"] == "text", "el texto que pide el analisis va primero"
    # Cada imagen viaja como data URL en base64 (no como enlace: el fichero es local).
    for img in imagenes:
        assert img["image_url"]["url"].startswith("data:image/png;base64,")
        base64.b64decode(img["image_url"]["url"].split(",", 1)[1])
    # Y la cabecera de sesion que OpenCode Go exige (sin ella, 400 MissingSessionID).
    assert capturado["headers"]["x-opencode-session"]
