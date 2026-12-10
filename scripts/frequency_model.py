"""Separate historical frequency evidence from explicit draft schedules."""
import csv
from pathlib import Path
from decimal import Decimal
import math

DEFAULT = Path(__file__).resolve().parents[1] / "research" / "frequency-evidence.csv"


def load_frequency_evidence(path=DEFAULT):
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rid = row["route_id"]
            if rid in out:
                raise ValueError(f"Duplicate frequency row: {rid}")
            for key in ("etlf_peak_min", "etlf_cycle_km", "pso_2024_weekday_peak_min",
                        "pso_2024_cycle_km", "preview_lv_min", "preview_sab_min"):
                v = Decimal(row[key])
                if not v.is_finite() or v <= 0:
                    raise ValueError(f"Invalid {key} for {rid}")
                row[key] = float(v)
            for key in ("etlf_fleet", "pso_2024_peak_fleet"):
                row[key] = int(row[key])
                if row[key] <= 0:
                    raise ValueError(f"Invalid {key} for {rid}")
            if row["preview_basis"] != "estimated_pso_x2":
                raise ValueError(f"Unknown preview evidence policy: {rid}")
            if any(row[key] != 2 * row["pso_2024_weekday_peak_min"]
                   for key in ("preview_lv_min", "preview_sab_min")):
                raise ValueError(f"Preview value no longer matches documented estimate: {rid}")
            out[rid] = row
    if not out:
        raise ValueError("Frequency evidence is empty")
    return out


def preview_headway_seconds(row, service):
    key = {"LV": "preview_lv_min", "SAB": "preview_sab_min"}[service]
    return int(Decimal(str(row[key])) * 60)


def theoretical_fleet_floor(cycle_seconds, headway_seconds):
    """Illustrative lower bound only; no terminal recovery or deadhead."""
    if cycle_seconds <= 0 or headway_seconds <= 0:
        raise ValueError("Invalid cycle or headway")
    return math.ceil(cycle_seconds / headway_seconds)
