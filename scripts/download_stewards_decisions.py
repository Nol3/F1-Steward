"""Descarga el corpus de Stewards' Decisions (Proyecto 1: FIA Virtual Steward).

Fuente: documentos oficiales de la FIA en https://www.fia.com/system/files/decision-document/.
El portal de la FIA no expone un listado navegable sin JS, asi que el corpus se semilla con
URLs descubiertas y verificadas (data/stewards_decisions/_discovered_urls.json). Ampliar el
corpus = anadir entradas a ese JSON (o re-ejecutar scripts/discover_decisions.py).

Uso:
    uv run python scripts/download_stewards_decisions.py
    uv run python scripts/download_stewards_decisions.py --limit 20

Salida:
    data/stewards_decisions/*.pdf
    data/stewards_decisions/manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "stewards_decisions"
URLS_FILE = OUT_DIR / "_discovered_urls.json"
MANIFEST = OUT_DIR / "manifest.json"
BASE = "https://www.fia.com/system/files/decision-document/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
    )
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_meta(filename: str) -> dict:
    """Extrae year/gp/tipo/coche del nombre de fichero para los metadatos del RAG."""
    stem = filename.removesuffix(".pdf")
    parts = stem.split("_-_")
    year = stem[:4] if stem[:4].isdigit() else None
    kind = "decision"
    for candidate in ("decision", "infringement", "summons", "offence"):
        if f"_{candidate}_" in stem:
            kind = candidate
            break
    car = None
    for part in parts:
        if part.startswith("car_"):
            car = part.split("_")[1]
    return {
        "year": int(year) if year else None,
        "event": parts[0][5:].replace("_", " ") if len(parts) > 1 else None,
        "kind": kind,
        "car": car,
        "subject": parts[-1].replace("_", " ").strip() if parts else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0, help="maximo de PDFs nuevos a descargar")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if not URLS_FILE.exists():
        print(f"ERROR: falta {URLS_FILE.relative_to(ROOT)}", file=sys.stderr)
        return 1

    data = json.loads(URLS_FILE.read_text(encoding="utf-8"))
    entries = data.get("decisions", data)
    if not isinstance(entries, dict):
        print("ERROR: formato inesperado en el JSON de URLs", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    docs = manifest.get("docs", {})

    downloaded = cached = failed = 0
    for filename, meta in sorted(entries.items()):
        target = OUT_DIR / filename
        url = meta.get("url") or f"{BASE}{filename}"

        if target.exists() and not args.force:
            cached += 1
            docs[filename] = {**parse_meta(filename), "sha256": sha256_of(target),
                              "bytes": target.stat().st_size, "url": url, "status": "cached"}
            continue
        if args.limit and downloaded >= args.limit:
            break

        try:
            resp = requests.get(url, headers=HEADERS, timeout=120)
            resp.raise_for_status()
            if not resp.content.startswith(b"%PDF"):
                raise ValueError("la respuesta no es un PDF")
            target.write_bytes(resp.content)
            docs[filename] = {**parse_meta(filename), "sha256": sha256_of(target),
                              "bytes": target.stat().st_size, "url": url, "status": "downloaded"}
            downloaded += 1
            print(f"  [ok] {filename} ({target.stat().st_size / 1024:.0f} KB)")
        except Exception as exc:
            failed += 1
            docs[filename] = {"url": url, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            print(f"  [X ] {filename}: {type(exc).__name__}: {exc}")

    MANIFEST.write_text(
        json.dumps(
            {"fetched_at": datetime.now(UTC).isoformat(), "count": len(docs), "docs": docs},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    ok = sum(1 for d in docs.values() if d.get("status") in ("downloaded", "cached"))
    total = sum(d.get("bytes", 0) for d in docs.values())
    print(f"\nDescargados: {downloaded} | ya en disco: {cached} | fallos: {failed}")
    print(f"Corpus: {ok} PDFs, {total / 1e6:.2f} MB -> {OUT_DIR.relative_to(ROOT)}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
