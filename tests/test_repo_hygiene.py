"""Higiene del repositorio: los ficheros que NO deben versionarse no se versionan.

Que se protege aqui (BUG-020)
----------------------------
Los patrones de `.gitignore` eran de un solo nivel (`data/incidentes/*.mp4`), asi que un fichero una
carpeta mas abajo **no** quedaba ignorado y **se colaron 3 MB de video en el repositorio**. Lo encontro
una revision, no una herramienta — que es justo el tipo de fallo que se repite.

Un glob de un solo nivel parece correcto y no lo es: `*` no cruza `/`. Este test lo comprueba sobre el
fichero real, no sobre un ejemplo.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GITIGNORE = ROOT / ".gitignore"

# Lo que NO puede estar nunca en el repositorio: binarios grandes que se regeneran o se descargan.
PATRONES_DE_MEDIA = ("*.mp4", "*.mov", "*.avi", "*.mkv", "*.webm")


def _lineas() -> list[str]:
    return [linea.strip() for linea in GITIGNORE.read_text(encoding="utf-8").splitlines()
            if linea.strip() and not linea.strip().startswith("#")]


def test_los_patrones_de_media_cruzan_subcarpetas():
    """BUG-020: un glob de un solo nivel deja pasar los ficheros anidados.

    `data/incidentes/*.mp4` ignora `data/incidentes/x.mp4` y **no** `data/incidentes/sub/x.mp4`.
    Se exige `**` en todos los patrones de media.
    """
    sospechosos = []
    for linea in _lineas():
        if not any(linea.endswith(p) for p in PATRONES_DE_MEDIA):
            continue
        # Un patron correcto lleva `**/` (o el fichero va en la raiz, que aqui no es el caso).
        if "**/" not in linea:
            sospechosos.append(linea)
    assert not sospechosos, (
        f"estos patrones de .gitignore NO cruzan subcarpetas, asi que un video anidado se "
        f"versionaria (fue BUG-020, 3 MB): {sospechosos}"
    )


@pytest.mark.parametrize("carpeta,ejemplo", [
    ("data/incidentes/control_positivo", "clip.mp4"),
    ("data/incidentes/sprint_singapur", "clip.mp4"),
    ("data/fia_regulations/2026", "seccion.pdf"),
    ("videos/sub", "carrera.mp4"),
])
def test_git_no_versionaria_un_fichero_anidado(carpeta, ejemplo):
    """La comprobacion de verdad: preguntarselo a git, no a una regex.

    Se le pasa la ruta a `git check-ignore`, que aplica las reglas **de verdad** — incluidas las que
    este test no modela (negaciones, orden de las reglas, `.gitignore` anidados).
    """
    ruta = f"{carpeta}/{ejemplo}"
    proceso = subprocess.run(
        ["git", "check-ignore", "-q", ruta], cwd=ROOT, capture_output=True, text=True,
    )
    # exit 0 = ignorado; 1 = NO ignorado; 128 = error de git.
    if proceso.returncode == 128:
        pytest.skip("git no disponible o el directorio no es un repositorio")
    assert proceso.returncode == 0, (
        f"`{ruta}` NO esta ignorado: git lo versionaria. Un binario en el repositorio no se "
        f"desversiona solo porque alguien lo note despues."
    )
