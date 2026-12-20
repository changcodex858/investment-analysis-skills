"""Offline triage of completed, consistently adjusted daily or weekly bars (Python 3.9+)."""
import argparse
import csv
import json
import math
import statistics as st
from datetime import date
from pathlib import Path


def read_bars(path, asof, include_open=False):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"date", "open", "high", "low", "close", "volume"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("missing OHLCV/date columns")
        for record in reader:
            d = date.fromisoformat(record["date"])
            if d > asof:
                continue
            o, h, l, c, v = (float(record[k]) for k in ("open", "high", "low", "close", "volume"))
            if not all(map(math.isfinite, (o, h, l, c, v))) or not 0 < l <= min(o, c) <= max(o, c) <= h or v <= 0:
                raise ValueError(f"invalid OHLCV at {d}")
            if rows and rows[-1][0] >= d:
                raise ValueError(f"dates not strictly increasing at {d}")
            rows.append((d, h, l, c, v, o) if include_open else (d, h, l, c, v))
    if not rows or rows[-1][0] != asof or rows[-1][4] == 0:
        raise ValueError("missing cutoff bar or zero cutoff volume")
    return rows


def risk(closes, window, frequency, rf):
    if len(closes) < window + 1:
        return {"n": len(closes)-1, "status": "insufficient comparable history"}
    cs = closes[-window-1:]
    rets = [b/a-1 for a, b in zip(cs, cs[1:])]
    sd = st.stdev(rets)
    peak, mdd = cs[0], 0
    for c in cs:
        peak = max(peak, c)
        mdd = min(mdd, c/peak-1)
    sr = None
    if rf is not None and sd > 1e-12:
        sr = math.sqrt(frequency)*(st.mean(rets)-math.expm1(math.log1p(rf)/frequency))/sd
    return {"n": window, "rf": rf, "annual_periods": frequency, "sharpe": sr,
            "volatility": sd * math.sqrt(frequency), "close_mdd": mdd,
            "return": cs[-1]/cs[0]-1}


def recovery(h, l, r, c):
    if not all(map(math.isfinite, (h, l, r, c))) or not (h > l > 0 and r >= l and 0 < c <= r):
        raise ValueError("require same-window H>L>0, R>=L, 0<C<=R")
    return {"peak_repair": (r-l)/(h-l), "current_repair": (c-l)/(h-l),
            "midpoint_minus_R": (h+l)/2-r, "current_from_R": c/r-1}


def replay(rows, a, profiles, required):
    """Rebuild from completed bars. Never move a breached boundary to the break bar."""
    active = None
    events = []
    confirm = getattr(a, "confirm", 2)
    for i in range(required-1, len(rows)):
        day, c = rows[i][0], rows[i][3]
        if active and i - origin >= a.box+1 and active["run"] >= confirm:
            fresh = rows[i-a.box:i]
            if all(profiles[i-a.streak:i]) and max(b[1] for b in fresh)/min(b[2] for b in fresh)-1 <= a.width:
                events.append(dict(date=day.isoformat(), state="retired", low=lower, high=upper))
                active = None
        if active is None:
            if not all(profiles[i-a.streak:i]):
                continue
            past = rows[i-a.box:i]
            upper, lower = max(x[1] for x in past), min(x[2] for x in past)
            if upper/lower-1 > a.width or lower <= c <= upper:
                continue
            origin = i
            active = dict(start=past[0][0].isoformat(), end=past[-1][0].isoformat(),
                          upper=upper, lower=lower, first_break=day.isoformat(),
                          direction="up" if c > upper else "down", run=0, inside=0,
                          up_confirmed=False, down_confirmed=False)
        side = "up" if c > upper else "down" if c < lower else "inside"
        active["run"] = active["run"]+1 if side == active.get("side") else 1
        active["side"] = side
        active["inside"] = active["inside"]+1 if side == "inside" else 0
        if side == "inside":
            state = "failed_up" if active["up_confirmed"] else (
                "repair" if active["direction"] == "down" or active["down_confirmed"] else "false_up")
        else:
            held = active["run"] >= confirm
            active[side+"_confirmed"] |= held
            if side == "down":
                state = "down_confirmed" if held else "down_warning"
            else:
                state = "up_confirmed" if held else "up_test"
        if active.get("state") != state:
            events.append(dict(date=day.isoformat(), state=state, close=c, low=lower, high=upper))
        active["state"] = state
    return active, events


def inspect(rows, a):
    close = [x[3] for x in rows]
    required = max(max(a.ma)+a.streak, a.box+1, 21)
    if len(rows) < required:
        raise ValueError(f"need {required} bars including MA warmup and prior streak; got {len(rows)}")
    def snapshot(end):
        mas = [st.mean(close[end-p:end]) for p in a.ma]
        center = st.mean(mas)
        return mas, (max(mas)-min(mas))/center, abs(close[end-1]/center-1)
    def tight(profile):
        return profile[1] <= a.spread and profile[2] <= a.distance
    # Rolling sums avoid re-summing all 7 windows on every day of a universe scan.
    sums = [0.0]
    for v in close:
        sums.append(sums[-1]+v)
    fits = [False]*len(rows)
    for end in range(max(a.ma),len(rows)+1):
        means = [(sums[end]-sums[end-p])/p for p in a.ma]
        center = sum(means)/len(means)
        spread0 = (max(means)-min(means))/center
        dist0 = abs(close[end-1]/center-1)
        if abs(spread0-a.spread)<1e-9 or abs(dist0-a.distance)<1e-9:
            fits[end-1] = tight(snapshot(end))
        else:
            fits[end-1] = spread0 <= a.spread and dist0 <= a.distance
    active, events = replay(rows, a, fits, required)
    # Freeze boundaries and eligibility strictly before the event bar.
    past = rows[-a.box-1:-1]
    upper, lower = max(x[1] for x in past), min(x[2] for x in past)
    width = upper/lower-1
    prior_fit = all(fits[-1-a.streak:-1])
    c = close[-1]
    state = "watch" if width <= a.width and prior_fit and fits[-1] else "outside_setup"
    if active:
        state = active["state"]
    volumes = [x[4] for x in rows]
    v5, v20 = st.mean(volumes[-6:-1]), st.median(volumes[-21:-1])
    mas, spread, distance = snapshot(len(rows))
    run = 0
    for ok in reversed(fits):
        if not ok:
            break
        run += 1
    return {"state": state, "date": rows[-1][0].isoformat(), "close": c,
            "ma": dict(zip(a.ma, mas)), "ma_spread": spread, "price_distance": distance,
            "prior_tight_run_pass": prior_fit, "tight_bars": run,
            "active_box": active, "events": events,
            "farthest_ma": max(a.ma,key=lambda p:abs(c/mas[a.ma.index(p)]-1)),
            "box_start": past[0][0].isoformat(), "box_end": past[-1][0].isoformat(),
            "prior_box_low": lower, "prior_box_high": upper, "box_width": width,
            "volume_x_mean5": volumes[-1]/v5 if v5 else None,
            "volume_x_median20": volumes[-1]/v20 if v20 else None,
            "risk": risk(close, a.risk_bars, 252 if a.frame=="daily" else 52, a.rf)}


def command(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest="mode", required=True)
    r = modes.add_parser("recovery")
    for k in ("h", "l", "r", "c"):
        r.add_argument(k, type=float)
    s = modes.add_parser("scan")
    s.add_argument("path", type=Path, help="CSV or directory of per-symbol CSVs")
    s.add_argument("--as-of", required=True, type=date.fromisoformat)
    s.add_argument("--frame", choices=("daily", "weekly"), required=True)
    s.add_argument("--ma", default="5,10,20,30,60,120,250")
    s.add_argument("--streak", type=int, default=3)
    s.add_argument("--confirm", type=int, default=2, help="Consecutive closes outside original box")
    s.add_argument("--box", type=int, default=40)
    s.add_argument("--spread", type=float, default=.05)
    s.add_argument("--distance", type=float, default=.03)
    s.add_argument("--width", type=float, default=.15)
    s.add_argument("--risk-bars", type=int)
    s.add_argument("--rf", type=float, help="annual decimal; omit to suppress Sharpe")
    a = p.parse_args(argv)
    try:
        if a.mode == "recovery":
            return recovery(a.h, a.l, a.r, a.c)
        a.ma = [int(k) for k in a.ma.split(",")]
        if a.risk_bars is None:
            a.risk_bars = 252 if a.frame == "daily" else 52
        if min(a.ma) < 1 or len(set(a.ma)) != len(a.ma) or a.streak < 1 or min(a.box, a.risk_bars, a.confirm) < 2 or a.streak > a.box:
            raise ValueError("invalid lookback or duplicate MA")
        if any(not math.isfinite(v) or v < 0 for v in (a.width, a.spread, a.distance)):
            raise ValueError("invalid threshold")
        if a.rf is not None and (not math.isfinite(a.rf) or a.rf <= -1):
            raise ValueError("annual rf must exceed -1")
        files = sorted(a.path.glob("*.csv")) if a.path.is_dir() else [a.path]
        if not files or not a.path.exists():
            raise ValueError("no input CSVs")
        groups = {k: [] for k in ("watch", "up_test", "up_confirmed", "down_warning", "down_confirmed",
                                  "false_up", "failed_up", "repair", "outside_setup")}
        skipped = []
        for file in files:
            try:
                bars = read_bars(file, a.as_of)
                row = inspect(bars, a)
                groups[row["state"]].append({"symbol": file.stem, **row})
            except (OSError, ValueError, TypeError, OverflowError, csv.Error) as e:
                skipped.append({"symbol": file.stem, "reason": str(e)})
        for group in groups.values():
            group.sort(key=lambda row: (row["ma_spread"], row["symbol"]))
        return {"as_of": str(a.as_of), "frame": a.frame,
                "settings": {k: getattr(a, k) for k in ("ma","streak","box","confirm","spread","distance","width","rf","risk_bars")},
                "input": len(files), "valid": len(files)-len(skipped), "skipped": skipped,
                "groups": groups}
    except (ValueError, OverflowError) as e:
        p.error(str(e))


if __name__ == "__main__":
    print(json.dumps(command(), ensure_ascii=True, allow_nan=False, indent=2))
