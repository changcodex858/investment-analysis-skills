"""Regression fixtures contain no live market data or credentials."""
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]/"skills"
sys.path[:0] = [str(s/"scripts") for s in ROOT.iterdir()]
import equity_value
import follow
import metrics
import scenarios
import scout
import study


def sample(prices):
    return [(date(2020,1,1)+timedelta(days=i),p+1,p-1,p,10,p-.5)
            for i,p in enumerate(prices)]


def replay(prices):
    a = SimpleNamespace(ma=[5,10,20,30,60,120,250],streak=3,box=40,confirm=2,
                        width=.15,distance=.03,spread=.05,risk_bars=252,rf=.015,frame="daily")
    return scout.inspect(sample([100]*260+prices),a)


class Platform(unittest.TestCase):
    def test_reclaim_not_new_watch(self):
        r = replay([97,100])
        self.assertEqual(r["state"],"repair")
        self.assertEqual(r["active_box"]["lower"],99)
        self.assertEqual(r["prior_box_low"],96)
        self.assertEqual([e["state"] for e in r["events"]],["down_warning","repair"])

    def test_confirm_and_fail(self):
        self.assertEqual(replay([102,103])["state"],"up_confirmed")
        self.assertEqual(replay([102,100])["state"],"false_up")
        self.assertEqual(replay([102,103,100])["state"],"failed_up")
        self.assertEqual(replay([102,103,98,97])["state"],"down_confirmed")
        self.assertEqual(replay([98,97])["active_box"]["direction"],"down")

    def test_retire(self):
        self.assertEqual(replay([97]+[100]*40)["state"],"repair")
        self.assertEqual(replay([97]+[100]*41)["state"],"watch")
        self.assertEqual(replay([97]+[100]*41)["events"][-1]["state"],"retired")

    def test_candles_and_dates(self):
        rows = sample([100]*95)
        out = follow.review(rows, rows[65][0],rows[90][0],date(2020,3,27),date(2020,3,31),5,rows)
        self.assertEqual(out["month"]["consecutive_positive"],2)
        self.assertEqual(out["month"]["through"],"2020-03-31")
        self.assertEqual(out["relative"][20],0)
        self.assertIsNone(follow.review(rows,rows[65][0],rows[90][0],None,None,5,rows[:-1])["relative"][20])
        with self.assertRaises(ValueError):
            follow.candles(rows,"week",date(2030,1,1))

    def test_follow_break(self):
        rows = sample([100]*10+[104,105])
        out = follow.review(rows,rows[2][0],rows[9][0],None,None,2)
        self.assertTrue(out["last_two_above"])
        self.assertEqual(out["high"],101)
        self.assertEqual(out["events"][0]["volume_x5"],1)
        self.assertIsNone(out["month"])

    def test_confirmed_pivot_only(self):
        r = sample([90,100,95,110,102])
        self.assertEqual(len(follow.waves(r[:-1],1)),2)
        top = follow.waves(r,1)[-1]
        self.assertAlmostEqual(top["extension"],111/101-1)
        self.assertEqual(top["visible"],str(r[-1][0]))

    def test_exhaustion(self):
        highs = [dict(kind="H",extension=e,avg_volume=i) for i,e in enumerate([.2,.1,.05],1)]
        self.assertTrue(follow.trend_checks(highs)["H_exhaustion_watch"])
        highs[-1]["avg_volume"]=1
        self.assertFalse(follow.trend_checks(highs)["H_exhaustion_watch"])
        self.assertIsNone(follow.trend_checks(highs)["L_exhaustion_watch"])

    def test_cross_skill_repair(self):
        for args in [(100,60,85,72),(100,60,110,55)]:
            self.assertEqual(scout.recovery(*args)["current_repair"],metrics.recovery(*args)["current_recovery"])
        for f in [metrics.recovery,scout.recovery]:
            for args in [(100,60,55,50),(100,60,80,81),(100,0,80,70)]:
                with self.assertRaises(ValueError):
                    f(*args)

    def test_risk_parity(self):
        rows=sample([100,104,99,101,102])
        a=metrics.returns([(str(r[0]),r[3]) for r in rows],252,.015)
        b=scout.risk([r[3] for r in rows],4,252,.015)
        self.assertAlmostEqual(a["sharpe"],b["sharpe"])
        self.assertAlmostEqual(a["mdd"],b["close_mdd"])


class History(unittest.TestCase):
    def test_unchanged_rates_not_a_flip(self):
        data=(list(range(4)),[10,10,10,10],[True]*4,["x"]*4)
        r=study.study(data,1)["full"]
        self.assertNotIn("overlap_sensitive",r["alerts"])
        self.assertIn("no_consistent_edge_over_base",r["alerts"])

    def test_overlap_and_split(self):
        prices=[10,11,12,9,8,14,15,12,16,19]
        dates=[r[0] for r in sample(prices)]
        data=(dates,prices,[True]*10,["up"]*4+["down"]*6)
        o=study.study(data,3,.01,dates[5])
        self.assertEqual(o["pending"],3)
        self.assertEqual(o["purged"],3)
        self.assertEqual(o["train"]["all_hits"]["n"],2)
        self.assertEqual(o["test"]["all_hits"]["n"],2)
        self.assertEqual(o["full"]["kept_dates"],[str(dates[i]) for i in [0,3,6]])
        self.assertAlmostEqual(o["full"]["nonoverlap"]["worst"],-.11)
        self.assertEqual(o["regimes"]["down"]["baseline"]["n"],3)

    def test_flip_warning(self):
        # 2 of 5 positive overall, 2 of 3 at positions 0,2,4.
        data=(list(range(7)),[10,14,11,12,12,11,10],[True]*5+[False]*2,["x"]*7)
        r=study.study(data,2)["full"]
        self.assertAlmostEqual(r["all_hits"]["positive"],2/5)
        self.assertAlmostEqual(r["nonoverlap"]["positive"],2/3)
        self.assertIn("overlap_sensitive",r["alerts"])
        self.assertIn("few_nonoverlapping_events",r["alerts"])

    def test_csv_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"data.csv"
            f.write_text("date,close,signal\n2025-01-01,90,1\n2025-01-02,100,0\n2025-01-03,1,0")
            self.assertEqual(study.read(f,date(2025,1,2))[1],[90,100])
            with self.assertRaises(ValueError):
                study.read(f,date(2025,1,4))

    def test_no_observations(self):
        r=study.study((list(range(5)),[1]*5,[True]*5,["x"]*5),2,rule="pullback")
        self.assertEqual(r["full"]["all_hits"],{"n":0})


class Equity(unittest.TestCase):
    def test_unpriced_and_bad_terminal(self):
        out=equity_value.value([10],10,.1,0,1)
        self.assertAlmostEqual(out["per_share"],100)
        self.assertIsNone(out["safety_margin"])
        with self.assertRaises(ValueError):
            equity_value.value([10],10,.1,.1,1,80)

    def test_examples(self):
        docs=(ROOT/"buffett-owner-analysis/references/models.md").read_text(encoding="utf8")
        batch, cash=[json.loads(block.split("```")[0]) for block in docs.split("```json")[1:]]
        base=scenarios.run(batch)["cases"]["基准"]
        self.assertAlmostEqual(base["safety_margin"],.2)
        self.assertAlmostEqual(base["upside"],.25)
        self.assertEqual(base["discount_prices"]["30"],70)
        out=scenarios.scenario(cash)
        self.assertAlmostEqual(out["per_share"],100)
        self.assertEqual(len(out["rate_sensitivity"]),3)
        self.assertEqual(scenarios.owners(dict(cash["terminal"],expansion=2,net_borrowing=-1))["fcfe"],7)

    def test_exit(self):
        self.assertAlmostEqual(scenarios.annual_return(100,133.1,[0]*3),.1)
        self.assertAlmostEqual(scenarios.annual_return(100,100,[8]*5),.08)
        self.assertLess(scenarios.annual_return(100,80,[0]*4),0)

    def test_industry(self):
        bank=dict(method="bank",roe=.12,rate=.1,growth=.02,bvps=10)
        self.assertAlmostEqual(scenarios.scenario(bank)["per_share_or_points"],12.5)
        with self.assertRaises(ValueError):
            scenarios.scenario(dict(bank,growth=.1))
        self.assertEqual(scenarios.scenario(dict(method="segments",attributable_equity={"a":50,"b":30},
                                                 shares=5,net_adjustment=-5))["per_share_or_points"],15)
        self.assertAlmostEqual(scenarios.scenario(dict(method="index",reference_points=6000,reference_pe=30,
                                                       normalized_factor=1.2,pe=25))["per_share_or_points"],6000)

    def test_quote_guard(self):
        with self.assertRaises(ValueError):
            scenarios.run({"price":10,"cases":{"a":{"method":"pe","pe":20,"normalized_eps":1}}})
        with self.assertRaises(ValueError):
            scenarios.scenario(dict(method="pe",pe=20,normalized_eps=float("nan")))
