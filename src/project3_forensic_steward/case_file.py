"""El expediente del incidente: el artefacto que se lee y se discute (Hito 3.7, Fase 2).

Que produce
-----------
1. Una **tira de fotogramas** con marcas de tiempo y el instante del contacto senalado. Es la prueba
   visual, y es honesta por construccion: muestra **exactamente los fotogramas que vio el modelo**,
   no una seleccion elegida despues para que quede bien.
2. Un **informe markdown** con la observacion, la categoria, los articulos aplicables, los
   precedentes reales del corpus, la sancion propuesta, lo que NO se pudo determinar y la firma
   humana (HITL).

Sobre las pruebas
-----------------
El informe no afirma nada sin decir con que fotograma se sostiene: la tira lleva el indice de cada
fotograma y el informe cita esos indices. La regla del proyecto es que **la imagen describe y el
reglamento decide**; el modelo de vision no dicta sanciones, solo describe lo que se ve, y la
sancion sale de los articulos y de los precedentes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from .frames import Analisis, Fotograma
from .pruebas import resumen_pruebas, verify_frame_claims
from .taxonomy import Precedentes, etiqueta
from .vision import Observacion

RAIZ = Path(__file__).resolve().parents[2]
EXPEDIENTES = RAIZ / "data" / "outputs" / "expedientes"

ALTO_TIRA = 200
ANCHO_TIRA = 320


# Geometria de la tira. Se declaran aqui y no sueltas por el codigo: el alto total se calcula a
# partir de ellas, y una anotacion que no quepa se pierde sin que nada avise.
ALTO_CABECERA = 26
ALTO_BARRA = 26


def tira_de_fotogramas(
    fotogramas: list[Fotograma],
    contacto: float | None = None,
    senalados: list[float] | None = None,
    destino: Path | None = None,
) -> Path:
    """Monta los fotogramas en una tira horizontal con marcas de tiempo y la linea de movimiento.

    Que se anota y que NO
    ---------------------
    Se anota **solo lo que el sistema ha medido**:

    - El instante de contacto declarado, con recuadro y texto.
    - La **linea de movimiento** bajo cada fotograma, sacada de `Fotograma.movimiento`: una
      diferencia media de pixeles entre fotogramas consecutivos. Es determinista, local y gratis —
      **un dato, no una opinion del modelo**.
    - El **pico** de esa linea, que es donde mas cambia la imagen.
    - Los fotogramas que **señalan los indicios** (`senalados`), en verde. Es lo que hace visible la
      diferencia entre "no paso nada" y "paso algo y no veo el golpe": sin esta marca, un informe que
      dice "hay indicios" obliga a revisar el clip entero para encontrar cuales.

    NO se dibujan recuadros sobre los coches. Los `coches_implicados` son **descripciones de texto**
    ("Alpine azul/rosa con dorsal 43"), no coordenadas, y pedirselas a un modelo que **se ha medido
    que se inventa incidentes** produciria recuadros fabricados: una imagen que *parece* una prueba y
    no lo es. Una linea de movimiento que viene de restar pixeles no puede inventarse nada.
    """
    if not fotogramas:
        raise ValueError("no hay fotogramas para la tira")
    destino = destino or (EXPEDIENTES / "tira.png")
    destino.parent.mkdir(parents=True, exist_ok=True)

    idx_contacto = None
    if contacto is not None:
        idx_contacto = min(range(len(fotogramas)), key=lambda i: abs(fotogramas[i].t - contacto))

    alto_total = ALTO_CABECERA + ALTO_TIRA + ALTO_BARRA
    tira = Image.new("RGB", (ANCHO_TIRA * len(fotogramas), alto_total), (24, 24, 28))
    dibujo = ImageDraw.Draw(tira)

    # El pico se busca sobre los fotogramas DE LA TIRA, no sobre todo el clip: la linea tiene que
    # ser comparable consigo misma, y mezclar escalas haria que una barra pareciera alta o baja por
    # el contexto que no se ve.
    # Instantes señalados por los indicios -> indices de fotograma. Se buscan por cercania, con el
    # mismo criterio que el contacto: un indicio que cita t=14.90 marca el fotograma de t=14.90.
    idx_senalados: set[int] = set()
    for instante in senalados or []:
        idx_senalados.add(min(range(len(fotogramas)), key=lambda i: abs(fotogramas[i].t - instante)))

    movimientos = [max(0.0, f.movimiento) for f in fotogramas]
    pico = max(movimientos) if movimientos else 0.0
    idx_pico = movimientos.index(pico) if pico > 0 else None
    base_barra = ALTO_CABECERA + ALTO_TIRA

    for i, f in enumerate(fotogramas):
        x0 = i * ANCHO_TIRA
        with Image.open(f.ruta) as img:
            miniatura = img.convert("RGB").resize((ANCHO_TIRA, ALTO_TIRA), Image.LANCZOS)
        tira.paste(miniatura, (x0, ALTO_CABECERA))
        dibujo.text((x0 + 6, 8), f"#{i}  t={f.t:.2f}s", fill=(230, 230, 230))

        # --- Linea de movimiento: barra proporcional al cambio medido ---
        if pico > 0:
            alto = max(1, int((ALTO_BARRA - 6) * movimientos[i] / pico))
            color = (120, 170, 255) if i != idx_pico else (255, 200, 90)
            dibujo.rectangle(
                [x0 + 3, base_barra + (ALTO_BARRA - 3) - alto, x0 + ANCHO_TIRA - 4, base_barra + ALTO_BARRA - 3],
                fill=color,
            )
            if i == idx_pico:
                dibujo.text((x0 + 6, base_barra + 3), "pico", fill=(255, 200, 90))

        if i in idx_senalados and i != idx_contacto:
            # Verde (100,220,130): 10,20:1 sobre el fondo, y el color mas lejano a los otros tres de
            # la tira (rojo=contacto, azul=movimiento, ambar=pico). Medido al anadirlo.
            dibujo.rectangle(
                [x0 + 1, ALTO_CABECERA + 1, (i + 1) * ANCHO_TIRA - 2, ALTO_CABECERA + ALTO_TIRA - 2],
                outline=(100, 220, 130), width=3,
            )
            dibujo.text((x0 + ANCHO_TIRA - 52, 8), "indicio", fill=(100, 220, 130))

        if i == idx_contacto:
            dibujo.rectangle(
                [x0 + 1, ALTO_CABECERA + 1, (i + 1) * ANCHO_TIRA - 2, ALTO_CABECERA + ALTO_TIRA - 2],
                outline=(255, 80, 80), width=4,
            )
            # 7,15:1 sobre el fondo (24,24,28): WCAG AAA. Con (255,120,120) eran 6,92:1 — pasaba AA
            # pero se quedaba a 0,08 del umbral AAA, y el ajuste son 5 valores. Medido, no estimado.
            dibujo.text((x0 + 6, ALTO_CABECERA + ALTO_TIRA - 14), "contacto", fill=(255, 125, 125))

    tira.save(destino)
    return destino


@dataclass
class Expediente:
    """Todo lo que se sabe del incidente, con su trazabilidad."""

    video: Path
    analisis: Analisis
    observacion: Observacion
    precedentes: Precedentes | None = None
    articulos: list[str] = field(default_factory=list)
    sancion_propuesta: str | None = None
    # Respuesta de la cadena RAG del Proyecto 1 (reglamento) con sus citas verificadas.
    reglamento: dict | None = None
    # Hechos que FastF1 SABE del incidente (coches, curva, bandera, sancion). Van SEPARADOS de la
    # observacion a proposito: el modelo describe lo que ve, el dato aporta la identidad.
    datos_carrera: dict | None = None
    decision_humana: str | None = None
    aprobado_por: str | None = None
    comentario_comisario: str | None = None
    sancion_corregida: str | None = None
    que_cambio: list[str] = field(default_factory=list)
    firmado_en: str | None = None
    avisos: list[str] = field(default_factory=list)
    tira: Path | None = None

    # Metodo, NO propiedad: al insertarlo justo despues del `@property` de `categoria` heredo ese
    # decorador y paso a devolver la lista en vez de poder llamarse (`'list' object is not callable`).
    # Lo caza el test, que es exactamente para lo que esta.
    def instantes_senalados(self) -> list[float]:
        """Instantes que citan los indicios **sustentados**: los fotogramas que se marcan en verde.

        Solo entran los que `verify_frame_claims` da por sustentados. Un indicio que cita un instante
        sin fotograma detras no se marca: señalar en la imagen algo que no se puede comprobar seria
        convertir la anotacion en una afirmacion sin prueba, que es justo lo que el informe evita.

        Vive aqui y no en el llamador porque lo usan DOS sitios (la tira y el informe): duplicar la
        llamada a `verify_frame_claims` seria duplicar tambien la regla de que cuenta como sustentado.
        """
        fotos = self.analisis.finos or self.analisis.gruesos
        if not fotos or not self.observacion:
            return []
        return [
            afirmacion.instantes[0]
            for afirmacion in verify_frame_claims(self.observacion, fotos)
            if afirmacion.sustentada and afirmacion.instantes and afirmacion.origen == "indicio"
        ]

    @property
    def categoria(self) -> str | None:
        return self.observacion.categoria

    def como_dict(self) -> dict:
        return {
            "video": str(self.video),
            "clave": self.analisis.clave,
            "duracion": self.analisis.duracion,
            "ventana": self.analisis.ventana,
            "categoria": self.categoria,
            "articulos": self.articulos,
            "sancion_propuesta": self.sancion_propuesta,
            "reglamento": self.reglamento,
            "datos_carrera": self.datos_carrera,
            "decision_humana": self.decision_humana,
            "aprobado_por": self.aprobado_por,
            "comentario_comisario": self.comentario_comisario,
            "sancion_corregida": self.sancion_corregida,
            "que_cambio": self.que_cambio,
            "firmado_en": self.firmado_en,
            "observacion": self.observacion.como_dict(),
            "tira": str(self.tira) if self.tira else None,
            "avisos": self.avisos,
            "generado": datetime.now().isoformat(timespec="seconds"),
        }

    def markdown(self) -> str:
        """El informe. Se puede leer, discutir y citar: eso es lo que hace un expediente."""
        o = self.observacion
        d = o.datos
        lineas: list[str] = []
        a = lineas.append
        # Numeracion dinamica: si no hay articulos ni precedentes, las secciones no deben saltar
        # del 3 al 6. Un informe con la numeracion rota parece descuidado, y esto es un documento
        # que se supone que se lee y se discute.
        numero = {"n": 0}

        def seccion(titulo: str) -> None:
            numero["n"] += 1
            a("")
            a(f"## {numero['n']}. {titulo}")
            a("")

        a(f"# Expediente de incidente — {self.video.name}")
        a("")
        a(f"- **Vídeo:** `{self.video}` (hash `{self.analisis.clave}`)")
        a(f"- **Duración:** {self.analisis.duracion:.2f} s")
        if self.analisis.ventana:
            a(f"- **Ventana analizada:** {self.analisis.ventana[0]:.2f}–{self.analisis.ventana[1]:.2f} s")
        a(f"- **Fotogramas enviados al modelo:** {len(self.analisis.finos)}")
        a(f"- **Generado:** {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        a("")

        seccion("Qué ha pasado")
        a(d.resumen or "_El modelo no dio un resumen._")
        a("")
        if d.maniobra:
            a(f"**Maniobra observada:** {d.maniobra}")
            a("")
        contacto = "sí" if d.contacto else ("no" if d.contacto is False else "no se pudo determinar")
        a(f"**Contacto:** {contacto}" + (f" (en t={d.instante_contacto:.2f} s)" if d.instante_contacto else ""))
        if d.coches_implicados:
            a("")
            a("**Coches implicados:** " + "; ".join(d.coches_implicados))
        if d.posible_responsable:
            a("")
            a(f"**Posible responsable:** {d.posible_responsable}")
        a("")

        seccion("Categoría")
        if self.categoria:
            a(f"**{etiqueta(self.categoria)}** (`{self.categoria}`)")
            a("")
            a("_Clasificación determinista por palabras clave sobre la observación, contra la "
              "taxonomía construida desde las decisiones reales de la FIA. No la decide el LLM._")
        else:
            a("**Categoría no determinada.** La observación no encaja con ninguna de las categorías "
              "del corpus, y no se le asigna una por defecto.")
        a("")

        seccion("Pruebas")
        if self.tira:
            # El texto alternativo tiene que transmitir lo que la imagen APORTA, no nombrarla
            # (WCAG 1.1.1). Esta tira es la prueba del informe: quien no la ve tiene que recibir los
            # mismos hechos — cuantos fotogramas, que tramo cubren y cual se declaro como contacto.
            fotos = self.analisis.finos or self.analisis.gruesos
            alt = (
                f"Tira de {len(fotos)} fotogramas del clip, de t={fotos[0].t:.2f}s a "
                f"t={fotos[-1].t:.2f}s, con sus instantes rotulados"
            )
            if self.observacion.datos.instante_contacto is not None:
                alt += (
                    f". El fotograma declarado como contacto "
                    f"(t={self.observacion.datos.instante_contacto:.2f}s) va marcado con un recuadro rojo"
                )
            alt += ". La imagen es la prueba del informe; los hechos estan descritos en el texto."
            a(f"![{alt}]({self.tira.name})")

            # --- Una prueba por afirmacion: cada hecho cita el fotograma que lo sustenta ---
            # Es el hermano de `verify_citations` para las imagenes. Una afirmacion con un instante
            # que no corresponde a ningun fotograma enviado se marca como NO SUSTENTADA en vez de
            # darse por buena: el informe tiene que poder ser auditado, no solo creido.
            afirmaciones = verify_frame_claims(self.observacion, fotos)
            if afirmaciones:
                cuenta = resumen_pruebas(afirmaciones)
                a("")
                a(f"**Prueba por afirmacion:** {cuenta['sustentadas']} de {cuenta['total']} "
                  f"afirmaciones tienen detras un fotograma de los que vio el modelo.")
                if cuenta["no_sustentadas"]:
                    a("")
                    a("| Afirmacion | Origen | Veredicto |")
                    a("|---|---|---|")
                    for af in afirmaciones:
                        if not af.sustentada:
                            texto = af.texto[:110].replace("|", "/")
                            a(f"| {texto} | {af.origen} | **{af.veredicto}** |")
                    a("")
                    a("_Una afirmacion no sustentada no es necesariamente falsa: puede citar un "
                      "instante entre dos fotogramas. Lo que dice el informe es que **no se puede "
                      "comprobar con lo que se envio**, y eso el revisor tiene que saberlo._")
            a("")
        a(f"Los {len(self.analisis.finos)} fotogramas de la tira son **exactamente los que vio el "
          f"modelo**, en orden. El instante del contacto declarado va marcado.")
        a("")
        a("| # | Instante | Movimiento |")
        a("|---|---|---|")
        for i, f in enumerate(self.analisis.finos):
            a(f"| {i} | {f.t:.2f} s | {f.movimiento:.3f} |")
        a("")

        if self.articulos:
            seccion("Artículos aplicables")
            for art in self.articulos:
                a(f"- `{art}`")
            a("")
        if self.precedentes and self.precedentes.n_decisiones:
            seccion("Precedentes reales en el corpus")
            a(self.precedentes.texto())
            a("")
            if self.precedentes.ejemplos:
                a("| Decisión | Hecho | Sanción |")
                a("|---|---|---|")
                for e in self.precedentes.ejemplos:
                    hecho = (e.get("hecho") or "").replace("|", "/")[:80]
                    a(f"| {e.get('evento') or e.get('doc_id')} | {hecho} | {e.get('sancion') or '—'} |")
                a("")

        if self.datos_carrera:
            # OJO: la variable se llama `dc` y no `d` a proposito. Mas abajo el metodo usa `d` para los
            # datos de la OBSERVACION, y reutilizar el nombre aqui los pisaba: el expediente reventaba
            # con "dict object has no attribute no_determinable" justo al guardar.
            dc = self.datos_carrera
            seccion("Identidad de los coches (dato, no observación)")
            a(f"**Fuente:** {dc['fuente']}")
            a("")
            coches = dc.get("coches") or []
            a(f"**Coches implicados según la FIA:** {', '.join(f'`{x}`' for x in coches) if coches else '—'}")
            if dc.get("lugar"):
                a(f"**Lugar:** {dc['lugar']}")
            if dc.get("bandera"):
                a(f"**Bandera más cercana:** {dc['bandera']}")
            if dc.get("vuelta_mensaje") is not None:
                a("")
                a(f"_El mensaje se emitió en la vuelta {dc['vuelta_mensaje']}; la vuelta del incidente "
                  f"puede ser anterior (se pidió la {dc.get('vuelta_pedida')})._")
            if dc.get("decision"):
                a("")
                a(f"**Decisión final de los comisarios:** {dc['decision']}")
            a("")
            a("_La identidad la aporta el dato porque **no se puede leer en la imagen**. El modelo de "
              "visión solo describe colores y posiciones; se midió que si se le piden identidades, las "
              "inventa._")
            a("")

        if self.reglamento:
            seccion("Reglamento aplicable (cadena RAG del Proyecto 1)")
            r = self.reglamento
            a(r["respuesta"])
            a("")
            validas = r.get("citas_validas") or []
            inventadas = r.get("citas_invalidas") or []
            if validas:
                a(f"**Artículos citados y verificados** ({len(validas)}): " +
                  ", ".join(f"`{x}`" for x in validas))
            if inventadas:
                a("")
                a(f"⚠️ **Citas NO encontradas en las fuentes recuperadas** ({len(inventadas)}): " +
                  ", ".join(f"`{x}`" for x in inventadas))
                a("")
                a("_Esto es la comprobación anti-alucinación: un artículo citado que no está en el "
                  "reglamento recuperado se marca en vez de darse por bueno._")
            if r.get("fuentes"):
                a("")
                a("| Año | Artículo | Título |")
                a("|---|---|---|")
                for f in r["fuentes"]:
                    titulo = (f.get("titulo") or "—")[:60]
                    a(f"| {f.get('ano') or '—'} | `{f.get('articulo') or f.get('cita')}` | {titulo} |")
            a("")

        if d.indicios:
            seccion("Indicios sin contacto visible")
            for ind in d.indicios:
                a(f"- {ind}")
            a("")
            a("_El sistema NO ha visto el golpe, pero sí sus consecuencias. Esto no es un descarte: "
              "es un incidente con el contacto no visible, y se marca como tal para que lo revise una "
              "persona._")
            a("")

        if d.rotulos:
            seccion("Rótulos leídos en pantalla (dato, no deducción)")
            for r in d.rotulos:
                a(f"- `{r}`")
            a("")
            a("_El texto en pantalla es la única identidad legítima en metraje de retransmisión: se lee, "
              "no se adivina. El modelo tiene prohibido deducir pilotos por la imagen._")
            a("")

        seccion("Sanción propuesta")
        a(f"**{self.sancion_propuesta}**" if self.sancion_propuesta else "_Sin propuesta._")
        a("")
        if self.precedentes and self.precedentes.sancion_mas_frecuente:
            a(f"_En el corpus, la sanción más frecuente para esta categoría es "
              f"`{self.precedentes.sancion_mas_frecuente}` ({self.precedentes.n_decisiones} casos)._")
            a("")

        seccion("Lo que NO se ha podido determinar")
        a(d.no_determinable or "_El modelo no declaró límites._")
        a("")
        a("_Un informe forense que no declara sus límites no es forense: esta sección es obligatoria._")
        a("")

        seccion("Firma humana")
        for linea in render_firma(self.como_dict()):
            a(linea)
        a("")

        seccion("Trazabilidad y coste")
        a(f"- Modelo de visión: `{o.modelo}` (endpoint resuelto por el registro de roles)")
        a(f"- Tokens: {o.tokens_in} entrada / {o.tokens_out} salida")
        coste = f"${o.coste_usd:.6f}" if o.coste_usd is not None else "**desconocido** (sin precio)"
        a(f"- Coste del análisis: {coste}")
        a(f"- Localización del incidente: **$0** ({len(self.analisis.gruesos)} fotogramas, sin LLM)")
        a(f"- Latencia: {o.latencia_s:.1f} s | intentos: {o.intentos}")
        if o.verificacion:
            v = o.verificacion
            if o.acuerdo is True:
                a(f"- **Segunda opinión** (`{v['modelo']}`): coincide con la observación principal.")
            elif o.acuerdo is False:
                a(f"- ⚠️ **Segunda opinión** (`{v['modelo']}`): **NO coincide**. Este expediente no es "
                  f"concluyente y debe revisarse a mano.")
                a(f"  - El verificador describe: _{str(v.get('resumen', ''))[:220]}_")
            else:
                a(f"- Segunda opinión (`{v['modelo']}`): no se pudo comparar.")
        if o.avisos or self.avisos:
            a("")
            a("**Avisos:**")
            a("")
            for av in [*o.avisos, *self.avisos]:
                a(f"- {av}")
        a("")
        return "\n".join(lineas)


def guardar(expediente: Expediente, destino: Path | None = None) -> tuple[Path, Path]:
    """Escribe el informe y su JSON. Devuelve (markdown, json)."""
    carpeta = destino or (EXPEDIENTES / expediente.analisis.clave)
    carpeta.mkdir(parents=True, exist_ok=True)
    if expediente.tira:
        import shutil

        # Copiar la tira solo si no esta ya ahi. Al REGENERAR un informe en la misma carpeta, la tira
        # ya esta en su sitio y `copy2` lanza SameFileError: un informe que se puede escribir una vez
        # y no se puede reescribir es un informe que no se puede corregir.
        origen = Path(expediente.tira).resolve()
        final = (carpeta / origen.name).resolve()
        if origen != final:
            shutil.copy2(origen, final)
    md = carpeta / "expediente.md"
    md.write_text(expediente.markdown(), encoding="utf-8")
    js = carpeta / "expediente.json"
    js.write_text(json.dumps(expediente.como_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return md, js


def render_firma(expediente: dict) -> list[str]:
    """Las lineas markdown de la seccion "Firma humana", a partir del dict del expediente.

    Trabaja sobre el DICT (como_dict) y no sobre la dataclass para que el script de
    aprobacion (`aprobar_expediente.py`) pueda regenerar el markdown de un expediente YA
    firmado sin reconstruir Analisis/Observacion/Precedentes: la firma depende solo de
    campos simples del dict.

    Si no hay decision humana, la seccion es el aviso de "pendiente de revision" (lo que
    genera `analizar_incidente.py` antes de que nadie firme). Con decision, muestra quien,
    cuando y QUE CAMBIO respecto a la propuesta automatica.
    """
    decision = expediente.get("decision_humana")
    lineas: list[str] = []
    a = lineas.append
    if not decision:
        a("**Pendiente de revisión.** Este expediente es una propuesta automática y no tiene "
          "validez sin la aprobación de un comisario.")
        return lineas

    cambio = expediente.get("que_cambio") or []
    a(f"**Decisión:** {decision}"
      + (" — el comisario **corrigió la propuesta del sistema**" if cambio else ""))
    a("")
    a(f"**Aprobado por:** {expediente.get('aprobado_por') or '—'}"
      + (f" | {expediente.get('firmado_en')}" if expediente.get("firmado_en") else ""))
    if expediente.get("comentario_comisario"):
        a("")
        a(f"**Comentario del comisario:** {expediente['comentario_comisario']}")
    if cambio:
        a("")
        a("**Qué cambió respecto a la propuesta automática:**")
        a("")
        for c in cambio:
            a(f"- {c}")
        a("")
        if expediente.get("sancion_propuesta") and expediente.get("sancion_corregida"):
            a(f"- Nueva sanción: **{expediente['sancion_propuesta']}**")
            a("")
        a("_Un humano que corrige al sistema es la mejor prueba de que el sistema es una "
          "herramienta y no un oráculo._")
    return lineas
