"""Check the built feed and print the release notes in Markdown."""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path


def main(directory):
    report = json.loads((directory / "build-report.json").read_text())
    notices = json.loads((directory / "validation" / "report.json").read_text())["notices"]
    count = lambda level: sum(n.get("totalNotices", 0) for n in notices if n.get("severity") == level)
    if count("ERROR"):
        raise SystemExit("Validator errors; refusing release")
    with zipfile.ZipFile(directory / "gtfs-valledupar.zip") as z:
        rows = lambda name: list(csv.DictReader(io.StringIO(z.read(name + ".txt").decode())))
        routes, stops, info = rows("routes"), rows("stops"), rows("feed_info")[0]
        fares = rows("fare_products") if "fare_products.txt" in z.namelist() else []
    day = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    speed = report["assumptions"]["speed_kmh"]
    patterns = [p for r in report["routes"].values() for p in r["patterns"].values()]
    routed = sum(p["timing"]["method"] != "fixed_commercial_speed" for p in patterns)
    fare = (f"COP {float(fares[0]['amount']):,.0f} (Decreto 0216 of 2026), included until 31 December 2026. Transfer rules are not included."
            if fares else "not included; the fare for this period has not been verified.")
    print(f"""GTFS feed for the SIVA city buses in Valledupar, Cesar. Unofficial: made by ColombiaTransit, not by SIVA.

**Download:** https://github.com/ColombiaTransit/gtfs-valledupar/releases/latest/download/gtfs-valledupar.zip

| Route | Course | Headway (estimated) |
|---|---|---|""")
    for r in routes:
        print(f"| {r['route_short_name']} | {r['route_long_name']} | {report['routes'][r['route_id']]['headway_min']:g} min |")
    print(f"""
Valid from {day(info['feed_start_date'])} to {day(info['feed_end_date'])}. {len(stops)} stops. MobilityData validator: errors 0, warnings {count('WARNING')}.

## From published sources

- **Routes and stops:** the public route data behind SIVA's SIVAlliu app, archived in November 2026, with geometry corrections. The app stores trips from end to start; the feed turns them round. Releases before this correction ran in the wrong direction.
- **Service hours:** weekdays 05:00–20:00 and Saturdays 06:00–19:00, from SIVA's 2026 route posters. No service on Sundays and public holidays.
- **Fare:** {fare}

## Assumptions

- **Headways:** twice the weekday peak headway in SIVA's 2024 report. That plan used 110 buses; on average about 55 ran per day between January and September 2026. The same headway is used all day and on Saturdays. SIVA has not published current headways, and waits can be longer.
- **Run times:** not measured. {len(patterns) - routed} of {len(patterns)} route directions use a fixed {speed} km/h including stops; {routed} use road routing.
- **Last departures:** set so that each trip ends within the service hours.
- **Route 513:** follows the extension of September 2025. Its stop order is reconstructed.
- **Routes 100 and 101:** each departure is one full loop from PIR Los Milagros.
- **Route 313:** two stops of the return direction (ICA and Torres Nando Marín) are left out, because they are too far from the mapped route.
- **Diversions:** the temporary diversions around Avenida Simón Bolívar and the Gobernación, announced in February 2026 without an end date, are not included.
- **Special hours:** temporary changes, such as shorter hours in early January or longer hours during the festival, are not included.

**Not included:** the festival route R-TUR, and variants R313L, R515N and R561DA, for which no public evidence of a separate service was found.

Corrections are welcome as an [issue](https://github.com/ColombiaTransit/gtfs-valledupar/issues), in Spanish or English. The sources are documented in [research](https://github.com/ColombiaTransit/gtfs-valledupar/tree/main/research).

> **En español:** feed no oficial. Los recorridos y paraderos provienen de los datos públicos de la aplicación SIVAlliu. Las frecuencias y los tiempos de recorrido son estimados y no están confirmados por SIVA.""")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
