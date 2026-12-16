"""Mide el detector de incidentes contra el ground truth de la FIA (sprint de Singapur 2026).

Que hace
--------
Los mensajes de direccion de carrera de la FIA dicen, incidente a incidente, los coches implicados y
la decision. Es ground truth gratis y firmado por la FIA. Aqui se contrasta con los candidatos que
produce `incidents.py` a partir de la TELEMETRIA.

Por que la ventana de carrera importa
-------------------------------------
`SessionTime` arranca mucho antes de la salida: en este sprint la vuelta 1 empieza en t=4735.8 s
(79 min de previa). En la parrilla los coches estan a metros unos de otros, asi que **cualquier
candidato anterior a la salida es ruido de formacion**, no un incidente.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import fastf1  # noqa: E402

CAND = RAIZ / "data" / "outputs" / "sprint_singapur_candidatos.json"


def main() -> int:
    fastf1.Cache.enable_cache(str(RAIZ / "data" / "f1_cache"))
    s = fastf1.get_session(2026, 17, "Sprint")
    # Carga COMPLETA a proposito. `t0_date` (la referencia de tiempo) no la puebla ninguna combinacion
    # parcial de banderas: con `messages=True` a secas, o anadiendo `laps=True`, sigue sin cargar y
    # revienta con DataNotLoadedError. Cuesta ~16 s con la cache poblada, y se paga una vez.
    s.load()

    # La salida: cuando empieza la vuelta 1. Antes de eso es previa.
    t_salida = float(s.laps["LapStartTime"].dropna().iloc[0].total_seconds())
    t_fin = float(s.laps["LapStartTime"].dropna().iloc[-1].total_seconds()) + 120

    # --- Ground truth: los incidentes que la FIA anoto, agrupados por (coches, tiempo local) ---
    rc = s.race_control_messages
    inc = rc[rc["Message"].str.contains("INCIDENT INVOLVING", case=False, na=False)]
    casos: dict[str, dict] = {}
    for _, m in inc.iterrows():
        coches = sorted({int(c) for c in
                         re.findall(r"\bCAR[S]?\s+(\d+)", m["Message"])
                         + re.findall(r"AND\s+(\d+)\s*\(", m["Message"])})
        # El tiempo local entre parentesis identifica el incidente y se repite en todos sus mensajes.
        local = re.search(r"\((\d{2}:\d{2}:\d{2})\)", m["Message"])
        clave = local.group(1) if local else f"{m['Lap']}-{m['Time']}"
        ts = (m["Time"] - s.t0_date).total_seconds()
        caso = casos.setdefault(clave, {"coches": coches, "t_noted": None, "t_ult": ts,
                                        "vueltas": set(), "mensajes": []})
        caso["coches"] = sorted(set(caso["coches"]) | set(coches))
        caso["vueltas"].add(int(m["Lap"]) if m["Lap"] == m["Lap"] else 0)
        caso["mensajes"].append(m["Message"][:70])
        if "NOTED" in m["Message"] and caso["t_noted"] is None:
            caso["t_noted"] = ts
        caso["t_ult"] = max(caso["t_ult"], ts)

    print(f"salida (vuelta 1) en t={t_salida:.1f}s | ultima vuelta desde t={t_fin:.1f}s")
    print(f"\nGROUND TRUTH: {len(casos)} incidentes anotados por la FIA")
    for clave, c in sorted(casos.items(), key=lambda x: x[1]["t_noted"] or x[1]["t_ult"]):
        t = c["t_noted"] or c["t_ult"]
        print(f"  {clave}  t={t:>7.1f}s  coches={str(c['coches']):<12} vueltas={sorted(c['vueltas'])}")

    # --- Los candidatos del detector ---
    datos = json.loads(CAND.read_text(encoding="utf-8"))
    cands = datos["candidatos"]
    proxi = [c for c in cands if c.get("tipo") == "proximidad"]
    salidas = [c for c in cands if c.get("tipo") == "salida_de_pista"]
    en_carrera = [c for c in proxi if t_salida <= c["t"] <= t_fin]
    antes = [c for c in proxi if c["t"] < t_salida]

    print(f"\nDETECTOR: {len(cands)} candidatos -> {len(proxi)} de proximidad, {len(salidas)} de salida de pista")
    print(f"  ANTES de la salida (parrilla/formacion): {len(antes)}")
    print(f"  EN la ventana de carrera: {len(en_carrera)}")

    # --- Emparejamiento ---
    print(f"\n{'incidente (FIA)':<14} {'t FIA':>9} {'coches':<10} {'candidato mas cercano':>22} veredicto")
    print("-" * 88)
    aciertos = 0
    for clave, c in sorted(casos.items(), key=lambda x: x[1]["t_noted"] or x[1]["t_ult"]):
        t_fia = c["t_noted"] or c["t_ult"]
        # Un candidato acierta si comparte al menos un coche Y cae en +-20 s del aviso de la FIA.
        cerca = [x for x in proxi
                 if set(map(str, x.get("pilotos") or [])) & set(map(str, c["coches"]))
                 and abs(x["t"] - t_fia) <= 20]
        if cerca:
            aciertos += 1
            mejor = min(cerca, key=lambda x: abs(x["t"] - t_fia))
            ver = f"SI (dt={mejor['t'] - t_fia:+.1f}s)"
            donde = f"t={mejor['t']:.1f}s {mejor.get('pilotos')}"
        else:
            ver = "NO"
            donde = "-"
        print(f"  {clave:<12} {t_fia:>9.1f} {str(c['coches']):<10} {donde:>22} {ver}")

    print(f"\nRECALL: {aciertos}/{len(casos)} = {100 * aciertos / len(casos):.0f} %")
    print(f"PRECISION: {aciertos}/{len(en_carrera)} candidatos en carrera = "
          f"{100 * aciertos / max(len(en_carrera), 1):.1f} %"
          if en_carrera else "PRECISION: no hay candidatos en carrera")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
