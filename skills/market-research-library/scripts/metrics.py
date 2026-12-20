"""Read-only calculations on caller-supplied prices. Returns are decimal ratios."""
import argparse
import json
import math
import statistics as stats
from datetime import date
from pathlib import Path


def recovery(h, l, r, c):
    if not all(map(math.isfinite, (h, l, r, c))) or not (h > l > 0 and r >= l and 0 < c <= r):
        raise ValueError("Require finite H>L>0, R>=L and 0<C<=R from the same window.")
    return {"peak_recovery": (r-l)/(h-l), "current_recovery": (c-l)/(h-l),
            "midpoint_minus_R": (h+l)/2-r}


def returns(rows, periods, rf):
    points = [(date.fromisoformat(d), float(v)) for d, v in rows]
    if len(points) < 3 or periods <= 0 or not math.isfinite(rf) or rf <= -1:
        raise ValueError("Require 3+ prices, positive frequency, annual rf > -1.")
    if any(v <= 0 or not math.isfinite(v) for _,v in points):
        raise ValueError("Prices must be finite and strictly positive.")
    if any(a[0] >= b[0] for a,b in zip(points, points[1:])):
        raise ValueError("Dates must be unique and increasing.")
    base = math.expm1(math.log1p(rf)/periods)
    excess = [b[1]/a[1]-1-base for a,b in zip(points, points[1:])]
    sd = stats.stdev(excess)
    peak_date, peak = points[0]
    worst, start, end = 0, None, None
    for d,v in points:
        if v >= peak:
            peak_date,peak=d,v
        move=v/peak-1
        if move<worst:
            worst,start,end=move,peak_date.isoformat(),d.isoformat()
    days = (points[-1][0]-points[0][0]).days
    multiple = points[-1][1]/points[0][1]
    return dict(start=str(points[0][0]),end=str(points[-1][0]),n_returns=len(excess),
                periods=periods,annual_rf=rf,total_return=multiple-1,
                cagr=multiple**(365.2425/days)-1 if days>=365 else None,
                volatility=sd*math.sqrt(periods),
                sharpe=stats.mean(excess)*math.sqrt(periods)/sd if sd>1e-12 else None,
                short_sample=len(excess)<periods, mdd=worst,mdd_peak=start,mdd_trough=end)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="mode",required=True)
    a=commands.add_parser("recovery")
    for x in ("h","l","r","c"):
        a.add_argument(x,type=float)
    a=commands.add_parser("returns")
    a.add_argument("prices",type=Path)
    a.add_argument("--periods",type=int,required=True)
    a.add_argument("--rf",type=float,required=True)
    args=p.parse_args()
    try:
        if args.mode=="returns":
            answer=returns(json.loads(args.prices.read_text(encoding="utf-8-sig")),args.periods,args.rf)
        else:
            answer=recovery(args.h,args.l,args.r,args.c)
        print(json.dumps(answer,allow_nan=False))
    except (ValueError,TypeError,OverflowError,OSError) as err:
        p.error(str(err))
