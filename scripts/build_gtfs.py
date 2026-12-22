"""Build the GTFS feed for SIVA Valledupar from the archived SIVAlliu snapshot.

Inputs: data/sivalliu (raw API snapshot), research/r513l-candidate-patterns.json,
and the corrected patterns produced by scripts/validate_geometry.py.
Output: build/gtfs/*.txt, build/gtfs-valledupar.zip, build/build-report.json.

Everything schedule-related is an estimate; see ASSUMPTIONS and research/*.md.
"""
import argparse
import calendar
import csv
import json
import math
import re
import sys
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_geometry as vg  # noqa: E402
from stop_names import normalize_name
from frequency_model import load_frequency_evidence, preview_headway_seconds, theoretical_fleet_floor

ROOT = Path("data/sivalliu")
OUT = Path("build/gtfs")
ZIP = Path("build/gtfs-valledupar.zip")
REPORT = Path("build/build-report.json")

CALENDAR_MONTHS = 3     # rolling window from the build date; the release workflow rebuilds monthly
ROUTE_NOTE = "Frecuencias y tiempos de recorrido estimados; SIVA no publica una programación por ruta."
SPEED_KMH = 22          # assumed commercial speed incl. dwell (Moovit loop times imply 22-26 km/h)
MAX_STOP_DISTANCE = 50  # m; stops further from their shape are left out and reported
SERVICES = {            # Advertised service span, NOT directional first/last dispatches.
    "LV": dict(days=(1, 1, 1, 1, 1, 0, 0), start="05:00:00", close="20:00:00"),
    "SAB": dict(days=(0, 0, 0, 0, 0, 1, 0), start="06:00:00", close="19:00:00"),
}
FARE = dict(price="3300.00", currency="COP", valid_to="2026-12-31")  # Verified 2026 price; 2027 and transfer terms unverified

# Source route -> public route. Frequency evidence is maintained in research/frequency-evidence.csv.
ROUTES = {
    "R100": dict(short="100", long="P. Milagros / Hurtado - P. Milagros", loop=True),
    "R101": dict(short="101", long="P. Milagros / Hurtado - P. Milagros", loop=True),
    "R214": dict(short="214", long="V. Dariana / Centro - Los Cocos"),
    "R313": dict(short="313", long="L. Morales / Centro - Mercado"),
    "R316": dict(short="316", long="Terminal / Aeropuerto - Río Guatapurí"),
    "R412": dict(short="412", long="450 Años / Centro - V. Rosario"),
    "R513": dict(short="513", long="Lorenzo Morales / Terminal - Centro", candidate="R513L"),
    "R515": dict(short="515", long="La Nevada / Centro - C.C Mayales"),
    "R561": dict(short="561", long="D. Alberto / Loperena - Mercado"),
    "R562": dict(short="562", long="Terminal - Bello Horizonte / La Nevada"),
}
EXCLUDED = {
    "R-TUR": "Festival tourist route (25 Apr - 2 May 2026 only)",
    "R313L": "Variant without public evidence of separate service",
    "R515N": "Variant without public evidence of separate service",
    "R561DA": "Variant without public evidence of separate service",
    "R513L": "Used as current R513 alignment (temporary extension 20-09-2025)",
}


def end_date(start):
    """Last day of the rolling calendar."""
    year, month = divmod(start.year * 12 + start.month - 1 + CALENDAR_MONTHS, 12)
    day = min(start.day, calendar.monthrange(year, month + 1)[1])
    return date(year, month + 1, day) - timedelta(days=1)


def holidays_between(a, b):
    import holidays
    return sorted(d for d in holidays.Colombia(years=range(a.year, b.year + 1)) if a <= d <= b)


def length(points):
    total, out = 0.0, [0.0]
    for p, q in zip(points, points[1:]):
        (x1, y1), (x2, y2) = vg.xy(p), vg.xy(q)
        total += math.hypot(x2 - x1, y2 - y1)
        out.append(total)
    return out


def clean(name):
    """Headsign from a terminal stop name: drop 'PIR ' prefix and I/R direction suffix."""
    name = re.sub(r"^PIR\s+", "", name)
    name = re.sub(r"\s+[IR]$", "", name)
    return name.title() if name.isupper() else name


def reversed_pattern(p):
    """SIVAlliu stores lines and stops from the end of a trip to its start.

    The source itself says so: IDA starts at start_stop ("PIR ... I") and REGRESO ends at
    end_stop ("PIR ... R"). One-way streets and the side of the road of the stops agree.
    """
    total = length(p["shape"])[-1]
    return dict(heading=p["heading"], shape=p["shape"][::-1],
                stops=[dict(s, along_m=max(0.0, total - s["along_m"])) for s in p["stops"][::-1]])


def text_color(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "000000" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "FFFFFF"


def hms(seconds):
    s = int(round(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def to_sec(t):
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


def candidate_patterns(name, stop_map):
    """R513: reconstructed stop patterns projected on the R513L shapes."""
    cfg = json.loads(Path("research/r513l-candidate-patterns.json").read_text())
    poly = json.loads((ROOT / "routes" / f"{name}.json").read_text())["data"]["polyline"][0]
    out = []
    for p in cfg["patterns"]:
        shape = poly[p["shape_direction"]]
        rows = []
        for s in p["stops"]:
            q = vg.project({"longitude": s["lon"], "latitude": s["lat"]}, shape,
                           s["along_m"])  # prefer the reviewed chainage on loops
            rows.append(dict(source_stop_id=s["source_stop_id"], stop_id=stop_map[s["source_stop_id"]],
                             distance_m=q["distance"], along_m=q["along"]))
        out.append(dict(heading=p["heading"], shape=shape, stops=rows))
    return out


def frequency_window(service, duration):
    """Provisional dispatch span: finish a trip by the advertised system close.
    GTFS end_time is exclusive; use a whole-minute cutoff conservatively.
    This is not a verified terminal-specific last departure.
    """
    start = to_sec(service["start"])
    close = to_sec(service["close"])
    end = ((close - math.ceil(duration)) // 60) * 60
    if end <= start:
        raise ValueError("Trip duration exceeds available service window")
    return service["start"], hms(end)


def fare_v2_tables(start, end):
    """Confirmed general boarding price only; no invented 2027 or transfer rule."""
    fare_end = min(end, date.fromisoformat(FARE["valid_to"]))
    if fare_end < start:
        return {}, []
    fare_calendar = [dict(service_id="FARE_2026", monday=1, tuesday=1, wednesday=1, thursday=1,
                     friday=1, saturday=1, sunday=1, start_date=start.strftime("%Y%m%d"),
                     end_date=fare_end.strftime("%Y%m%d"))]
    return {
        "fare_products": [dict(fare_product_id="SIVA_2026", fare_product_name="Tarifa general 2026",
                               amount=FARE["price"], currency=FARE["currency"])],
        "timeframes": [dict(timeframe_group_id="SIVA_TARIFF_2026", start_time="00:00:00",
                            end_time="24:00:00", service_id="FARE_2026")],
        "fare_leg_rules": [dict(from_timeframe_group_id="SIVA_TARIFF_2026", fare_product_id="SIVA_2026")],
    }, fare_calendar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphhopper-times", action="store_true", help="Estimate times along source shapes using bus routing; fall back per pattern")
    parser.add_argument("--start", type=date.fromisoformat, default=datetime.now(ZoneInfo("America/Bogota")).date(),
                        help="First service date (default: today in Colombia)")
    args = parser.parse_args()
    START, END = args.start, end_date(args.start)
    feed_version = START.strftime("%Y%m%d")
    evidence = load_frequency_evidence()
    if set(evidence) != {cfg["short"] for cfg in ROUTES.values()}:
        raise ValueError("Frequency register must cover exactly all regular routes")
    vg.main()  # regenerates geometry-review/ (corrected shapes and ordered stops)
    patterns = json.loads(Path("geometry-review/ordered-patterns.json").read_text())
    physical = {s["stop_id"]: s for s in json.loads(Path("geometry-review/stops.json").read_text())}
    stop_map = {int(k): v for k, v in json.loads(Path("geometry-review/stop-id-map.json").read_text()).items()}
    network = json.loads((ROOT / "network.json").read_text())["data"]
    colors = {r["short_name"]: r["color"] for r in network["routes"]}
    by_route = {}
    for p in patterns:
        by_route.setdefault(p["route"], []).append(p)

    report = dict(feed_version=feed_version, excluded_routes=EXCLUDED, dropped_stops=[],
                  assumptions=dict(speed_kmh=SPEED_KMH,
                                   services=SERVICES, fare=FARE, departure_cutoff="finish by advertised closing time (estimated)",
                                   headways="2024 weekday peak PSO × 2, not verified 2026 frequencies"), routes={})
    rows = {k: [] for k in ("routes", "trips", "stop_times", "shapes", "frequencies")}
    used_stops = set()
    speed = SPEED_KMH / 3.6
    timer = None
    if args.graphhopper_times:
        from estimate_travel_times import TimingModel
        timer = TimingModel.from_environment()

    for src, cfg in ROUTES.items():
        if "candidate" in cfg:
            pats = candidate_patterns(cfg["candidate"], stop_map)
        else:
            pats = [reversed_pattern(p) for p in by_route[src]]
        if cfg.get("loop"):
            # One full loop per departure from the PIR terminal: IDA leaves the PIR, REGRESO returns to it.
            ida = next(p for p in pats if p["heading"] == "IDA")
            reg = next(p for p in pats if p["heading"] == "REGRESO")
            offset = length(ida["shape"])[-1]
            pats = [dict(heading="CIRCULAR", shape=ida["shape"] + reg["shape"][1:],
                         stops=ida["stops"] + [dict(r, along_m=r["along_m"] + offset) for r in reg["stops"]])]
        rid = cfg["short"]
        freq = evidence[rid]
        rows["routes"].append(dict(route_id=rid, agency_id="SIVA", route_short_name=rid,
                                   route_long_name=cfg["long"], route_desc=ROUTE_NOTE, route_type=3,
                                   route_color=colors[src].lstrip("#").upper(),
                                   route_text_color=text_color(colors[src])))
        rinfo = report["routes"][rid] = dict(source=cfg.get("candidate", src), headway_min=freq["preview_lv_min"], frequency_evidence=freq,
                                             patterns={})
        for direction, p in enumerate(pats):
            shape_id = f"{rid}_{p['heading']}"
            dist = length(p["shape"])
            for seq, (pt, d) in enumerate(zip(p["shape"], dist), 1):
                rows["shapes"].append(dict(shape_id=shape_id, shape_pt_lat=pt["latitude"],
                                           shape_pt_lon=pt["longitude"], shape_pt_sequence=seq,
                                           shape_dist_traveled=f"{d:.1f}"))
            stops = []
            for s in sorted(p["stops"], key=lambda r: r["along_m"]):
                if s["distance_m"] > MAX_STOP_DISTANCE:
                    report["dropped_stops"].append(dict(route=rid, heading=p["heading"], **{
                        k: s[k] for k in ("source_stop_id", "distance_m")}))
                    continue
                if stops and stops[-1]["stop_id"] == s["stop_id"]:
                    continue
                stops.append(s)
            if len(stops) < 2:
                raise ValueError(f"{shape_id}: fewer than two usable stops")
            along = [s["along_m"] for s in stops]
            assert along == sorted(along) and along[-1] <= dist[-1] + 1, shape_id
            headsign = "Circular" if p["heading"] == "CIRCULAR" else normalize_name(clean(physical[stops[-1]["stop_id"]]["stop_name"]))
            offsets = [(round((s - along[0]) / speed), round((s - along[0]) / speed)) for s in along]
            timing = dict(method="fixed_commercial_speed", speed_kmh=SPEED_KMH)
            if timer:
                candidate, timing_qa = timer.estimate(p["shape"], along)
                if candidate is not None:
                    offsets, timing = candidate, timing_qa
                else:
                    timing["fallback_reason"] = timing_qa
            duration = offsets[-1][0]
            rinfo["patterns"][p["heading"]] = dict(stops=len(stops), km=round(dist[-1] / 1000, 2),
                                                   minutes=round(duration / 60), duration_seconds=duration, timing=timing,
                                                   dispatch_windows={})
            for service, sv in SERVICES.items():
                trip_id = f"{rid}_{p['heading']}_{service}"
                rows["trips"].append(dict(route_id=rid, service_id=service, trip_id=trip_id,
                                          trip_headsign=headsign, direction_id=min(direction, 1),
                                          shape_id=shape_id))
                headway = preview_headway_seconds(freq, service)
                start_time, end_time = frequency_window(sv, duration)
                rows["frequencies"].append(dict(trip_id=trip_id, start_time=start_time, end_time=end_time,
                                                headway_secs=headway, exact_times=0))
                rinfo["patterns"][p["heading"]]["dispatch_windows"][service] = dict(start=start_time, end_exclusive=end_time)
                t0 = to_sec(sv["start"])
                for seq, (s, (arr, dep)) in enumerate(zip(stops, offsets), 1):
                    rows["stop_times"].append(dict(trip_id=trip_id, arrival_time=hms(t0 + arr), departure_time=hms(t0 + dep),
                                                   stop_id=s["stop_id"], stop_sequence=seq,
                                                   shape_dist_traveled=f"{s['along_m']:.1f}",
                                                   timepoint=1 if seq in (1, len(stops)) else 0))
                    used_stops.add(s["stop_id"])

    rows["stops"] = [dict(stop_id=i, stop_name=normalize_name(physical[i]["stop_name"]), stop_lat=physical[i]["stop_lat"],
                          stop_lon=physical[i]["stop_lon"], location_type=0) for i in sorted(used_stops)]
    rows["agency"] = [dict(agency_id="SIVA", agency_name="SIVA - Sistema Integrado de Transporte de Valledupar",
                           agency_url="https://siva.gov.co", agency_timezone="America/Bogota",
                           agency_lang="es", agency_phone="+57 314 303 4175")]
    rows["calendar"] = [dict(service_id=k, monday=v["days"][0], tuesday=v["days"][1], wednesday=v["days"][2],
                             thursday=v["days"][3], friday=v["days"][4], saturday=v["days"][5],
                             sunday=v["days"][6], start_date=START.strftime("%Y%m%d"),
                             end_date=END.strftime("%Y%m%d")) for k, v in SERVICES.items()]
    rows["calendar_dates"] = [dict(service_id="LV" if d.weekday() < 5 else "SAB", date=d.strftime("%Y%m%d"),
                                   exception_type=2)
                              for d in holidays_between(START, END) if d.weekday() < 6]
    fare_tables, fare_calendar = fare_v2_tables(START, END)
    rows.update(fare_tables)
    rows["calendar"].extend(fare_calendar)
    report["fare_coverage"] = dict(valid_to=FARE["valid_to"], transfer_rules="not modeled; 2026 terms unverified")
    rows["feed_info"] = [dict(feed_publisher_name="ColombiaTransit",
                              feed_publisher_url="https://github.com/ColombiaTransit/gtfs-valledupar",
                              feed_lang="es", feed_start_date=START.strftime("%Y%m%d"),
                              feed_end_date=END.strftime("%Y%m%d"), feed_version=feed_version,
                              feed_contact_url="https://github.com/ColombiaTransit/gtfs-valledupar/issues")]

    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in rows.items():
        with open(OUT / f"{name}.txt", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for name in rows:
            z.write(OUT / f"{name}.txt", f"{name}.txt")
    # A theoretical lower bound, not a reconstruction of actual bus allocation.
    floor = {}
    for rid, r in report["routes"].items():
        cycle = sum(p["duration_seconds"] for p in r["patterns"].values())
        r["preview_cycle_seconds"] = cycle
        r["illustrative_fleet_floor"] = {s: theoretical_fleet_floor(cycle, preview_headway_seconds(evidence[rid], s)) for s in SERVICES}
    for s in SERVICES:
        floor[s] = sum(r["illustrative_fleet_floor"][s] for r in report["routes"].values())
    report["frequency_audit"] = {"historical_peak_fleet_2024":sum(r["pso_2024_peak_fleet"] for r in evidence.values()),
        "reported_average_daily_buses_2026":55,"preview_theoretical_fleet_floor":floor,
        "interpretation":"not measured fleet assignment; excludes layover, deadhead, partial trips and irregularity",
        "verified_current_headways":False}
    print("FREQUENCY_AUDIT",json.dumps(report["frequency_audit"]))
    report["normalized_stop_names"] = sum(r["stop_name"] != physical[r["stop_id"]]["stop_name"] for r in rows["stops"])
    report["counts"] = {k: len(v) for k, v in rows.items()}
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(dict(counts=report["counts"], dropped=report["dropped_stops"], routes=report["routes"]),
                     indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
