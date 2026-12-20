"""Forward-return diagnostics, not an executable backtest. CSV: date,close[,signal,regime]."""
import argparse
import csv
import json
import math
import statistics as st
from datetime import date
from pathlib import Path


def metrics(values):
    n = len(values)
    if not n:
        return {"n": 0}
    wins = sum(x > 0 for x in values)
    p = wins/n
    z = 1.96
    center = (p+z*z/(2*n))/(1+z*z/n)
    half = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return dict(n=n, wins=wins, flat=values.count(0), positive=p,
                mean=st.mean(values), median=st.median(values), worst=min(values),
                wilson95_iid_only=[max(0,center-half), min(1,center+half)])


def read(path, cutoff):
    dates, prices, flags, regimes = [], [], [], []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            day = date.fromisoformat(row["date"])
            if day > cutoff:
                continue
            v = float(row["close"])
            if (dates and day <= dates[-1]) or not math.isfinite(v) or v <= 0:
                raise ValueError("invalid date order or close")
            flag = row.get("signal","0")
            if flag not in ("0","1"):
                raise ValueError("signal must be 0/1")
            dates.append(day)
            prices.append(v)
            flags.append(flag=="1")
            regimes.append(row.get("regime") or "unclassified")
    if not dates or dates[-1] != cutoff:
        raise ValueError("missing as-of session")
    return dates, prices, flags, regimes


def study(data, horizon, cost=0, split=None, rule="signal"):
    dates, prices, flags, regimes = data
    if horizon < 1 or not 0 <= cost < 1:
        raise ValueError("invalid horizon or cost")
    start = 0
    if rule == "pullback":
        start = 64
        def ma(i,n):
            return st.mean(prices[i-n+1:i+1])
        flags = [i>=start and p<ma(i,5) and p<ma(i,10) and p>ma(i,20)
                 and p<ma(i,60) and ma(i,60)<ma(i-5,60) for i,p in enumerate(prices)]
    elif rule != "signal":
        raise ValueError("unknown rule")
    def group(indices):
        hits = [i for i in indices if flags[i]]
        kept = []
        for i in hits:
            if not kept or i-kept[-1] >= horizon:
                kept.append(i)
        def calc(ids):
            return metrics([prices[i+horizon]/prices[i]-1-cost for i in ids])
        base, all_hits, unique = calc(indices), calc(hits), calc(kept)
        alerts = []
        if len(kept)<30:
            alerts.append("few_nonoverlapping_events")
        if kept:
            if (all_hits["positive"]>.5) != (unique["positive"]>.5) or (all_hits["mean"]>0) != (unique["mean"]>0):
                alerts.append("overlap_sensitive")
            if min(all_hits["positive"],unique["positive"]) <= base["positive"]:
                alerts.append("no_consistent_edge_over_base")
            if (unique["positive"]-.5)*unique["mean"]<0:
                alerts.append("hit_rate_and_mean_disagree")
        return dict(baseline=base, all_hits=all_hits, nonoverlap=unique, alerts=alerts,
                    kept_dates=[str(dates[i]) for i in kept])
    eligible = list(range(start,len(prices)-horizon))
    out = dict(rule=rule, horizon=horizon, cost=cost, as_of=str(dates[-1]),
               pending=sum(flags[-horizon:]), full=group(eligible),
               regimes={k:group([i for i in eligible if regimes[i]==k])
                        for k in sorted(set(regimes)) if k!="unclassified"})
    if split:
        out["split"] = str(split)
        out["train"] = group([i for i in eligible if dates[i+horizon]<split])
        out["test"] = group([i for i in eligible if dates[i]>=split])
        out["purged"] = sum(dates[i]<split<=dates[i+horizon] for i in eligible)
        if out["train"]["nonoverlap"]["n"] and out["test"]["nonoverlap"]["n"]:
            if out["train"]["nonoverlap"]["mean"]*out["test"]["nonoverlap"]["mean"]<=0:
                out["full"]["alerts"].append("split_sensitive")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--as-of", required=True, type=date.fromisoformat)
    p.add_argument("--rule", choices=["pullback","signal"], required=True)
    p.add_argument("--horizons", type=int, nargs="+", default=[5,20])
    p.add_argument("--split", type=date.fromisoformat)
    p.add_argument("--cost", type=float, default=0)
    a = p.parse_args()
    try:
        if a.rule=="signal":
            with a.csv.open(encoding="utf-8-sig",newline="") as stream:
                if "signal" not in (csv.DictReader(stream).fieldnames or []):
                    raise ValueError("missing signal column")
        data = read(a.csv,a.as_of)
        print(json.dumps([study(data,n,a.cost,a.split,a.rule) for n in a.horizons],allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError, csv.Error) as exc:
        p.error(str(exc))
