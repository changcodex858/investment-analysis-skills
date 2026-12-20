"""Behavior checks with synthetic bars, never used as market evidence."""
import csv
import math
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/stock-platform-scout/scripts"))
import scout


class ScoutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.start = date(2020, 1, 1)
        self.cut = self.start + timedelta(days=259)

    def data(self, symbol, closes, vols=None):
        with (self.folder/(symbol+".csv")).open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date", "open", "high", "low", "close", "volume"])
            for i, c in enumerate(closes):
                w.writerow([self.start+timedelta(days=i), c, c+1, c-1, c,
                            10 if vols is None else vols[i]])

    def scan(self, *extra):
        return scout.command(["scan", str(self.folder), "--as-of", str(self.cut),
                              "--frame", "daily", *extra])

    def test_direction_and_denominators(self):
        for label, c in [("a", 100), ("b", 115), ("c", 85)]:
            self.data(label, [100]*259+[c], [10]*259+[50])
        result = self.scan("--rf", "0.015")
        self.assertEqual(result["valid"], 3)
        for group, label in [("watch","a"), ("up_test","b"), ("down_warning","c")]:
            row = result["groups"][group][0]
            self.assertEqual(row["symbol"], label)
            self.assertEqual((row["prior_box_low"], row["prior_box_high"]), (99,101))
            self.assertEqual(row["volume_x_mean5"], 5)
            self.assertEqual(row["volume_x_median20"], 5)
        self.assertIsNone(result["groups"]["watch"][0]["risk"]["sharpe"])

    def test_warmup_and_stale(self):
        self.data("stale", [100]*259)
        self.data("short", [100]*260)
        path = self.folder/"short.csv"
        lines = path.read_text().splitlines()
        path.write_text("\n".join(lines[:1]+lines[-100:]))
        result = self.scan()
        self.assertEqual(result["valid"], 0)
        self.assertEqual(len(result["skipped"]), 2)

    def test_no_future_and_long_ma_matters(self):
        self.data("x", [180]*140+[100]*120)
        r = self.scan()
        self.assertEqual(len(r["groups"]["outside_setup"]), 1)
        self.assertEqual(len(self.scan("--ma","5,10,20")["groups"]["watch"]), 1)
        self.data("x", [180]*140+[100]*120+[40,1500])
        self.assertEqual(r, self.scan())

    def test_risk(self):
        # 100 -> 110 -> 99 yields +/-10% returns and a 10% closing drawdown.
        out = scout.risk([100,110,99], 2, 252, 0)
        self.assertAlmostEqual(out["close_mdd"], -.1)
        self.assertAlmostEqual(out["sharpe"], 0)
        self.assertAlmostEqual(out["volatility"], math.sqrt(2*252)*.1)
        self.assertIsNone(scout.risk([100,110,99],2,52,None)["sharpe"])

    def test_midpoint_sign(self):
        s = scout.recovery(100,60,85,72)
        self.assertEqual(s["peak_repair"], .625)
        self.assertEqual(s["current_repair"], .3)
        self.assertEqual(s["midpoint_minus_R"], -5)
        self.assertGreater(scout.recovery(100,60,75,71)["midpoint_minus_R"],0)
        with self.assertRaises(ValueError):
            scout.recovery(60,60,61,60)

    def test_invalid_ohlcv(self):
        self.data("bad", [100]*259+[float("nan")])
        self.assertEqual(self.scan()["valid"], 0)


if __name__ == "__main__":
    unittest.main()
