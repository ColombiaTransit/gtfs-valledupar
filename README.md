# GTFS Valledupar

GTFS feed for SIVA, the public transport system of Valledupar, Colombia.

**Download:** https://github.com/ColombiaTransit/gtfs-valledupar/releases/latest/download/gtfs-valledupar.zip

This feed is unofficial. Routes and stops come from SIVA's own app data; **headways and run times are estimates**. The [release notes](https://github.com/ColombiaTransit/gtfs-valledupar/releases/latest) list all assumptions.

## Contents of the feed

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

## Building and releasing

`python scripts/build_gtfs.py` builds `build/gtfs-valledupar.zip` from the archived SIVAlliu data in `data/sivalliu`. The calendar covers three months from the build date; use `--start` for another date. `python scripts/check_gtfs.py` runs offline checks, and `build/build-report.json` describes the result.

*Build and validate GTFS* does the same with the MobilityData validator. *Release GTFS* publishes the feed when the data or scripts change on `main`, and every month to extend the calendar. The download address stays the same.

## Research

- [SIVAlliu Android application](research/sivalliu.md): source for routes, stops and shapes.
- [Service evidence](research/siva-service-evidence.md): headways, calendar, route changes, fares.
- [Travel direction](research/travel-direction-2026-12-22.md): why the order in the app is turned round.
- [Geometry audit](research/geometry-audit-2026-11-26.md), [direction review](research/direction-review-2026-11-26.md) and [R513L reconstruction](research/r513l-stop-reconstruction.md).
- [December 2026 service-model review](research/service-model-2026-12-10.md).

## Next steps

- Replace the estimated headways with SIVA's current operating plan. A [request](research/solicitud-pso-vigente.md) is drafted but not sent.
- Verify the 2027 fare and add it.
- Check whether the diversions of February 2026 still apply.
