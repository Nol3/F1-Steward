"""Genera la tarjeta social (1200x630) de F1-Steward para GitHub/Vercel/OG."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend" / "public" / "og-image.png"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main() -> int:
    width, height = 1200, 630
    image = Image.new("RGB", (width, height), "#050a18")
    draw = ImageDraw.Draw(image)
    # Gradiente vertical suave.
    for y in range(height):
        ratio = y / height
        r = int(5 + 8 * ratio)
        g = int(10 + 18 * ratio)
        b = int(24 + 34 * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    # Rejillas y acentos.
    for x in range(0, width, 40):
        draw.line([(x, 0), (x, height)], fill=(14, 24, 42), width=1)
    for y in range(0, height, 40):
        draw.line([(0, y), (width, y)], fill=(14, 24, 42), width=1)
    draw.rectangle([0, 0, 16, height], fill="#38bdf8")
    draw.ellipse([880, -120, 1320, 320], fill="#0c1c35")
    draw.ellipse([1000, 430, 1240, 670], fill="#0a162c")

    eyebrow = _font(26, bold=True)
    title = _font(86, bold=True)
    subtitle = _font(34)
    small = _font(24)
    badge = _font(22, bold=True)

    draw.text((68, 86), "F1-STEWARD  ·  EXPLAINABLE RACE STEWARD", font=eyebrow, fill="#38bdf8")
    draw.text((68, 140), "F1-Steward", font=title, fill="#ffffff")
    draw.text((70, 252), "RAG con citas verificadas · Telemetría FastF1", font=subtitle, fill="#cbd5e1")
    draw.text((70, 300), "Vídeo forense firmado · Triaje determinista", font=subtitle, fill="#cbd5e1")

    chips = [
        ("506 tests · CI verde", 70),
        ("74,33 % cobertura", 370),
        ("LangGraph · HITL", 680),
        ("MIT · demo pública", 940),
    ]
    for text, x in chips:
        box = draw.textbbox((0, 0), text, font=badge)
        w = box[2] - box[0] + 32
        draw.rounded_rectangle([x, 392, x + w, 448], radius=14, fill="#0f2238", outline="#1e4b6e", width=2)
        draw.text((x + 16, 407), text, font=badge, fill="#e2e8f0")

    draw.text((70, 506), "github.com/Nol3/F1-Steward", font=_font(30, bold=True), fill="#38bdf8")
    draw.text((70, 550), "Demo: nol3.vercel.app/demos/f1-steward/", font=small, fill="#94a3b8")
    draw.text((760, 550), "F1 · RAG · LangGraph · FastAPI · React", font=small, fill="#64748b")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT, "PNG", optimize=True)
    print(f"escrito {OUT} ({OUT.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
