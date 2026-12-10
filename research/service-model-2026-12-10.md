# Valledupar service-model review — 10 December 2026

## Confirmed sources
- SIVA homepage: https://siva.gov.co/ links ten regular route maps.
- Official 2026 posters visually checked for 100, 101, 214, 313, 316, 412, 513, 561 and 562 at https://siva.gov.co/rutas/2026/ruta-{number}.webp. All nine state weekdays 05:00–20:00, Saturdays 06:00–19:00, no service on Sundays or public holidays. The 515 poster returned an access challenge; its archived API open_time agrees with the other nine. All 15 archived network records use those hours.
- Official fare: https://siva.gov.co/fijada-en-3-300-nueva-tarifa-para-el-sistema-estrategico-de-transporte-publico-de-valledupar/ (Decreto 0216 of 26 March 2026, effective March 30). Fare amount valid for known 2026 period; 2027 tariff not verified.
- Historical official 2024 PSO/2025 management report already transcribed in siva-service-evidence.md. Recent reporting https://elpilon.com.co/cultura/de-los-130-buses-que-llegaron-a-valledupar-73-estan-danados-y-fuera-de-servicio reports 55 vehicles daily on average 2 January–12 September 2026. A fleet average is NOT a current route-specific headway. Retain the explicitly estimated 2x PSO peak intervals; do not treat them as measured or official 2026 frequencies.

## Implementation
- Replace the Moovit-based last-start cutoff with the official system span and a documented conservative estimated terminal cutoff: finish the entire template by the advertised close, rounded down to a minute. Actual dispatch windows and partial opening/closing trips are still unknown. No regular Sunday/holiday service; Colombia holidays library. Preview calendar 1 December 2026 through 28 February 2027, rather than a year of unsupported future operations.
- Keep the archived shapes and boarding assignments. Estimate running time via GraphHopper bus, sampled source line every 150m, chunks up to 1.5km; strict 50m bidirectional geometry matching, 25m endpoint gates, 85–115% length ratio, speed bounds. Interpolate within each accepted chunk, add 15s intermediate dwell. If one chunk fails, whole pattern retains the documented 22km/h commercial speed assumption. Router results are estimates, not measured actual trips. Realtime headways not measured.
- Fare V2 general boarding price 3300 COP constrained to 2026 using a separate fare-only calendar. No unsupported 45-minute transfer terms or new-year fare.
- Route 316 official poster indicates Terminal/Aeropuerto to Río Guatapurí; 513 Centro rather than Gobernación as outbound destination; 562 Terminal to Bello Horizonte. Adjust long names. Source directions and stops preserved.
- Route 313: the official map names Torres Nando Marín in BOTH directions, but return-assigned stop 21815 is 940m off return shape; outbound 2m. ICA 21835 is 155m off return and 29m off outbound near turnaround. These observations justify targeted geometry review, not flipping the two records. Both remain excluded until stop/shape verification. Route 412 extension and R513L reconstructed stopping pattern remain provisional. 2026 posters confirm 513 Hospitalito/San Martín/Terminal references; poster landmarks are not a complete authorized stop inventory.

No production release yet. All estimates documented and build outputs validated before a future alpha release.


## Follow-up after successful baseline

Run 48611635064: 8 tests, zero errors, 358 mixed_case_recommended_field notices; 10 routes, 423 stops, 18 shapes and 36 frequency rows. All 18 timing patterns fell back at a geometry mismatch. The new pass normalizes display names without changing ID/deduplication/source data, reports quantitative routing geometry mismatches and tries two smaller 75m-via chunks once on a failed original chunk. No gate relaxation. R313 stop 21815 has its own return-direction location, distinct from outbound 21808; probe the local return segment 21816–21815–21814 and verify complete pattern stop order and 50m distance. Candidate-only, do not insert an unverified detour. Stop 21835 ICA is before the source direction seam and stays excluded.

The [2026 fleet report](https://elpilon.com.co/cultura/de-los-130-buses-que-llegaron-a-valledupar-73-estan-danados-y-fuera-de-servicio) still does not provide route-level current headways. Current SIVA website and official service evidence retain ten regular routes. No new authoritative route-specific headway table found. Retain the explicit provisional PSO x2 assumption, not Moovit frequencies.


## Directional routing and frequency follow-up

Run 48612420583: 10 tests, no errors, six mixed-case notices only. Correct the exact reported labels (450 años, PIR 450 años I/R, EDS la 15). All 18 timing patterns still fell back. In most rejected chunks the routed line is much longer than the source despite small endpoint snaps. Test GraphHopper flexible mode (ch.disable), pass_through and source-derived headings at every sampled point, as documented at https://github.com/graphhopper/graphhopper/blob/master/docs/web/api-doc.md. These are routing preferences, not new authorization or a relaxed geometry check. If flexible request is unsupported (HTTP 400), use normal profile. Preserve all original thresholds and fallback.

R313 return stop 21815 local candidate passed geometric gates but replaces 479.2m between neighboring stops with a 4005.3m routed segment including margins. Do not apply; return alignment is not confirmed by the operator. R313L alternative back shape still has Nando Marín approximately 940m away and ICA 118m away; its direction/order is incompatible with the base pattern. Retain the two exclusions.

Current SIVA notice (15 October 2026) confirms frequencies are under review: https://siva.gov.co/siva-pone-en-marcha-estrategia-para-escuchar-a-los-usuarios-y-mejorar-el-transporte-publico/. Recent fleet evidence does not establish route-specific dispatch intervals. Add one bounded, public read-only show-buses schema probe using the recovered VehicleModel request keys. Stop on authorization/rate limits; no credentials, raw vehicle IDs or positions stored. No automatic headway changes; one response does not demonstrate a frequency. 


## Confirmed frequency evidence and validation, 10 December

Run [48614257806](https://github.com/ColombiaTransit/gtfs-valledupar/actions/runs/48614257806) succeeded: 12 tests, no errors, two remaining mixed_case notices (EDS la 15, after upper-case source normalization). Correct the post-normalization display value; retain raw stop data and identities. Both R513L directions now meet GraphHopper alignment gates; estimated 23 and 17 minutes, respectively. All other 16 patterns retain the commercial-speed fallback. The public show-buses request failed to return usable JSON; no observations or measured headways.

The 2024 PSO table was rechecked against the parsed text of the original report, printed p120 (PDF p121), https://siva.gov.co/download/763/informes-de-empalme/14196/informe-de-gestion-empalme-gerencia-siva-sas-2024.pdf#page=121 . The interactive screenshot request failed; the prior visual inspection of user-supplied copies is documented in siva-service-evidence.md. The table explicitly describes weekday peak only; interval and fleet vary by time band. The 2025 management report describes subsequent PSO changes, notably R513 and R412. The reported average 55 daily buses in Jan–Sep 2026 is not directly comparable to a 110-vehicle historical peak allocation. Therefore PSO × 2 is a provisional scenario, not an observed reduction per route. Preserve the existing intervals until better evidence is available.

The machine-readable frequency-evidence.csv separates historical design values, 2024 weekday-peak values, and explicit estimated LV/SAB preview values. The generator verifies the ten-route coverage and current estimate rule. It reports an illustrative minimum cycle/headway fleet count (no layovers/deadheading, no verified allocation), without automatically changing frequencies. The official request draft seeks the updated PSO, exact time bands and dispatch windows, and actual operational fleet per route. Not sent.
