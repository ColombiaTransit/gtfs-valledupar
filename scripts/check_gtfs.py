"""Offline sanity checks for build/gtfs (a subset of the MobilityData validator rules).

The authoritative check is the MobilityData validator in .github/workflows/build-gtfs.yml.
Exit code 1 on any ERROR.
"""
import csv
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

D = Path(sys.argv[1] if len(sys.argv) > 1 else "build/gtfs")
errors, warnings = [], []


def load(name):
    p = D / f"{name}.txt"
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []


def sec(t):
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


def meters(a, b):
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(lat))


t = {n: load(n) for n in ("agency", "stops", "routes", "trips", "stop_times", "calendar", "calendar_dates",
                          "shapes", "frequencies", "fare_attributes", "feed_info")}
for req in ("agency", "stops", "routes", "trips", "stop_times"):
    if not t[req]:
        errors.append(f"missing or empty {req}.txt")

for name, key in (("stops", "stop_id"), ("routes", "route_id"), ("trips", "trip_id")):
    dup = [k for k, c in Counter(r[key] for r in t[name]).items() if c > 1]
    if dup:
        errors.append(f"duplicate {key} in {name}: {dup[:5]}")

stops = {r["stop_id"]: (float(r["stop_lat"]), float(r["stop_lon"])) for r in t["stops"]}
for sid, (la, lo) in stops.items():
    if not (9.9 < la < 10.8 and -73.6 < lo < -72.9):
        errors.append(f"stop {sid} outside Valledupar bbox")
routes = {r["route_id"] for r in t["routes"]}
services = {r["service_id"] for r in t["calendar"]} | {r["service_id"] for r in t["calendar_dates"]}
shapes = defaultdict(list)
for r in t["shapes"]:
    shapes[r["shape_id"]].append((int(r["shape_pt_sequence"]), float(r["shape_dist_traveled"]),
                                  float(r["shape_pt_lat"]), float(r["shape_pt_lon"])))
for sid, pts in shapes.items():
    pts.sort()
    if any(b[1] < a[1] for a, b in zip(pts, pts[1:])):
        errors.append(f"shape {sid}: decreasing shape_dist_traveled")
for r in t["trips"]:
    if r["route_id"] not in routes:
        errors.append(f"trip {r['trip_id']}: unknown route")
    if r["service_id"] not in services:
        errors.append(f"trip {r['trip_id']}: unknown service")
    if r["shape_id"] not in shapes:
        errors.append(f"trip {r['trip_id']}: unknown shape")
trips = {r["trip_id"]: r for r in t["trips"]}

by_trip = defaultdict(list)
for r in t["stop_times"]:
    if r["stop_id"] not in stops:
        errors.append(f"stop_time {r['trip_id']}/{r['stop_sequence']}: unknown stop")
    by_trip[r["trip_id"]].append(r)
used_stops = {r["stop_id"] for r in t["stop_times"]}
if set(stops) - used_stops:
    warnings.append(f"{len(set(stops) - used_stops)} unused stops")
for tid in trips:
    if tid not in by_trip:
        errors.append(f"trip {tid} has no stop_times")
right = left = 0
for tid, rows in by_trip.items():
    rows.sort(key=lambda r: int(r["stop_sequence"]))
    shape_len = shapes[trips[tid]["shape_id"]][-1][1]
    for a, b in zip(rows, rows[1:]):
        if sec(b["arrival_time"]) < sec(a["departure_time"]):
            errors.append(f"{tid}: time decreases at seq {b['stop_sequence']}")
        if float(b["shape_dist_traveled"]) <= float(a["shape_dist_traveled"]):
            errors.append(f"{tid}: shape_dist_traveled not increasing at seq {b['stop_sequence']}")
        if a["stop_id"] == b["stop_id"]:
            errors.append(f"{tid}: same stop twice in a row at seq {b['stop_sequence']}")
        dt = sec(b["arrival_time"]) - sec(a["departure_time"])
        d = meters(stops[a["stop_id"]], stops[b["stop_id"]])
        if dt > 0 and d / dt * 3.6 > 80:
            warnings.append(f"{tid}: fast travel {d / dt * 3.6:.0f} km/h at seq {b['stop_sequence']}")
        if d < 15:
            warnings.append(f"{tid}: consecutive stops {a['stop_id']}->{b['stop_id']} only {d:.0f} m apart")
    if float(rows[-1]["shape_dist_traveled"]) > shape_len + 1:
        errors.append(f"{tid}: stop beyond end of shape")
    # stop to nearest shape segment (local planar projection)
    pts = shapes[trips[tid]["shape_id"]]
    k = math.cos(math.radians(pts[0][2]))
    seg = [((a[3] * k, a[2]), (b[3] * k, b[2])) for a, b in zip(pts, pts[1:])]
    for r in rows:
        la, lo = stops[r["stop_id"]]
        x, y = lo * k, la
        best, side = math.inf, 0
        for (ax, ay), (bx, by) in seg:
            u, v = bx - ax, by - ay
            q = max(0, min(1, ((x - ax) * u + (y - ay) * v) / (u * u + v * v or 1)))
            d = math.hypot(x - ax - q * u, y - ay - q * v) * 111320
            if d < best:
                best, side = d, u * (y - ay) - v * (x - ax)
        if best > 2:
            right, left = right + (side < 0), left + (side > 0)
        if best > 50:
            warnings.append(f"{tid}: stop {r['stop_id']} {best:.0f} m from shape")

# Traffic keeps right. Many stops on the left mean that the lines run backwards.
if right < 2 * left:
    errors.append(f"{left} of {left + right} stops lie on the left of the line; travel direction reversed?")

for r in t["frequencies"]:
    if r["trip_id"] not in trips:
        errors.append(f"frequency for unknown trip {r['trip_id']}")
    if sec(r["end_time"]) <= sec(r["start_time"]) or int(r["headway_secs"]) <= 0:
        errors.append(f"bad frequency {r}")
for r in t["calendar"]:
    if datetime.strptime(r["end_date"], "%Y%m%d") < datetime.now():
        errors.append(f"service {r['service_id']} expired")
fi = t["feed_info"][0] if t["feed_info"] else None
if fi:
    for r in t["calendar"]:
        if not (fi["feed_start_date"] <= r["start_date"] and r["end_date"] <= fi["feed_end_date"]):
            warnings.append(f"service {r['service_id']} outside feed_info dates")
for r in t["routes"]:
    if r["route_short_name"] and r["route_long_name"].startswith(r["route_short_name"]):
        warnings.append(f"route {r['route_id']}: long name repeats short name")

for e in errors:
    print("ERROR", e)
for w in sorted(set(warnings)):
    print("WARN ", w)
print(f"stops right of the line {right}, left {left}")
print(f"{len(errors)} errors, {len(set(warnings))} warnings; "
      f"{len(t['routes'])} routes, {len(trips)} trips, {len(stops)} stops, {len(shapes)} shapes")
sys.exit(1 if errors else 0)
