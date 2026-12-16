"""Hito 1.1 - Ingesta jerarquica del corpus FIA.

Problema que resuelve
---------------------
Los PDFs de la FIA NO se pueden trocear a ciegas. Dos razones concretas medidas sobre el
corpus real (ver docs/hallazgos_corpus.md):

  1. La estructura es `ARTICLE B1: ORGANISATION OF A COMPETITION` -> `B1.6.3` (subtitulo) ->
     `a.` / `i.` (apartados). Un splitter de ventana fija de 500 tokens corta a mitad de
     apartado y el chunk resultante pierde el numero de articulo, que es justo lo que el
     usuario cita ("sancion por el B1.6.3a").
  2. Las paginas traen cabecera/pie repetidos (~"SECTION B: SPORTING REGULATIONS", "B2",
     "(c)2026 Federation Internationale de l'Automobile", "Issue 08"). Si no se eliminan,
     se replican en cientos de chunks y envenenan el indice BM25.

Estrategia
----------
  - Extraccion pagina a pagina con PyMuPDF.
  - Deteccion de cabeceras/pies por FRECUENCIA (lineas que aparecen en > 40% de paginas),
    no por posicion: la maquetacion cambia entre secciones y anos.
  - Chunking jerarquico: articulo -> sub-articulo -> apartado.
  - Cabecera contextual anteponer a cada chunk (embed_text) para que el embedding sepa de
    que documento, seccion y articulo viene.
  - Las Stewards' Decisions se parsean a campos estructurados: su campo `Infringement` cita
    el articulo infringido, lo que genera ground truth gratis para Ragas (Hito 1.5).

Salida:
    data/processed/chunks.jsonl       (reglamentos, un chunk por linea)
    data/processed/decisions.jsonl    (decisiones, un registro por linea)
    data/processed/ingest_stats.json

Uso:
    uv run python -m src.project1_virtual_steward.ingest
    uv run python -m src.project1_virtual_steward.ingest --stats
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
REG_DIR = ROOT / "data" / "fia_regulations"
DEC_DIR = ROOT / "data" / "stewards_decisions"
OUT_DIR = ROOT / "data" / "processed"

SECTION_NAMES = {
    "A": "General Provisions",
    "B": "Sporting",
    "C": "Technical",
    "D": "Financial (F1 Teams)",
    "E": "Financial (PU Manufacturers)",
    "F": "Operational",
}

ARTICLE_RE = re.compile(r"^ARTICLE\s+([A-F]\d+):\s*(.+?)\s*$", re.MULTILINE)
# Un SUB-articulo siempre lleva al menos un punto ('B1.6.3', 'B4.1.1'). Exigir el punto NO es
# cosmetico: la cabecera corrida de los PDFs de la FIA incluye la letra de la seccion seguida del
# numero de PAGINA ('B10', 'A21', 'B77'). Esos valores aparecen solos en su linea, asi que sin el
# punto el patron los tomaba por sub-articulos y generaba 279 chunks (18 % del corpus) con
# identificadores falsos. Como esos fragmentos son grandes, desplazaban a los articulos correctos
# en la recuperacion: la tasa de acierto se quedaba en el 47 %.
SUB_ARTICLE_RE = re.compile(r"^([A-F]\d+(?:\.\d+)+[a-z]?)\s*$", re.MULTILINE)
TOC_LINE_RE = re.compile(r"^(?:[A-F])?\d+(?:\.\d+)*\s+\S.*\s+\d{1,3}\s*$")
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}

# Un chunk mas largo que esto se parte por parrafos (nunca por mitad de palabra).
MAX_CHUNK_CHARS = 2200
# Por debajo de esto el chunk es ruido (restos de corte de pagina, numeros de indice).
MIN_CHUNK_CHARS = 40


@dataclass
class Chunk:
    """Unidad de recuperacion. `text` es el original; `embed_text` lo que se indexa."""

    chunk_id: str
    doc_id: str
    doc_type: str  # "regulation"
    year: int
    section: str
    section_name: str
    article: str | None = None
    article_title: str | None = None
    sub_article: str | None = None
    sub_title: str | None = None
    part: str | None = None
    page: int | None = None
    text: str = ""
    embed_text: str = ""
    n_chars: int = 0
    # Planos del Appendix C3 que este chunk CITA. El texto ya estaba en el corpus; lo que faltaba era
    # poder devolver la IMAGEN, porque el reglamento define sus terminos apuntando al dibujo
    # ("Journal Bearing Diameter": (Appendix C3, Drawing 7) ...) y sin el plano la definicion esta
    # incompleta. Ver `docs/hallazgos_figuras_reglamento.md`.
    drawings: list[int] = field(default_factory=list)
    images: list[str] = field(default_factory=list)


@dataclass
class Decision:
    """Una Stewards' Decision parseada. `articles_cited` es ground truth para Ragas."""

    doc_id: str
    doc_type: str = "decision"
    year: int | None = None
    event: str | None = None
    doc_number: str | None = None
    date: str | None = None
    session: str | None = None
    car: str | None = None
    driver: str | None = None
    team: str | None = None
    fact: str | None = None
    infringement: str | None = None
    decision: str | None = None
    reason: str | None = None
    articles_cited: list[str] = field(default_factory=list)
    page: int | None = None
    text: str = ""
    embed_text: str = ""
    n_chars: int = 0


# --------------------------------------------------------------------------- #
# Normalizacion y limpieza
# --------------------------------------------------------------------------- #

def normalize(text: str) -> str:
    """Une ligaduras, normaliza espacios y unifica comillas (clave para BM25)."""
    for bad, good in LIGATURES.items():
        text = text.replace(bad, good)
    text = text.replace("\xa0", " ").replace("\u2009", " ").replace("\u202f", " ")
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Devuelve [(numero_pagina_1_based, texto_normalizado)]."""
    doc = pymupdf.open(pdf_path)
    pages = [(i + 1, normalize(doc[i].get_text())) for i in range(doc.page_count)]
    doc.close()
    return pages


def repeated_lines(pages: list[tuple[int, str]], min_ratio: float = 0.4) -> set[str]:
    """Lineas que aparecen en >= min_ratio de las paginas -> cabeceras y pies.

    Se exige que la linea sea corta (< 90 chars): asi no se descarta texto de cuerpo que
    casualmente se repita.
    """
    counter: Counter[str] = Counter()
    for _page, text in pages:
        for line in {ln.strip() for ln in text.splitlines() if 0 < len(ln.strip()) < 90}:
            counter[line] += 1
    threshold = max(3, int(len(pages) * min_ratio))
    return {line for line, count in counter.items() if count >= threshold}


def strip_boilerplate(text: str, boiler: set[str]) -> str:
    kept = [ln for ln in text.splitlines() if ln.strip() not in boiler]
    return normalize("\n".join(kept))


# Cabecera corrida de los PDFs de la FIA: la letra de la seccion seguida del numero de pagina
# ('B10' en la pagina 10). Cada pagina lleva un valor distinto, asi que el detector por frecuencia
# NO los ve repetidos; hay que eliminarlos comparando con el numero de pagina real.
PAGE_HEADER_RE = re.compile(r"^([A-F])(\d{1,3})$")


def strip_page_header(text: str, page_number: int) -> str:
    """Elimina la linea de cabecera que es la letra de seccion + el numero de pagina."""
    kept = []
    for line in text.splitlines():
        match = PAGE_HEADER_RE.match(line.strip())
        if match and int(match.group(2)) == page_number:
            continue
        kept.append(line)
    return "\n".join(kept)


def is_toc_page(text: str, min_lines: int = 6) -> bool:
    """Detecta paginas de indice.

    Dos formatos reales en el corpus:
      a) 'A1.2 Entries 5'  -> la mayoria de lineas acaban en numero de pagina.
      b) 'ARTICLE A1: ...' con el numero de pagina en la linea siguiente y sin cuerpo.
    En (b) el cuerpo medio por articulo es ~1 caracter, asi que ese es el discriminante.
    """
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return True
    toc = sum(1 for ln in lines if TOC_LINE_RE.match(ln))
    if len(lines) >= min_lines and toc / len(lines) > 0.3:
        return True

    heads = list(ARTICLE_RE.finditer(text))
    if len(heads) >= 3:
        bodies = []
        for idx, match in enumerate(heads):
            end = heads[idx + 1].start() if idx + 1 < len(heads) else len(text)
            bodies.append(len(text[match.end() : end].strip()))
        if sum(bodies) / len(bodies) < 40:
            return True
    return False


# --------------------------------------------------------------------------- #
# Reglamentos: chunking jerarquico
# --------------------------------------------------------------------------- #

# Una definicion del glosario: comilla de apertura, el termino, comilla de cierre y dos puntos.
DEFINITION_RE = re.compile(r"[\u201c\"][^\u201d\"]{2,60}[\u201d\"]\s*:")


def split_definitions(body: str, min_defs: int = 2, min_cobertura: float = 0.75) -> list[str] | None:
    """Trocea un glosario POR DEFINICION en vez de por longitud. `None` si no es un glosario.

    Por que existe esto
    -------------------
    El C18 es un diccionario: define 138 terminos. Troceado por longitud, cada chunk lleva ~3
    definiciones (2400-3100 chars) y **el termino se diluye**: preguntar por "deck height" no traia
    el chunk que lo define **ni en el top 40**, porque ese chunk habla tambien de otras 11 cosas.

    Medido antes de escribirlo: 47 chunks grandes del C18, 138 definiciones, ~2,9 por chunk. Y el
    corte es limpio — cada definicion empieza por `“Termino”:`.

    El umbral de cobertura evita el falso positivo: en prosa normal puede aparecer una vez algo como
    `the "deck height":` entre comillas, pero un glosario es **casi todo** definiciones. Se exige que
    las definiciones cubran la mayor parte del texto para trocearlo asi.
    """
    matches = list(DEFINITION_RE.finditer(body))
    if len(matches) < min_defs:
        return None
    # Lo que hay antes de la primera definicion (un titulo, por ejemplo) no puede ser el grueso.
    if matches[0].start() > len(body) * (1 - min_cobertura):
        return None
    cubierto = sum(
        (matches[i + 1].start() if i + 1 < len(matches) else len(body)) - m.start()
        for i, m in enumerate(matches)
    )
    if cubierto < len(body) * min_cobertura:
        return None
    partes: list[str] = []
    for i, m in enumerate(matches):
        fin = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        partes.append(body[m.start():fin].strip())
    return partes


def split_long(body: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    """Parte por parrafos respetando el limite; nunca corta a mitad de parrafo."""
    if len(body) <= limit:
        return [body]
    parts: list[str] = []
    current: list[str] = []
    size = 0
    for para in body.split("\n\n"):
        if size + len(para) > limit and current:
            parts.append("\n\n".join(current))
            current, size = [], 0
        current.append(para)
        size += len(para) + 2
    if current:
        parts.append("\n\n".join(current))
    return parts


def chunk_regulation(
    pdf_path: Path, year: int, section: str, section_name: str, doc_id: str
) -> list[Chunk]:
    pages = extract_pages(pdf_path)
    boiler = repeated_lines(pages)

    # El cuerpo empieza donde aparece el primer encabezado ARTICLE real (no el del indice).
    body_pages = []
    for num, raw in pages:
        # Orden importante: primero la cabecera con el numero de pagina (que varia en cada
        # pagina y por eso no la detecta el filtro por frecuencia), luego el resto del boilerplate.
        cleaned = strip_boilerplate(strip_page_header(raw, num), boiler)
        if not is_toc_page(cleaned):
            body_pages.append((num, cleaned))

    chunks: list[Chunk] = []
    # Contador por documento. Es lo que GARANTIZA que el id sea unico: ni la pagina, ni el
    # sub-articulo, ni el trozo bastan por si solos (quedaban 4 ids repetidos de 1581). Un id
    # repetido no es cosmetico: la busqueda deduplica por `chunk_id` y descarta chunks en silencio.
    seq = 0
    current_article: str | None = None
    current_title: str | None = None

    for page_num, text in body_pages:
        # Trocea la pagina en articulos para no perder la relacion articulo -> pagina.
        positions = [(m.start(), m.group(1), m.group(2)) for m in ARTICLE_RE.finditer(text)]
        blocks: list[tuple[str | None, str | None, str]] = []
        if not positions:
            blocks.append((current_article, current_title, text))
        else:
            if positions[0][0] > 0:
                blocks.append((current_article, current_title, text[: positions[0][0]]))
            for idx, (start, art, title) in enumerate(positions):
                end = positions[idx + 1][0] if idx + 1 < len(positions) else len(text)
                blocks.append((art, title.strip(), text[start:end]))
                current_article, current_title = art, title.strip()

        for article, title, block in blocks:
            if not article:
                continue  # portada / preambulo sin articulo
            body = ARTICLE_RE.sub("", block, count=1).strip()
            if not body:
                continue
            # Solo cuentan como sub-articulo los numeros QUE PERTENECEN a este articulo.
            #
            # El apendice del C18 es una tabla: cada fila lleva, en una columna, el numero del
            # articulo que define ese componente, y ese numero queda SOLO en su linea. La regex
            # (`^ID$` multilinea) lo lee como si fuera una cabecera de sub-articulo, asi que 40 chunks
            # del glosario quedaban etiquetados `C12.2.7`, `C13.7.1`, `C10.4`... y la respuesta citaba
            # **"Art. C12.2.7 | p. 244"** para texto que es la tabla del apendice C18.
            #
            # Un sub-articulo de C18 empieza por C18. Es determinista y no depende de heuristicas
            # sobre la forma del texto: si el numero no pertenece al articulo, no es su sub-articulo.
            sub_positions = [
                (m.start(), m.group(1))
                for m in SUB_ARTICLE_RE.finditer(body)
                if m.group(1).startswith(f"{article}.")
            ]

            if not sub_positions:
                subs = [(None, None, body)]
            else:
                subs = []
                if sub_positions[0][0] > 0:
                    subs.append((None, None, body[: sub_positions[0][0]].strip()))
                for idx, (start, sub) in enumerate(sub_positions):
                    end = sub_positions[idx + 1][0] if idx + 1 < len(sub_positions) else len(body)
                    raw = body[start:end]
                    raw = raw.split("\n", 1)[1] if "\n" in raw else ""
                    # La linea siguiente al numero suele ser el titulo del sub-articulo.
                    lines = [ln for ln in raw.splitlines() if ln.strip()]
                    sub_title = None
                    if lines and len(lines[0]) < 120 and not re.match(r"^[a-z]\.$|^[ivxl]+\.$", lines[0]):
                        sub_title = lines[0].strip()
                        raw = "\n".join(lines[1:])
                    subs.append((sub, sub_title, raw.strip()))

            for sub, sub_title, sub_body in subs:
                if len(sub_body) < MIN_CHUNK_CHARS:
                    continue  # restos de corte de pagina ("a.", "5"): ruido para el indice
                # Un glosario se trocea por definicion: troceado por longitud, el termino se diluye
                # entre otras 11 definiciones y deja de recuperarse (medido, ver split_definitions).
                pieces = split_definitions(sub_body) or split_long(sub_body)
                n_parts = len(pieces)
                for part_idx, piece in enumerate(pieces, start=1):
                    header = (
                        f"[{year} FIA F1 Regulations | Section {section} ({section_name})] "
                        f"{'Article ' + article + ' - ' + (title or '') if title else 'Article ' + article}"
                    )
                    if sub:
                        header += f" > {sub}" + (f" {sub_title}" if sub_title else "")
                    # El id tiene que ser UNICO. Antes era `{article}:{sub or 'root'}:{part_idx}`, y
                    # cuando un articulo tiene varios bloques SIN numero de sub-articulo (el glosario
                    # del C18, por ejemplo) todos generaban `...:root:1`: **63 chunks con el mismo id**.
                    #
                    # Y no era cosmetico: la busqueda deduplica por `chunk_id`
                    # (`if chunk_id in seen: continue`), asi que los chunks que comparten id se
                    # DESCARTAN en silencio — 390 de 1581 estaban afectados. Ademas, una busqueda
                    # exacta por articulo marcaba como "exact match" los 63 a la vez.
                    #
                    # Se anade el indice del bloque solo cuando NO hay numero de sub-articulo, para no
                    # cambiar los ids que ya eran unicos.
                    # La PAGINA va siempre en el id, y es lo que lo hace unico.
                    #
                    # El bucle de troceado es por pagina, asi que un articulo largo produce un bloque
                    # por pagina — y cuando la pagina no repite la cabecera, se atribuye al ultimo
                    # articulo visto. El glosario del C18 ocupa 63 paginas: 63 chunks con el mismo
                    # `...:root:1`. Y con sub-articulo pasa igual cuando su texto continua en varias
                    # paginas (`B2.5.2` aparecia 3 veces). 390 de 1581 chunks estaban afectados.
                    #
                    # No era cosmetico: la busqueda deduplica por `chunk_id`, asi que los chunks que
                    # comparten id se DESCARTAN en silencio, y una busqueda exacta por articulo
                    # marcaba como "exact match" los 63 a la vez.
                    seq += 1
                    chunk_id = f"{doc_id}:{article or 'x'}:{sub or 'root'}:p{page_num}:{part_idx}:{seq}"
                    chunks.append(
                        Chunk(
                            chunk_id=chunk_id,
                            doc_id=doc_id,
                            doc_type="regulation",
                            year=year,
                            section=section,
                            section_name=section_name,
                            article=article,
                            article_title=title,
                            sub_article=sub,
                            sub_title=sub_title,
                            part=f"{part_idx}/{n_parts}" if n_parts > 1 else None,
                            page=page_num,
                            text=piece,
                            embed_text=f"{header}\n\n{piece}",
                            n_chars=len(piece),
                        )
                    )
    return chunks


# --------------------------------------------------------------------------- #
# Stewards' Decisions: parseo a campos estructurados
# --------------------------------------------------------------------------- #

def _field(text: str, label: str, stops: list[str]) -> str | None:
    """Captura el valor de una etiqueta hasta la siguiente etiqueta conocida.

    OJO: en los PDFs de la FIA el valor puede ir en la MISMA linea que la etiqueta
    ('Infringement Breach of Article B1.6.3a...') o en la siguiente ('Fact\\nPit lane
    speeding...'). Por eso la etiqueta finaliza en salto de linea OPCIONAL, pero las
    etiquetas de parada se detectan al inicio de linea sin exigir que esten solas.
    """
    stop = "|".join(re.escape(s) for s in stops)
    pattern = rf"(?m)^[ \t]*{re.escape(label)}[ \t]*\n?(.+?)(?=\n[ \t]*(?:{stop})\b|\Z)"
    match = re.search(pattern, text, re.DOTALL)
    return normalize(match.group(1)).replace("\n", " ").strip() if match else None


ARTICLE_CITE_RE = re.compile(
    r"(?:Article|Art\.?)\s+([A-F]?\d+(?:\.\d+)*[a-z]?(?:\s*\([a-z]\))?)", re.IGNORECASE
)


def parse_decision(pdf_path: Path) -> Decision:
    pages = extract_pages(pdf_path)
    boiler = repeated_lines(pages, min_ratio=0.34)
    full = normalize("\n".join(strip_boilerplate(t, boiler) for _n, t in pages))

    stem = pdf_path.stem
    year = int(stem[:4]) if stem[:4].isdigit() else None
    first_line = next((ln.strip() for ln in full.splitlines() if ln.strip()), "")

    labels = [
        "Document", "Date", "Time", "No / Driver", "Competitor", "Session",
        "Fact", "Infringement", "Decision", "Reason", "From", "To", "Title", "Description",
    ]
    doc = Decision(
        doc_id=stem,
        year=year,
        event=first_line.title() if first_line else None,
        doc_number=(re.search(r"Document\s*\n\s*(\d+)", full) or [None, None])[1]
        if re.search(r"Document\s*\n\s*(\d+)", full) else None,
        date=_field(full, "Date", labels),
        session=_field(full, "Session", labels),
        team=_field(full, "Competitor", labels),
        fact=_field(full, "Fact", labels),
        infringement=_field(full, "Infringement", labels),
        decision=_field(full, "Decision", labels),
        reason=_field(full, "Reason", ["Competitors are reminded", "Garry", "From"]),
        page=len(pages),
        text=full,
    )

    driver_match = re.search(r"No\s*/\s*Driver\s*\n\s*(\d+)\s*-\s*([^\n]+)", full)
    if driver_match:
        doc.car, doc.driver = driver_match.group(1), driver_match.group(2).strip()

    cited = ARTICLE_CITE_RE.findall(" ".join(filter(None, [doc.infringement, doc.reason, doc.fact])))
    # '15' suelto = International Sporting Code, no un articulo de los reglamentos F1.
    doc.articles_cited = sorted({c.strip() for c in cited if c.strip() and c.strip() != "15"})

    header = (
        f"[Stewards Decision | {doc.event or ''} {doc.year or ''} | Doc {doc.doc_number or '?'} | "
        f"{doc.session or ''} | Car {doc.car or '?'} - {doc.driver or ''}]"
    )
    doc.embed_text = f"{header}\n\n{full}"
    doc.n_chars = len(full)
    return doc


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def discover_regulations() -> list[tuple[Path, int, str, str, str]]:
    found = []
    for pdf in sorted(REG_DIR.glob("*/*.pdf")):
        m = re.search(r"section_([A-F])_([a-z_]+)_iss(\d+)", pdf.stem)
        if not m:
            continue
        section = m.group(1)
        year = int(pdf.parent.name)
        doc_id = f"reg_{year}_{section}_{m.group(3)}"
        found.append((pdf, year, section, SECTION_NAMES.get(section, section), doc_id))
    return found


def adjuntar_imagenes_de_planos(chunks: list[Chunk], figuras_dir: Path) -> int:
    """Pega a cada chunk la imagen del plano que cita, si la cita.

    Que problema resuelve
    ---------------------
    El texto que cita los planos **ya estaba en el corpus** (medido: "Journal Bearing Diameter"
    aparece en 1 chunk, con su "(Appendix C3, Drawing 7)"). Asi que indexar ese texto otra vez no
    aportaria nada de recuperacion. **Lo que falta es la imagen**: el reglamento define sus terminos
    apuntando al dibujo, y sin el plano la definicion esta incompleta.

    Por que el mapa se lee de un fichero y no se calcula aqui
    --------------------------------------------------------
    Que fichero es el "Drawing 7" **no se puede deducir del PDF**: no hay marcadores, y las paginas
    del apendice tienen las figuras sin orden garantizado. Se establecio leyendo el rotulo de cada
    plano y comprobandolo contra una prediccion hecha de antemano
    (`scripts/verificar_mapa_dibujos.py`). El resultado se guarda como artefacto y aqui se consume.

    **Si el artefacto no existe, no se adjunta nada** y se dice: sin la correspondencia comprobada,
    adjuntar por posicion devolveria el plano equivocado — que parece correcto, y por eso es peor que
    no devolver ninguno.
    """
    mapa_path = figuras_dir / "mapa_dibujo_fichero.json"
    if not mapa_path.exists():
        return 0
    mapa = {int(k): v for k, v in json.loads(mapa_path.read_text(encoding="utf-8")).items()}
    if not mapa:
        return 0

    adjuntos = 0
    for chunk in chunks:
        citados = sorted({int(n) for n in re.findall(r"[Dd]rawing\s+(\d{1,2})", chunk.text or "")})
        disponibles = [n for n in citados if n in mapa]
        if not disponibles:
            continue
        chunk.drawings = disponibles
        # Barras normales, no las de Windows: la ruta viaja al metadato del indice y a la respuesta,
        # y `data\\outputs\\...` se lee mal fuera de Windows. Se normaliza aqui, en el origen.
        #
        # Y `relative_to` puede FALLAR: si las figuras no estan bajo la raiz del repo (por ejemplo en
        # una ruta de pruebas), lanza ValueError. Se prefiere la ruta relativa cuando se puede y la
        # absoluta cuando no, en vez de reventar: el catalogo de figuras puede vivir en otro sitio.
        rutas = []
        for n in disponibles:
            ruta = figuras_dir / mapa[n]
            try:
                rutas.append(ruta.relative_to(ROOT).as_posix())
            except ValueError:
                rutas.append(ruta.as_posix())
        chunk.images = rutas
        adjuntos += 1
    return adjuntos


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--stats", action="store_true", help="solo muestra estadisticas del corpus")
    args = parser.parse_args()

    regs = discover_regulations()
    decisions = sorted(p for p in DEC_DIR.glob("*.pdf"))
    if not regs and not decisions:
        print("ERROR: no hay PDFs en data/. Ejecuta antes los scripts de descarga.")
        return 1

    if args.stats:
        print(f"Reglamentos: {len(regs)} | Decisiones: {len(decisions)}")
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)

    all_chunks: list[Chunk] = []
    for pdf, year, section, name, doc_id in regs:
        chunks = chunk_regulation(pdf, year, section, name, doc_id)
        all_chunks.extend(chunks)
        sizes = [c.n_chars for c in chunks]
        print(
            f"{pdf.name}: {len(chunks)} chunks "
            f"(chars min/med/max = {min(sizes)}/{sorted(sizes)[len(sizes)//2]}/{max(sizes)})"
        )

    chunks_path = args.out_dir / "chunks.jsonl"
    # Los planos del Appendix C3, si su mapa esta verificado. Va ANTES de escribir para que el
    # chunks.jsonl salga ya con las imagenes: reindexar despues seria otro paso que se puede olvidar.
    adjuntos = adjuntar_imagenes_de_planos(all_chunks, ROOT / "data" / "outputs" / "pdf_images")
    if adjuntos:
        print(f"planos del Appendix C3 adjuntados a {adjuntos} chunks")
    else:
        print("sin mapa de planos verificado: no se adjunta ninguna imagen")

    with chunks_path.open("w", encoding="utf-8") as handle:
        for chunk in all_chunks:
            handle.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")

    parsed_decisions = [parse_decision(p) for p in decisions]
    decisions_path = args.out_dir / "decisions.jsonl"
    with decisions_path.open("w", encoding="utf-8") as handle:
        for dec in parsed_decisions:
            handle.write(json.dumps(asdict(dec), ensure_ascii=False) + "\n")

    with_citations = sum(1 for d in parsed_decisions if d.articles_cited)
    stats = {
        "generated_at": datetime.now(UTC).isoformat(),
        "regulations": {
            "documents": len(regs),
            "chunks": len(all_chunks),
            "avg_chars": round(sum(c.n_chars for c in all_chunks) / max(1, len(all_chunks)), 1),
        },
        "decisions": {
            "documents": len(parsed_decisions),
            "with_articles_cited": with_citations,
            "with_reason": sum(1 for d in parsed_decisions if d.reason),
            "with_session": sum(1 for d in parsed_decisions if d.session),
            "with_doc_number": sum(1 for d in parsed_decisions if d.doc_number),
        },
        "by_section": dict(Counter(c.section for c in all_chunks)),
    }
    (args.out_dir / "ingest_stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"\nDecisiones parseadas: {len(parsed_decisions)} ({with_citations} con articulos citados)")
    print(f"-> {chunks_path.relative_to(ROOT)}")
    print(f"-> {decisions_path.relative_to(ROOT)}")
    print(f"-> {args.out_dir.relative_to(ROOT)}/ingest_stats.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
