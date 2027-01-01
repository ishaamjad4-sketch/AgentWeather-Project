import unittest

from src.validate_issued_metar import observations


class MetarTests(unittest.TestCase):
    def test_converts_and_deduplicates(self):
        rows = [
            {"obsTime": 1780272000, "temp": 30, "dewp": 20, "wspd": 10},
            {"obsTime": 1780272600, "temp": 31, "dewp": 20, "wspd": 12},
            {"obsTime": 1780276200, "temp": None, "dewp": 20},
        ]
        frame = observations(rows)
        self.assertEqual(len(frame), 1)
        self.assertAlmostEqual(frame.iloc[0]["wind_speed_ms"], 5.14444, places=5)
        self.assertTrue(0 < frame.iloc[0]["humidity_pct"] < 100)

    def test_empty_response(self):
        self.assertTrue(observations([]).empty)
