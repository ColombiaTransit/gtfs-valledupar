import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from build_gtfs import reversed_pattern, frequency_window, SERVICES, fare_v2_tables, holidays_between, end_date
from estimate_travel_times import TimingModel, alignment, stop_offsets, route_url, alignment_metrics, directional_vias
from stop_names import normalize_name
from frequency_model import load_frequency_evidence, preview_headway_seconds, theoretical_fleet_floor
from shapely.geometry import LineString

class ServiceTests(unittest.TestCase):
    def test_finish_before_close(self):
        self.assertEqual(frequency_window(SERVICES["LV"], 5400), ("05:00:00","18:30:00"))
        self.assertEqual(frequency_window(SERVICES["SAB"], 1801), ("06:00:00","18:29:00"))

    def test_holidays(self):
        dates=holidays_between(date(2026,12,1),date(2027,2,28))
        self.assertIn(date(2026,12,8),dates)
        self.assertIn(date(2027,1,1),dates)
        self.assertIn(date(2027,1,11),dates)

    def test_rolling_calendar(self):
        self.assertEqual(end_date(date(2026,12,22)),date(2027,3,21))
        self.assertEqual(end_date(date(2026,11,30)),date(2027,2,27))

    def test_fare_expires(self):
        tables, cal=fare_v2_tables(date(2026,12,1),date(2027,2,28))
        self.assertEqual(cal[0]["end_date"],"20261231")
        self.assertEqual(tables["fare_products"][0]["amount"],"3300.00")
        self.assertEqual(fare_v2_tables(date(2027,1,1),date(2027,2,28)),({},[]))

class DirectionTests(unittest.TestCase):
    def test_source_order_is_turned_round(self):
        a, b = dict(longitude=-73.25, latitude=10.40), dict(longitude=-73.25, latitude=10.41)
        p = reversed_pattern(dict(heading="IDA", shape=[a, b], stops=[dict(id=1, along_m=100.0), dict(id=2, along_m=900.0)]))
        self.assertEqual(p["shape"], [b, a])
        self.assertEqual([s["id"] for s in p["stops"]], [2, 1])
        self.assertAlmostEqual(p["stops"][1]["along_m"] - p["stops"][0]["along_m"], 800)


class TimingTests(unittest.TestCase):
    def test_alignment(self):
        ref=LineString([(0,0),(100,0),(100,100)])
        self.assertTrue(alignment(ref,ref))
        self.assertFalse(alignment(ref,LineString([(0,0),(100,100)])))
        self.assertFalse(alignment(ref,LineString([(100,100),(100,0),(0,0)])))

    def test_dwell_and_interpolation(self):
        self.assertEqual(stop_offsets([0,50,100,200],[0,100,200],[20,40]),[(0,0),(10,25),(35,50),(90,90)])
        with self.assertRaises(ValueError):
            stop_offsets([0,50,50],[0,100],[20])

    def test_endpoint(self):
        self.assertEqual(route_url("https://example.org/gh/info"),"https://example.org/gh/route")

    def test_no_router(self):
        m=TimingModel(None,"bus",{})
        self.assertEqual(m.estimate([],[]),(None,"router_not_configured"))

    def test_failure_falls_back(self):
        m=TimingModel("https://example.org","bus",{})
        points=[dict(longitude=-73.25,latitude=10.4),dict(longitude=-73.24,latitude=10.4)]
        with patch.object(m,"chunk",return_value=(None,"route_geometry_mismatch")):
            result, reason=m.estimate(points,[0,1000])
        self.assertIsNone(result)
        self.assertEqual(reason["reason"],"route_geometry_mismatch")


class StopNameTests(unittest.TestCase):
    def test_spanish_case_and_street_suffixes(self):
        self.assertEqual(normalize_name("  CLÍNICA SANTA MARÍA DEL CARIBE "), "Clínica Santa María del Caribe")
        self.assertEqual(normalize_name("CALLE 14B CARRERA 10A"), "Calle 14B Carrera 10A")
        self.assertEqual(normalize_name("I.E NUESTRA SEÑORA DE FÁTIMA"), "I.E. Nuestra Señora de Fátima")
        self.assertEqual(normalize_name("PIR Patio I"), "PIR Patio I")
        self.assertEqual(normalize_name("SENA"), "SENA")
        self.assertEqual(normalize_name("CC MAYALES II"), "CC Mayales II")

    def test_metrics_distinguish_reversed_shape(self):
        a=LineString([(0,0),(100,0)])
        q=alignment_metrics(a,LineString([(100,0),(0,0)]))
        self.assertFalse(q["accepted"])
        self.assertEqual(q["start_snap_m"],100)


class DirectionalRoutingTests(unittest.TestCase):
    def test_heading_convention(self):
        _,north=directional_vias(LineString([(0,0),(0,100)]),50)
        _,east=directional_vias(LineString([(0,0),(100,0)]),50)
        _,west=directional_vias(LineString([(100,0),(0,0)]),50)
        self.assertEqual(north,[0,0,0])
        self.assertEqual(east,[90,90,90])
        self.assertEqual(west,[270,270,270])

    def test_remaining_mixed_case_notices(self):
        for old,new in (("450 años","450 Años"),("PIR 450 años I","PIR 450 Años I"),
                        ("PIR 450 años R","PIR 450 Años R"),("EDS la 15","EDS La 15")):
            self.assertEqual(normalize_name(old),new)


class FrequencyEvidenceTests(unittest.TestCase):
    def test_exact_baseline(self):
        rows=load_frequency_evidence()
        self.assertEqual(len(rows),10)
        self.assertEqual(sum(r["pso_2024_peak_fleet"] for r in rows.values()),110)
        expected={"100":1440,"101":1440,"214":960,"313":1080,"316":1200,
                  "412":960,"513":1080,"515":960,"561":960,"562":960}
        for rid,row in rows.items():
            for service in ("LV","SAB"):
                self.assertEqual(preview_headway_seconds(row,service),expected[rid])

    def test_theoretical_fleet_floor(self):
        self.assertEqual(theoretical_fleet_floor(5100,1440),4)
        self.assertEqual(theoretical_fleet_floor(2400,1080),3)

    def test_actual_raw_uppercase_name(self):
        self.assertEqual(normalize_name("EDS LA 15"),"EDS La 15")
