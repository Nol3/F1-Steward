"""Comprueba EMPIRICAMENTE el suelo de facturacion de las imagenes (Hito 3.13, punto D-4).

Que mide y por que hace falta
-----------------------------
Los proveedores facturan las imagenes por megapixel y **redondean hacia arriba**: si el minimo es
~0,23 MP, enviar 320x180 (0,06 MP) cuesta lo MISMO que enviar 640x360 (0,23 MP). Bajar la resolucion
por debajo del suelo no ahorra nada: solo pierde detalle.

`frames.py` ya declara que `RESOLUCION_TRABAJO` (640x360) es el suelo, con una medicion previa hecha
con **4 imagenes**. Pero el pipeline hoy envia **7-12**, asi que esa medicion **esta caducada** — y este
proyecto ya se ha comido una vez un numero medido que dejo de ser cierto sin avisar (el coste por
analisis, BUG-037). Este script la rehace con la configuracion real.

Mide lo unico que importa para facturar: **los tokens de ENTRADA que el proveedor cobra**, no los
pixeles que se envian.

    uv run python scripts/medir_suelo_facturacion.py
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import base64  # noqa: E402

import requests  # noqa: E402

from src.common.llm import resolve  # noqa: E402
from src.project3_forensic_steward.frames import extraer_en  # noqa: E402
from src.project3_forensic_steward.vision import _cabeceras  # noqa: E402

CLIP = RAIZ / "data" / "incidentes" / "caso_C_antonelli_12.mp4"

# Las resoluciones a comparar, de mayor a menor. Si el suelo existe, las pequenas facturan igual.
RESOLUCIONES = [
    ((1280, 720), "1x completo"),
    ((640, 360), "el que se usa (suelo declarado)"),
    ((320, 180), "la mitad"),
    ((160, 90), "un cuarto"),
]
N_FOTOGRAMAS = 7  # los que envia hoy el pipeline en un clip corto


def main() -> int:
    if not CLIP.exists():
        print(f"falta el clip de prueba: {CLIP}")
        return 1

    resuelto = resolve("vision")
    print(f"modelo de vision: {resuelto.model}")
    print(f"clip: {CLIP.name} | {N_FOTOGRAMAS} fotogramas por prueba\n")
    print(f"{'resolucion':<22} {'MP':>7} {'tokens ENTRADA':>15} {'vs suelo':>10}")
    print("-" * 60)

    marcas = [0.5 + i * 1.2 for i in range(N_FOTOGRAMAS)]
    resultados: dict[str, int] = {}

    for (ancho, alto), etiqueta in RESOLUCIONES:
        fotos = extraer_en(CLIP, marcas, resolucion=(ancho, alto))
        # Se llama al endpoint DIRECTAMENTE y no con `_una_llamada`: esa funcion exige que el modelo
        # termine de responder, y aqui **no hace falta la respuesta**, solo el `usage` — que el
        # proveedor factura igual. Pedir la respuesta completa costaria ~100 s y miles de tokens de
        # salida por prueba para medir un numero que ya viene en la respuesta truncada.
        contenido = [{"type": "text", "text": "Describe brevemente."}]
        for f in fotos:
            b64 = base64.b64encode(f.ruta.read_bytes()).decode("ascii")
            contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

        respuesta = requests.post(
            f"{resuelto.base_url.rstrip('/')}/chat/completions",
            # `sesion` es OBLIGATORIA en este proveedor: sin `x-opencode-session` da HTTP 400.
            headers=_cabeceras(resuelto, "suelo-facturacion"),
            json={
                "model": resuelto.model,
                "messages": [{"role": "user", "content": contenido}],
                "max_tokens": 16,
            },
            timeout=120,
        )
        if respuesta.status_code != 200:
            print(f"{ancho}x{alto:<16} {'-':>7} {'FALLO':>15}   HTTP {respuesta.status_code}: {respuesta.text[:80]}")
            continue
        uso = (respuesta.json().get("usage") or {})
        entrada = uso.get("prompt_tokens")
        if not entrada:
            print(f"{ancho}x{alto:<16} {'-':>7} {'SIN USO':>15}   el proveedor no informo de los tokens")
            continue
        mp = ancho * alto / 1e6
        resultados[f"{ancho}x{alto}"] = entrada
        print(f"{f'{ancho}x{alto}':<22} {mp:>7.4f} {entrada:>15} {'':>10}   {etiqueta}")

    if len(resultados) < 2:
        print("\nNO HAY DATOS: menos de dos resoluciones midieron. Esto no es un resultado, es una averia.")
        return 1

    suelo = resultados.get("640x360")
    print("\n" + "=" * 60)
    if suelo is None:
        print("no se pudo medir la resolucion de trabajo; no se puede concluir nada")
        return 1

    print("CONCLUSION")
    print(f"- 640x360 (el suelo declarado) factura {suelo} tokens de entrada.")
    for clave, valor in resultados.items():
        if clave == "640x360":
            continue
        diff = valor - suelo
        if diff > 0:
            print(f"- {clave} factura {valor} ({diff:+d}): **cuesta MAS** y no aporta nada que el "
                  f"suelo no de.")
        elif diff == 0:
            print(f"- {clave} factura {valor} ({diff:+d}): **no ahorra nada**. Enviar menos pixeles "
                  f"NO abarata la llamada; solo pierde detalle.")
        else:
            print(f"- {clave} factura {valor} ({diff:+d}): ahorra {suelo - valor} tokens — y por "
                  f"debajo del suelo es la UNICA forma de ahorrar.")
    print()
    print("Lo que esto NO dice: que 640x360 sea suficiente para VER el incidente. Mide facturacion,")
    print("no calidad. La calidad se mide con el banco de fiabilidad de vision.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
