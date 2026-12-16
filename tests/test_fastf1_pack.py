"""Tests del adaptador FastF1 -> pack de triaje y del contrato de unidades."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.incident_triage.fastf1_pack import FASTF1_XY_SCALE, pack_from_fastf1_laps, pack_from_telemetry  # noqa: E402
from src.incident_triage.kinematics import SCHEMA_VERSION, UNITS, compute_kinematics  # noqa: E402


def _rows(offset_x: float, *, timedeltas: bool = False) -> list[dict]:
    rows = []
    for index in range(0, 21):
        t = index * 0.1
        rows.append(
            {
                "Time": timedelta(seconds=t) if timedeltas else t,
                "X": offset_x + index * 1.0,
                "Y": 10.0,
                "Speed": 200.0,
                "Brake": 0,
                "Throttle": 100.0,
            }
        )
    return rows


def test_pack_fastf1_convierte_decimetros_a_metros_y_recorta_ventana():
    pack = pack_from_telemetry(
        _rows(100.0),
        _rows(115.0),
        incident_id="ff-1",
        car_labels=("VER", "NOR"),
        t_center=1.0,
        half_window_s=0.3,
        title="Monza",
        source_meta={"year": 2024, "gp": "Monza"},
    )
    assert pack["cars"] == ["VER", "NOR"]
    assert pack["meta"]["schema_version"] == "triage-pack-2026.1"
    assert pack["meta"]["xy_scale"] == FASTF1_XY_SCALE
    assert pack["meta"]["units"]["x"] == "m"
    assert pack["meta"]["year"] == 2024
    ts = sorted({row["t"] for row in pack["rows"]})
    assert ts == [-0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3]
    first = next(row for row in pack["rows"] if row["car"] == "VER" and row["t"] == -0.3)
    # X=100 (decimos) -> 10 m; t=0.7 - 1.0 = -0.3
    assert abs(first["x"] - (100 + 7) * 0.1) < 1e-6
    assert abs(first["y"] - 1.0) < 1e-6
    assert first["brake"] == 0.0
    assert pack["meta"]["samples"]["VER"] == 7 and pack["meta"]["samples"]["NOR"] == 7


def test_pack_fastf1_acepta_lap_con_get_telemetry_y_timedelta():
    class FakeLap:
        def __init__(self, offset):
            self._rows = _rows(offset, timedeltas=True)

        def get_telemetry(self):
            return self._rows

    pack = pack_from_fastf1_laps(FakeLap(100.0), FakeLap(120.0), incident_id="ff-2", t_center=1.0, half_window_s=5.0)
    assert pack["cars"] == ["A", "B"]
    assert len(pack["rows"]) == 42
    # A y B están a 2 m de distancia (20 decimos) en la misma muestra
    kin = compute_kinematics(pack)
    assert kin["gap_m"] is not None
    assert abs(kin["gap_m"] - 2.0) < 0.05
    assert kin["collision_likely"] is True
    assert kin["gap_pre_m"] is not None


def test_pack_fastf1_descarta_filas_incompletas_y_avisa():
    rows_a = [{"Time": 0.0, "X": 10.0, "Y": 0.0, "Speed": 100.0}, {"Time": 0.1, "X": None, "Y": 0.0, "Speed": 100.0}]
    rows_b = [{"Time": 0.0, "X": 20.0, "Y": 0.0, "Speed": 99.0}]
    pack = pack_from_telemetry(rows_a, rows_b, incident_id="ff-3", half_window_s=1.0)
    assert len(pack["rows"]) == 2
    assert any("sin X/Y/Speed" in warning for warning in pack["meta"]["warnings"])
    assert any("menos de 2 muestras" in warning for warning in pack["meta"]["warnings"])
    kin = compute_kinematics(pack)
    assert kin["collision_likely"] is None or kin["collision_likely"] in (True, False)


def test_cinematica_expone_esquema_y_unidades_sin_inventar_desconocidos():
    kin = compute_kinematics({"incident_id": "vacio", "cars": ["A", "B"]})
    assert kin["schema_version"] == SCHEMA_VERSION
    assert kin["units"] == UNITS
    assert kin["gap_m"] is None
    assert kin["collision_likely"] is None
    assert kin["both_braking"] is None
    assert kin["warnings"]
