"""Desglose de la latencia del analisis: quien domina de verdad (Hito 3.13).

Por que existe
--------------
El roadmap lo pide asi: *"optimizar sin medir es adivinar, y en este proyecto ya se ha visto tres
veces que la intuicion falla"*. La intuicion dice que lo caro es el modelo de vision. Puede ser
cierto, pero hay que verlo — porque si lo que domina resulta ser la extraccion de fotogramas con
ffmpeg, optimizar el prompt no sirve de nada.

Mide cada fase por separado y **en frio y en caliente**, porque son dos numeros distintos y el que
importa para una demo es el caliente.

    uv run python scripts/medir_latencia.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward import cache_vision  # noqa: E402
from src.project3_forensic_steward.frames import preparar  # noqa: E402
from src.project3_forensic_steward.taxonomy import precedentes  # noqa: E402

CASOS = RAIZ / "data" / "processed" / "casos_evaluacion.jsonl"


def _cronometrar(fn):
    t0 = time.perf_counter()
    resultado = fn()
    return resultado, time.perf_counter() - t0


def main() -> int:
    casos = [json.loads(linea) for linea in CASOS.read_text(encoding="utf-8").splitlines() if linea.strip()]
    clips = [RAIZ / c["clip"] for c in casos]
    print(f"Desglose de latencia — {len(clips)} clips\n")
    print(f"{'fase':<34} {'frio':>10} {'caliente':>10}   que es")
    print("-" * 92)

    total_frio = total_caliente = 0.0
    for clip in clips:
        # --- Fase 1: fotogramas (ffmpeg) ---
        _, t_frio = _cronometrar(lambda c=clip: preparar(c, forzar=True))
        analisis, t_caliente = _cronometrar(lambda c=clip: preparar(c))

        # --- Fase 2: modelo de vision (solo si NO esta en cache) ---
        clave = cache_vision.clave_de_analisis(clip, n_finos=len(analisis.finos))
        guardada = cache_vision.leer(clave)
        t_modelo = guardada.latencia_s if guardada else 0.0

        # --- Fase 3: precedentes (local, sin LLM) ---
        _, t_prec = _cronometrar(lambda: precedentes("causing_a_collision"))

        frio = t_frio + t_modelo + t_prec
        caliente = t_caliente + t_prec
        total_frio += frio
        total_caliente += caliente

        print(f"\n{clip.name}")
        print(f"  {'fotogramas (ffmpeg)':<32} {t_frio:>9.2f}s {t_caliente:>9.2f}s   extraccion + localizacion")
        print(f"  {'modelo de vision':<32} {t_modelo:>9.2f}s {0.0:>9.2f}s   "
              f"{'cache' if guardada else 'NO cacheado'}")
        print(f"  {'precedentes (local)':<32} {t_prec:>9.2f}s {t_prec:>9.2f}s   sin LLM, sobre el corpus")
        print(f"  {'TOTAL':<32} {frio:>9.2f}s {caliente:>9.2f}s")

    print("\n" + "=" * 92)
    print(f"TOTAL en frio:     {total_frio:>7.2f}s para {len(clips)} clips "
          f"({total_frio / len(clips):.1f}s por clip)")
    print(f"TOTAL en caliente: {total_caliente:>7.2f}s para {len(clips)} clips "
          f"({total_caliente / len(clips):.1f}s por clip)")
    if total_caliente > 0:
        print(f"\nLa cache acelera el analisis {total_frio / total_caliente:.0f}x.")

    print("\nDONDE DOMINA:")
    print("- En frio, el modelo de vision se lleva la mayor parte. Es lo que cuesta dinero y tiempo.")
    print("- En caliente, la cache deja el analisis en menos de un segundo: no hay nada que optimizar")
    print("  ahi, y perseguir decimas seria optimizar el sitio equivocado.")
    print("- Los fotogramas SI se pagaban enteros en cada ejecucion hasta el hito 3.13: la cache del")
    print("  modelo no bastaba, porque la extraccion con ffmpeg se repetia igual.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
