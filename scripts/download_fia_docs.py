"""Descarga los reglamentos oficiales de F1 desde el portal de documentos de la FIA.

Uso:
    uv run python scripts/download_fia_docs.py                 # temporada actual, secciones A/B/C/F
    uv run python scripts/download_fia_docs.py --year 2025     # otra temporada
    uv run python scripts/download_fia_docs.py --all-sections  # incluye D/E (financiero) y C de 2027

Por que un script y no descargas a mano:
  - Las URLs del portal FIA llevan sufijos aleatorios (`..._iss_08_-_2026-08-05_7.pdf`), asi que
    hay que parsear el indice en vez de construir la URL.
  - Queremos la ULTIMA issue de cada seccion (los reglamentos se re-publican varias veces al ano).
  - Dejamos un manifest con sha256 para poder auditar que el corpus no cambio bajo los pies.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import requests

FIA_INDEX_URL = "https://www.fia.com/regulation/category/110"
# Secciones utiles para el Proyecto 1 (Virtual Steward). D/E son financieras: fuera de alcance.
CORE_SECTIONS = {"A": "general_provisions", "B": "sporting", "C": "technical", "F": "operational"}
ALL_SECTIONS = {**CORE_SECTIONS, "D": "financial_f1_teams", "E": "financial_pu_manufacturers"}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
    )
}
PDF_HREF_RE = re.compile(r'href="([^"]+\.pdf)"', re.IGNORECASE)
# "fia_2026_f1_regulations_-_section_b_sporting_-_iss_08_-_2026-08-05_7.pdf"
FILENAME_RE = re.compile(
    r"fia_(?P<year>\d{4})_f1_regulations[_-]+section[_-](?P<section>[a-f])"
    r"[_-]+(?P<name>[a-z_]+)[_-]+iss[_-]?(?P<issue>\d+)",
    re.IGNORECASE,
)

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "fia_regulations"
MANIFEST = OUT_DIR / "manifest.json"


def fetch_index() -> str:
    resp = requests.get(FIA_INDEX_URL, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    return resp.text


def parse_regulations(html: str) -> list[dict]:
    """Devuelve todas las entradas de reglamento con (year, section, issue, url)."""
    found: dict[str, dict] = {}
    for href in PDF_HREF_RE.findall(html):
        url = href if href.startswith("http") else f"https://www.fia.com{href}"
        filename = url.rsplit("/", 1)[-1]
        match = FILENAME_RE.search(filename)
        if not match:
            continue
        entry = {
            "year": int(match.group("year")),
            "section": match.group("section").upper(),
            "name": match.group("name").strip("_-"),
            "issue": int(match.group("issue")),
            "url": url,
            "filename": filename,
        }
        # Nos quedamos con la issue mas alta de cada (year, section).
        key = f"{entry['year']}-{entry['section']}"
        if key not in found or entry["issue"] > found[key]["issue"]:
            found[key] = entry
    return sorted(found.values(), key=lambda e: (e["year"], e["section"]))


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(entry: dict, target: Path, force: bool = False) -> dict:
    if target.exists() and not force:
        print(f"  [skip] ya existe: {target.name} ({target.stat().st_size / 1e6:.2f} MB)")
        return {"status": "cached", "path": str(target.relative_to(ROOT))}

    print(f"  [get ] {entry['url']}")
    resp = requests.get(entry["url"], headers=HEADERS, timeout=180, stream=True)
    resp.raise_for_status()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".pdf.part")
    with tmp.open("wb") as handle:
        for chunk in resp.iter_content(1 << 20):
            handle.write(chunk)
    tmp.replace(target)
    size_mb = target.stat().st_size / 1e6
    print(f"  [ok  ] {target.name} -> {size_mb:.2f} MB")
    return {"status": "downloaded", "path": str(target.relative_to(ROOT))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=date.today().year)
    parser.add_argument("--all-sections", action="store_true")
    parser.add_argument("--force", action="store_true", help="re-descarga aunque exista")
    args = parser.parse_args()

    sections = ALL_SECTIONS if args.all_sections else CORE_SECTIONS
    print(f"Indice FIA: {FIA_INDEX_URL}")
    html = fetch_index()
    entries = parse_regulations(html)
    print(f"Reglamentos detectados en el indice: {len(entries)}")

    selected = [
        e
        for e in entries
        if e["year"] == args.year and e["section"] in sections
    ]
    if not selected:
        print(f"ERROR: no se encontraron reglamentos de {args.year}.", file=sys.stderr)
        return 1

    manifest: dict = {}
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    results = []
    for entry in selected:
        target = OUT_DIR / str(entry["year"]) / (
            f"section_{entry['section']}_{entry['name']}_iss{entry['issue']:02d}.pdf"
        )
        print(f"Section {entry['section']} ({entry['name']}) iss {entry['issue']:02d}")
        info = download(entry, target, force=args.force)
        info.update(
            {
                "year": entry["year"],
                "section": entry["section"],
                "issue": entry["issue"],
                "url": entry["url"],
                "sha256": sha256_of(target),
                "bytes": target.stat().st_size,
            }
        )
        results.append(info)
        manifest[f"{entry['year']}-{entry['section']}"] = info

    MANIFEST.write_text(
        json.dumps(
            {"fetched_at": datetime.now(UTC).isoformat(), "docs": manifest},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nManifest: {MANIFEST.relative_to(ROOT)}")
    total = sum(r["bytes"] for r in results)
    print(f"Total: {len(results)} PDFs, {total / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
