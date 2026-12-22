# Travel direction - 22 December 2026

All lines and stop orders taken straight from the SIVAlliu app ran backwards in the feed. The generator now turns them round. Route 513 was already right, because it uses a reconstructed pattern.

Evidence:

- **The source:** every route starts at `PIR ... I` and ends at `PIR ... R` in `start_stop` and `end_stop`. The feed ended IDA at `PIR ... I` and started REGRESO at `PIR ... R`.
- **One-way streets in OpenStreetMap:** the feed followed them over 35 km and ran against them over 114 km. After the change this is 149 km and 1 km.
- **Side of the road:** most stops were on the left of the line. Now 812 of 962 stop passages are on the right.

This may also explain why the bus router rejected 16 of the 18 lines in earlier builds.

`scripts/check_gtfs.py` now fails when most stops are on the left of the line.
