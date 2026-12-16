"""Hito 3.14 - Firma humana real de un expediente ya generado.

Toma un expediente que `analizar_incidente.py` dejo como "pendiente de revision" y lo
pasa por el mecanismo HITL: se muestra la propuesta, el comisario la aprueba, la corrige
o la rechaza, y el expediente firma quien, cuando y que cambio.

Sin LLM aqui: la firma es una decision de criterio de una persona. El `interrupt()` solo
pausa y el `Command(resume)` entrega la decision.

Uso:
    # 1) Lo que HAY que firmar (un expediente real pendiente):
    uv run python scripts/analizar_incidente.py incidente.mp4 \
        --finos 4 --vuelta 38 --gp Azerbaiyan --reglamento

    # 2) Firmarlo sobre el fichero que dejo la generacion. Por `clave` (su hash) o por ruta:
    uv run python scripts/aprobar_expediente.py --clave <hash> \
        --decision approve --firmado-por "M. García"

    # 3) Corregir (el humano manda y la correccion queda en `que_cambio`):
    uv run python scripts/aprobar_expediente.py --clave <hash> \
        --decision edit --sancion "No procede sancion (incidente de carrera)" \
        --firmado-por "J. Ruiz" --comentario "sin otra camara, no se puede afirmar"

    # Por ruta (si no sabes el hash), la firma tambien funciona:
    uv run python scripts/aprobar_expediente.py \
        data/outputs/expedientes/<hash>/expediente.json --decision approve ...

El resultado reescribe el expediente.json con la firma y confirma en consola el "que
cambio". El thread_id del HITL es la clave del expediente: cada expediente se reanuda por
su propia clave, igual que el Proyecto 2 reanuda cada conversacion por su thread.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.project3_forensic_steward.aprobacion import (  # noqa: E402
    construir_grafo,
    firmar,
    iniciar,
    make_checkpointer,
)
from src.project3_forensic_steward.case_file import render_firma  # noqa: E402


def _guardar(expediente: dict, ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(expediente, indent=2, ensure_ascii=False), encoding="utf-8")


def _regenerar_markdown_firma(ruta_md: Path, expediente: dict) -> str:
    """Reemplaza la seccion "Firma humana" del markdown por la version firmada.

    Solo cambia esa seccion (pendiente -> firmado); el resto del informe no depende de la
    firma. Se evita reconstruir el Expediente entero (Analisis, Observacion, Precedentes)
    regenerando todo: la firma se renderiza con `render_firma` sobre el dict firmado.
    Devuelve el markdown nuevo (o el original si no hay seccion) para regenerar el PDF.
    """
    if not ruta_md.exists():
        return ""
    md = ruta_md.read_text(encoding="utf-8")
    # Localiza la cabecera "Firma humana" (la seccion penultima; tras ella viene Trazabilidad).
    import re as _re

    cabecera = _re.search(r"^## \d+\. Firma humana.*$", md, _re.MULTILINE)
    if not cabecera:
        return md
    siguiente = md[cabecera.end():].find("\n## ")
    fin = cabecera.end() + siguiente if siguiente != -1 else len(md)
    bloque_nuevo = "\n".join(render_firma(expediente))
    md_nuevo = md[: cabecera.start()] + cabecera.group(0) + "\n" + bloque_nuevo + md[fin:]
    ruta_md.write_text(md_nuevo, encoding="utf-8")
    return md_nuevo


def _regenerar_pdf_firmado(ruta_md: Path, expediente: dict, md_nuevo: str) -> None:
    """Regenera el PDF si existia, leyendo el markdown ya firmado (mismo texto que el .md)."""
    ruta_pdf = ruta_md.with_name("expediente.pdf")
    if not ruta_pdf.exists() or not md_nuevo:
        return
    from types import SimpleNamespace

    from src.project3_forensic_steward.informe_pdf import expediente_a_pdf

    tira = expediente.get("tira")
    firmado = SimpleNamespace(
        analisis=SimpleNamespace(clave=str(expediente.get("clave") or ruta_md.parent.name)),
        tira=Path(str(tira)) if tira else None,
        markdown=lambda: md_nuevo,
    )
    expediente_a_pdf(firmado, destino=ruta_md.parent)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ruta", nargs="?", type=Path, default=None,
                        help="expediente.json a firmar (alternativa a --clave)")
    parser.add_argument("--clave", default=None, help="hash (clave) del expediente a firmar")
    parser.add_argument("--decision", default=None, choices=["approve", "edit", "reject"])
    parser.add_argument("--firmado-por", default="", help="quien firma (obligatorio en la practica)")
    parser.add_argument("--comentario", default=None)
    parser.add_argument("--sancion", default=None, help="sancion corregida (solo con --decision edit)")
    parser.add_argument("--revisar", action="store_true",
                        help="solo muestra la propuesta pendiente y no firma (para ver que hay que revisar)")
    args = parser.parse_args()

    # Resolver el expediente: por clave o por ruta directa.
    if args.ruta is not None:
        ruta = args.ruta
    elif args.clave:
        ruta = RAIZ / "data" / "outputs" / "expedientes" / args.clave / "expediente.json"
    else:
        parser.error("da el expediente por --clave <hash> o por ruta")
    if not ruta.exists():
        print(f"No existe el expediente: {ruta}")
        return 1
    expediente = json.loads(ruta.read_text(encoding="utf-8"))
    clave = expediente.get("clave") or ruta.parent.name

    # Siempre con checkpointer: sin estado persistido no hay HITL que reanudar.
    grafo = construir_grafo(make_checkpointer())

    # Modo revision: solo mostrar la propuesta que hay que firmar.
    if args.revisar:
        _, pendiente = iniciar(expediente, clave, graph=grafo)
        if pendiente is None:
            print("El expediente no requirio pausa (no se pudo arrancar la revision).")
            return 1
        print("PROPUESTA POR REVISAR:")
        print(f"  clave      : {pendiente['clave']}")
        print(f"  video      : {pendiente['video']}")
        print(f"  categoria  : {pendiente['categoria'] or 'NO determinada'}")
        print(f"  sancion    : {pendiente['sancion_propuesta']}")
        print(f"  articulos  : {', '.join(pendiente['articulos']) or '—'}")
        print("  opciones   : " + ", ".join(pendiente["opciones"]))
        print("\n(El grafo quedo pausado en ese thread. Reanuda con --decision.)")
        return 0

    # Firmar de verdad.
    if not args.decision:
        parser.error("indica --decision para firmar (o --revisar para solo ver la propuesta)")
    if args.decision == "edit" and not args.sancion:
        print("ERROR: --decision edit requiere --sancion <texto corregido>")
        return 2

    # Si el hilo no tiene ya una revision pausada (p. ej. se firma sin haber pasado por
    # --revisar), se arranca ahora: `resume` necesita un interrupt previo en el checkpointer.
    snapshot = grafo.get_state({"configurable": {"thread_id": clave}})
    if not getattr(snapshot, "interrupts", ()):
        _, pendiente = iniciar(expediente, clave, graph=grafo)
        if pendiente is None:
            print("El expediente no entro en revision; no se puede firmar.")
            return 1

    firmado = firmar(
        clave,
        args.decision,
        firmado_por=args.firmado_por,
        comentario=args.comentario,
        sancion_corregida=args.sancion,
        graph=grafo,
    )
    _guardar(firmado, ruta)
    # Se regenera la seccion de firma del markdown ya generado: el informe que se lee debe
    # reflejar que quedo firmado, quien y que cambio (no puede quedar diciendo "pendiente").
    md_nuevo = _regenerar_markdown_firma(ruta.with_name("expediente.md"), firmado)
    _regenerar_pdf_firmado(ruta.with_name("expediente.md"), firmado, md_nuevo)
    print(f"Expediente firmado por {args.firmado_por or '(sin nombre)'}:")
    print(f"  decision  : {firmado['decision_humana']}")
    print(f"  sancion   : {firmado['sancion_propuesta']}")
    cambio = firmado.get("que_cambio") or []
    print(f"  que cambio: {', '.join(cambio) if cambio else 'nada (aprobado tal cual)'}")
    print(f"\n  {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())