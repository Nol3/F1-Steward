"""Reconstruccion visual de un incidente desde los datos de posicion (Hito 3.2, Fase 2).

Por que existe este modulo
--------------------------
El video de F1 esta protegido por derechos de autor, y las decisiones de la FIA no traen imagenes del
incidente (la unica imagen de cada PDF es el logotipo de cabecera). Sin embargo, **los datos de
posicion son publicos**: con ellos se puede DIBUJAR lo que ocurrio. Es la unica via de tener
"fotogramas de un incidente" que sean originales y legales.

Y es util de verdad: una vista cenital de los dos coches acercandose y cruzandose explica un incidente
mejor que un parrafo.

Lo que la imagen NO puede decir
-------------------------------
Los datos avanzan en saltos de **11,8 m** (medido) y un coche mide 5,6 m. La reconstruccion muestra
las trayectorias y el acercamiento, pero **no puede mostrar un contacto**: entre dos muestras hay mas
distancia que un coche entero. Por eso el pie de la imagen lo dice, y por eso el sistema no afirma
contacto a partir de aqui.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .incidents import ESCALA, RESOLUCION_M, Candidato

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = RAIZ / "data" / "outputs" / "reconstrucciones"

# Colores distinguibles para los coches implicados.
COLORES = ["#e8483f", "#3f7de8", "#f0c020", "#38b06a", "#b04fd0", "#e07830"]
FONDO = (22, 24, 28)
ASFALTO = (58, 62, 70)
TEXTO = (232, 232, 236)
TENUE = (150, 154, 162)


def contorno(sesion, n_puntos: int = 1500) -> np.ndarray:
    """Contorno del circuito (Nx2 en metros), sacado de la vuelta mas rapida.

    No hace falta mapa externo: la vuelta rapida ya describe la pista.
    """
    try:
        vuelta = sesion.laps.pick_fastest()
        tel = vuelta.get_telemetry()
    except Exception:  # noqa: BLE001
        return np.empty((0, 2))
    if tel is None or tel.empty:
        return np.empty((0, 2))
    x = tel["X"].to_numpy(dtype=float) / ESCALA
    y = tel["Y"].to_numpy(dtype=float) / ESCALA
    ok = np.isfinite(x) & np.isfinite(y)
    puntos = np.column_stack([x[ok], y[ok]])
    if len(puntos) > n_puntos:
        idx = np.linspace(0, len(puntos) - 1, n_puntos).astype(int)
        puntos = puntos[idx]
    return puntos


def trazas(
    sesion,
    pilotos: list[str],
    t_ini: float,
    t_fin: float,
    hz: float = 20.0,
) -> dict[str, dict[str, np.ndarray]]:
    """Posiciones interpoladas de los pilotos en una ventana temporal, en metros.

    Se interpola a `hz` para que el dibujo sea fluido, pero eso NO crea informacion: las muestras
    originales estan a 11,8 m y la interpolacion solo rellena entre ellas.
    """
    from .incidents import posiciones as _posiciones

    pos = _posiciones(sesion)
    rejilla = np.arange(t_ini, t_fin, 1.0 / hz)
    salida: dict[str, dict[str, np.ndarray]] = {}
    for piloto in pilotos:
        d = pos.get(str(piloto))
        if d is None or d["t"].size < 2:
            continue
        dentro = (d["t"] >= t_ini - 1) & (d["t"] <= t_fin + 1)
        if dentro.sum() < 2:
            continue
        t, x, y = d["t"][dentro], d["x"][dentro], d["y"][dentro]
        salida[str(piloto)] = {
            "t": rejilla,
            "x": np.interp(rejilla, t, x),
            "y": np.interp(rejilla, t, y),
            "t_real": t,
            "x_real": x,
            "y_real": y,
        }
    return salida


def encuadre(trazas: dict, zoom_m: float | None) -> np.ndarray:
    """Puntos que definen el encuadre: el circuito entero o una ventana alrededor del incidente.

    Medido: con el circuito completo, dos coches a 2,8 m son dos puntos superpuestos y la maniobra no
    se ve. El zoom sobre el incidente es lo que hace legible la reconstruccion.
    """
    puntos = np.vstack([np.column_stack([d["x"], d["y"]]) for d in trazas.values()])
    if not zoom_m:
        return puntos
    centro = puntos.mean(axis=0)
    mitad = zoom_m / 2
    return np.array([centro - mitad, centro + mitad])


class Lienzo:
    """Transforma coordenadas del circuito (metros) a pixeles, conservando la proporcion."""

    def __init__(self, ancho: int, alto: int, margen: int, puntos: np.ndarray):
        self.ancho, self.alto, self.margen = ancho, alto, margen
        if len(puntos) == 0:
            self.escala, self.ox, self.oy = 1.0, 0.0, 0.0
            return
        x0, y0 = puntos.min(axis=0)
        x1, y1 = puntos.max(axis=0)
        util_ancho, util_alto = ancho - 2 * margen, alto - 2 * margen
        self.escala = min(util_ancho / max(x1 - x0, 1), util_alto / max(y1 - y0, 1))
        # Centrado: el dibujo no queda pegado a una esquina.
        self.ox = margen + (util_ancho - (x1 - x0) * self.escala) / 2 - x0 * self.escala
        # La Y se invierte: en pantalla crece hacia abajo y en el circuito hacia arriba.
        self.oy = margen + (util_alto - (y1 - y0) * self.escala) / 2 + y1 * self.escala

    def px(self, x: float, y: float) -> tuple[float, float]:
        return self.ox + x * self.escala, self.oy - y * self.escala


def circulo_incertidumbre(img: Image.Image, lienzo: Lienzo, x: float, y: float, color: str) -> None:
    """Dibuja el circulo de INCERTIDUMBRE de la posicion de un coche.

    Es la anotacion mas honesta que puede llevar esta reconstruccion. Los datos avanzan en saltos de
    11,8 m, asi que la posicion real del coche esta en algun punto de un circulo de ese radio. Dos
    coches con circulos que se solapan **no** demuestran un contacto: demuestran que a esta resolucion
    no se puede saber. Fingir un punto exacto seria mentir con un dibujo.

    Se pinta con transparencia sobre una capa aparte porque en RGB no hay alfa.
    """
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    px, py = lienzo.px(x, y)
    radio = RESOLUCION_M / 2 * lienzo.escala
    rgb = tuple(int(color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    d.ellipse([px - radio, py - radio, px + radio, py + radio], fill=(*rgb, 38), outline=(*rgb, 110), width=1)
    img.paste(Image.alpha_composite(img.convert("RGBA"), capa).convert("RGB"), (0, 0))


def _pie(dibujo: ImageDraw.ImageDraw, ancho: int, alto: int, lineas: list[str]) -> None:
    y = alto - 14 * len(lineas) - 8
    for i, linea in enumerate(lineas):
        dibujo.text((10, y + i * 14), linea, fill=TENUE)


def render(
    sesion,
    candidato: Candidato,
    destino: Path | None = None,
    ventana_s: float = 6.0,
    ancho: int = 1100,
    alto: int = 760,
    zoom_m: float | None = 300.0,
) -> Path:
    """Vista cenital del incidente: contorno, trayectorias de los coches y sus posiciones.

    La ventana se centra en el instante del candidato y se dibuja la trayectoria COMPLETA de la
    ventana, con el punto de partida marcado: asi se ve de donde venian y hacia donde iban.
    """
    SALIDA.mkdir(parents=True, exist_ok=True)
    destino = destino or (SALIDA / f"{candidato.tipo}_{int(candidato.t)}.png")

    t_ini = max(0.0, candidato.t - ventana_s / 2)
    t_fin = candidato.t + ventana_s / 2
    cont = contorno(sesion)
    tr = trazas(sesion, candidato.pilotos, t_ini, t_fin)
    if not tr:
        raise ValueError(f"sin posiciones para {candidato.pilotos} en t={candidato.t}")

    # El encuadre lo definen las TRAYECTORIAS (con zoom), no el circuito entero: con la pista
    # completa los dos coches son un punto y la maniobra no se ve.
    lienzo = Lienzo(ancho, alto, margen=40, puntos=encuadre(tr, zoom_m))

    img = Image.new("RGB", (ancho, alto), FONDO)
    d = ImageDraw.Draw(img)

    # Contorno del circuito (puede salirse del lienzo: con zoom solo interesa el tramo cercano).
    if len(cont) > 1:
        d.line([lienzo.px(x, y) for x, y in cont] + [lienzo.px(*cont[0])], fill=ASFALTO, width=9)
        d.line([lienzo.px(x, y) for x, y in cont] + [lienzo.px(*cont[0])], fill=(90, 96, 106), width=1)

    # Trayectorias de cada coche.
    for i, (piloto, datos) in enumerate(sorted(tr.items())):
        color = COLORES[i % len(COLORES)]
        puntos_px = [lienzo.px(x, y) for x, y in zip(datos["x"], datos["y"], strict=True)]
        d.line(puntos_px, fill=color, width=3)
        # Punto de partida y posicion en el instante del candidato.
        d.ellipse([puntos_px[0][0] - 4, puntos_px[0][1] - 4, puntos_px[0][0] + 4, puntos_px[0][1] + 4],
                  outline=color, width=2)
        fin = puntos_px[len(puntos_px) // 2]  # el instante del candidato esta en el centro
        j = len(datos["x"]) // 2
        circulo_incertidumbre(img, lienzo, datos["x"][j], datos["y"][j], color)
        d.ellipse([fin[0] - 5, fin[1] - 5, fin[0] + 5, fin[1] + 5], fill=color)
        d.text((fin[0] + 12, fin[1] - 6), f"#{piloto}", fill=TEXTO)

    # Titulo y pie.
    d.text((10, 8), candidato.texto(), fill=TEXTO)
    pie = [
        f"Reconstruccion desde datos de posicion publicos ({ventana_s:.0f} s, centrada en t={candidato.t:.1f} s).",
        f"Resolucion de los datos: {RESOLUCION_M:.1f} m entre muestras; un coche mide 5,6 m.",
        "La trayectoria es real; el contacto NO es observable a esta resolucion.",
        f"El circulo de color es la INCERTIDUMBRE de la posicion (radio {RESOLUCION_M / 2:.1f} m): "
        f"el coche esta en algun punto de ahi.",
    ]
    _pie(d, ancho, alto, pie)
    img.save(destino)
    return destino


def animar(
    sesion,
    candidato: Candidato,
    destino: Path | None = None,
    ventana_s: float = 4.0,
    fps: int = 10,
    ancho: int = 800,
    alto: int = 560,
    estela_s: float = 1.5,
    zoom_m: float | None = 300.0,
) -> Path:
    """GIF con los coches moviendose: los "fotogramas del incidente" generados desde los datos.

    Cada fotograma se dibuja con la estela reciente de cada coche, que es lo que hace legible la
    maniobra: sin estela solo se ven dos puntos moviendose.
    """
    SALIDA.mkdir(parents=True, exist_ok=True)
    destino = destino or (SALIDA / f"{candidato.tipo}_{int(candidato.t)}.gif")

    t_ini = max(0.0, candidato.t - ventana_s / 2)
    t_fin = candidato.t + ventana_s / 2
    cont = contorno(sesion)
    tr = trazas(sesion, candidato.pilotos, t_ini, t_fin)
    if not tr:
        raise ValueError(f"sin posiciones para {candidato.pilotos} en t={candidato.t}")

    lienzo = Lienzo(ancho, alto, margen=34, puntos=encuadre(tr, zoom_m))

    n = max(2, int(ventana_s * fps))
    paso = max(1, int(len(next(iter(tr.values()))["t"]) / n))
    fotogramas: list[Image.Image] = []

    for k in range(0, len(next(iter(tr.values()))["t"]), paso):
        img = Image.new("RGB", (ancho, alto), FONDO)
        d = ImageDraw.Draw(img)
        if len(cont) > 1:
            d.line([lienzo.px(x, y) for x, y in cont] + [lienzo.px(*cont[0])], fill=ASFALTO, width=7)

        for i, (piloto, datos) in enumerate(sorted(tr.items())):
            color = COLORES[i % len(COLORES)]
            desde = max(0, k - int(estela_s * fps * (len(datos["t"]) / max(1, n))))
            tramo = list(range(desde, k + 1))
            if len(tramo) > 1:
                d.line([lienzo.px(datos["x"][j], datos["y"][j]) for j in tramo], fill=color, width=3)
            circulo_incertidumbre(img, lienzo, datos["x"][k], datos["y"][k], color)
            px, py = lienzo.px(datos["x"][k], datos["y"][k])
            d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=color)
            d.text((px + 10, py - 5), f"#{piloto}", fill=TEXTO)

        # Distancia entre los dos coches en este fotograma: el dato que importa.
        if len(tr) >= 2:
            pilotos_ord = sorted(tr)
            d0, d1 = tr[pilotos_ord[0]], tr[pilotos_ord[1]]
            separacion = math.hypot(d0["x"][k] - d1["x"][k], d0["y"][k] - d1["y"][k])
            t_actual = d0["t"][k]
            d.text((10, 8), f"t={t_actual - candidato.t:+.2f} s   separacion {separacion:.1f} m", fill=TEXTO)

        _pie(d, ancho, alto, [
            "Reconstruccion desde datos de posicion publicos. El contacto no es observable.",
            f"El circulo es la incertidumbre de la posicion (radio {RESOLUCION_M / 2:.1f} m).",
        ])
        fotogramas.append(img)

    fotogramas[0].save(destino, save_all=True, append_images=fotogramas[1:], duration=int(1000 / fps), loop=0)
    return destino
