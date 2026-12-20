"""Replay a fixed short base. Input must be completed sessions only."""
import argparse
import csv
import json
from datetime import date
from statistics import mean
from pathlib import Path
from scout import read_bars


def candles(rows, frame, through):
    # through is a verified last trading day, not an inferred Friday/month-end.
    if through not in {r[0] for r in rows}:
        raise ValueError("missing completed-period boundary")
    grouped = {}
    for d, h, l, c, v, o in rows:
        if d > through:
            break
        key = d.isocalendar()[:2] if frame == "week" else (d.year, d.month)
        grouped.setdefault(key, [o, c, d])[1:] = [c, d]
    bars = list(grouped.values())[1:]  # first period may be partial
    n = 0
    for o, c, _ in reversed(bars):
        if c <= o:
            break
        n += 1
    return dict(through=str(through), consecutive_positive=n,
                cumulative=bars[-1][1]/bars[-n-1][1]-1 if n and len(bars)>n else None,
                incomplete_history=n==len(bars))


def waves(rows, span=5):
    if span < 1:
        raise ValueError("positive pivot span required")
    turns = []
    for i in range(span, len(rows)-span):
        w = rows[i-span:i+span+1]
        hi = rows[i][1] == max(r[1] for r in w)
        lo = rows[i][2] == min(r[2] for r in w)
        if hi == lo:
            continue
        price = rows[i][1 if hi else 2]
        if turns and turns[-1][0] == hi:
            if (hi and price <= turns[-1][2]) or (lo and price >= turns[-1][2]):
                continue
            turns.pop()
        turns.append((hi, i, price))
    result = []
    for j, (hi, i, price) in enumerate(turns):
        extension = None
        if j >= 2:
            extension = (price/turns[j-2][2]-1)*(1 if hi else -1)
        leg = rows[turns[j-1][1]+1:i+1] if j else []
        result.append(dict(kind="H" if hi else "L", day=str(rows[i][0]),
                           visible=str(rows[i+span][0]), price=price, extension=extension,
                           bars=len(leg), avg_volume=mean(x[4] for x in leg) if leg else None,
                           move=price/turns[j-1][2]-1 if j else None))
    return result


def trend_checks(pivots):
    checks = {}
    for kind in ("H","L"):
        points = [p for p in pivots if p["kind"]==kind and p["extension"] is not None][-3:]
        checks[kind+"_exhaustion_watch"] = None if len(points)<3 else (
            points[0]["extension"] > points[1]["extension"] > points[2]["extension"] > 0
            and points[0]["avg_volume"] < points[1]["avg_volume"] < points[2]["avg_volume"])
    lows = [p for p in pivots if p["kind"]=="L" and p["move"] is not None][-3:]
    checks["contractions"] = [p["move"] for p in lows]
    checks["contracting_on_lighter_volume"] = None if len(lows)<3 else (
        lows[0]["move"] < lows[1]["move"] < lows[2]["move"] < 0
        and lows[2]["avg_volume"] < lows[1]["avg_volume"])
    return checks


def review(rows, start, end, week, month, span, benchmark=None):
    dates = [r[0] for r in rows]
    if not start < end < dates[-1] or start not in dates or end not in dates:
        raise ValueError("need observed base start < end < cutoff")
    a, b = dates.index(start), dates.index(end)
    box = rows[a:b+1]
    high, low = max(r[1] for r in box), min(r[2] for r in box)
    events = []
    for i in range(b+1, len(rows)):
        d, h, l, c, v, _ = rows[i]
        prev = mean(r[4] for r in rows[i-5:i]) if i >= 5 else None
        events.append(dict(day=str(d), close=c, volume_x5=v/prev if prev else None,
                           position="above" if c>high else "below" if c<low else "inside",
                           wick_above=h>high, wick_below=l<low))
    out = dict(start=str(start), end=str(end), cutoff=str(dates[-1]), high=high, low=low,
               width=high/low-1, events=events, close_vs_high=rows[-1][3]/high-1,
               pivots=waves(rows, span)[-12:], span=span, relative={})
    for frame, through in [('week',week),('month',month)]:
        out[frame] = candles(rows, frame, through) if through else None
    out["checks"] = trend_checks(out["pivots"])
    if benchmark:
        for n in (20,60):
            if len(rows)>n and [r[0] for r in benchmark[-n-1:]] == dates[-n-1:]:
                out['relative'][n] = (rows[-1][3]/rows[-1-n][3])/(benchmark[-1][3]/benchmark[-1-n][3])-1
            else:
                out['relative'][n] = None
    prior = rows[-251:-1]
    out["prior_high_window"] = len(prior)
    out["close_vs_prior_high"] = rows[-1][3]/max(r[1] for r in prior)-1
    out["last_two_above"] = len(events)>=2 and all(e["position"]=="above" for e in events[-2:])
    out["ever_below"] = any(e["position"]=="below" for e in events)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    for name in ["start","end","as-of","week-end","month-end"]:
        p.add_argument("--"+name, type=date.fromisoformat, required=name in ("start","end","as-of"))
    p.add_argument("--benchmark",type=Path)
    p.add_argument("--span",type=int,default=5)
    a = p.parse_args()
    try:
        bench = read_bars(a.benchmark, a.as_of) if a.benchmark else None
        files = sorted(a.csv.glob("*.csv")) if a.csv.is_dir() else [a.csv]
        if not files or a.span < 1 or not a.start < a.end < a.as_of:
            raise ValueError("check CSV path, dates and span")
        results, skipped = {}, {}
        for file in files:
            if a.benchmark and file.resolve()==a.benchmark.resolve():
                continue
            try:
                rows = read_bars(file, a.as_of, include_open=True)
                results[file.stem] = review(rows,a.start,a.end,a.week_end,a.month_end,a.span,bench)
            except (OSError, TypeError, ValueError, csv.Error) as exc:
                skipped[file.stem] = str(exc)
        print(json.dumps(dict(results=results, skipped=skipped),allow_nan=False))
    except (ValueError, OSError, TypeError, csv.Error) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
