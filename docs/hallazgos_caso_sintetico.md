# Caso sintético publicable (P1.9) — informe reproducible

Fecha: 2026-12-16. Archivos redistribuibles (MIT) en `docs/demo/caso_sintetico/`:

- `incidente_sintetico.mp4` — clip de 4 s, 640×360, 10 fps, generado con Pillow + ffmpeg
  (`scripts/generar_caso_sintetico.py`). Dos coches sintéticos convergen y contactan en t = 2,4 s.
  Sin metraje de TV, sin logos, sin copyright de terceros.
- `expediente_firmado.pdf` / `.md` / `.json` — expediente del Steward forense firmado por un humano.
- `tira.png` — tira de fotogramas anotada que adjunta el expediente.

## Qué pasó (sin maquillar)

1. `scripts/analizar_incidente.py data/incidentes/demo_sintetico_incidente.mp4 --finos 4
   --model deepseek-v4.1-flash` tardó 59,6 s, gastó 1 861 / 1 951 tokens y costó $0,0029.
2. Los 4 fotogramas enviados al modelo cubren t = 0,01–2,11 s, por lo que **el contacto (t = 2,4 s)
   queda fuera de la observación**. El modelo respondió «no se observa contacto» y el pipeline
   propuso: **«No concluyente: hay indicios de incidente pero el contacto no es visible. Requiere
   revisión humana con otra cámara»**. Es el comportamiento que se busca: se abstiene en vez de
   inventar.
3. Un comisario revisa el clip completo y **corrige** la sanción a «Penalización de 10 segundos
   (contacto en t=2.4 s)» con `--decision edit --firmado-por "Comisario Demo"`. El expediente
   registra `decision_humana="edit"`, `que_cambio=["sancion corregida por el humano"]`, quién y
   cuándo; el markdown y el PDF se regeneran con la firma visible.

## Reproducir

```bash
uv run python scripts/generar_caso_sintetico.py
uv run python scripts/analizar_incidente.py data/incidentes/demo_sintetico_incidente.mp4 \
    --finos 4 --model deepseek-v4.1-flash
uv run python scripts/aprobar_expediente.py --clave <clave> --decision edit \
    --sancion "Penalizacion de 10 segundos (contacto en t=2.4 s)" \
    --firmado-por "Comisario Demo" --comentario "..."
```

El modelo de visión elegido (`deepseek-v4.1-flash`) es el vigente en el catálogo de OpenCode Go;
el resultado de la observación puede variar entre modelos/versiones, pero el expediente firmado,
el PDF y la corrección humana del repositorio son los medidos con ese modelo y esa fecha.

Guion de vídeo de 2–3 min con la corrección humana visible: `docs/guion_video_demo.md`.
