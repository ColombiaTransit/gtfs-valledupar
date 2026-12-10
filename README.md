# GTFS Valledupar

Research and development of a GTFS feed for SIVA, the public transport system of Valledupar, Colombia.

## Draft feed (v0.1.0-alpha.1)

`python scripts/build_gtfs.py` builds `build/gtfs-valledupar.zip` from the archived SIVAlliu API snapshot in `data/sivalliu`. `python scripts/check_gtfs.py` runs offline checks. The workflow `build-gtfs.yml` builds the feed and runs the MobilityData validator.

What is solid:
- **Stops and shapes:** from the SIVA API, with geometry corrections (see `research/geometry-audit-*.md` and `research/direction-review-*.md`).
- **Fare:** COP 3,300 (Decreto 0216 of 26 March 2026); Fares v2 limited to confirmed 2026 validity. Transfer policy not modeled.
- **Calendar:** Monday to Saturday, no Sunday or holiday service.

What is estimated:
- **Headways:** the 2024 PSO weekday peak headway × 2, because only about 55 of the 110 PSO buses ran on average in 2026. One headway applies all day.
- **Travel times:** GraphHopper bus constrained to API geometry when enabled; whole-pattern fallback to 22 km/h if routing fails. No observed travel times.
- **Service window:** official weekday 05:00–20:00, Saturday 06:00–19:00; estimated last starts finish each template by closing time. Exact directional dispatches unknown.
- **Route 513:** uses the R513L alignment (temporary extension of 20 September 2025). Its stops are a reconstruction.
- **Routes 100 and 101:** each departure is one full loop from PIR Los Milagros.

Excluded:
- **R-TUR:** festival-only tourist route.
- **Variants R313L, R515N and R561DA:** no public evidence that they run as separate services.
- **Two R313 stops:** more than 50 m from their shape.

See `build/build-report.json` after a build.

## Research

- [SIVAlliu Android application](research/sivalliu.md): source for routes, stops and shapes.
- [Service evidence](research/siva-service-evidence.md): headways, calendar, route changes, fares.
- [Geometry audit](research/geometry-audit-2026-11-26.md), [direction review](research/direction-review-2026-11-26.md) and [R513L reconstruction](research/r513l-stop-reconstruction.md).

Not published as production data. Headways must be measured (for example with the `show-buses` endpoint) before release.

- [December 2026 service-model review](research/service-model-2026-12-10.md). The current build is a draft with estimated headways, travel times and departure cutoffs.
