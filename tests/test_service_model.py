import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from build_gtfs import frequency_window, SERVICES, fare_v2_tables, holidays_between
from estimate_travel_times import TimingModel, alignment, stop_offsets, route_url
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

    def test_fare_expires(self):
        tables, cal=fare_v2_tables(date(2026,12,1),date(2027,2,28))
        self.assertEqual(cal[0]["end_date"],"20261231")
        self.assertEqual(tables["fare_products"][0]["amount"],"3300.00")
        self.assertEqual(fare_v2_tables(date(2027,1,1),date(2027,2,28)),({},[]))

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
