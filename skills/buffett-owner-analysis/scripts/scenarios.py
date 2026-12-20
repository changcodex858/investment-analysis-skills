"""Conditional valuations in common-equity units. Reads a local JSON case file."""
import argparse
import json
import math
from pathlib import Path
from equity_value import value


def num(x, positive=False):
    if type(x) not in (float,int) or not math.isfinite(x) or (positive and x<=0):
        raise ValueError("expected a finite number" + (" > 0" if positive else ""))
    return x


def nonnegative(x):
    if num(x)<0:
        raise ValueError("negative cost or dividend")
    return x


def owners(row):
    # Adjustments are signed, after-tax and attributable to common shareholders.
    normal = num(row["reported"])+num(row["normalization"])
    available = normal+num(row["noncash"])-nonnegative(row["maintenance"])-num(row["working_capital"])
    return dict(normalized=normal, owner_earnings=available,
                fcfe=available-nonnegative(row["expansion"])+num(row["net_borrowing"]))


def annual_return(price, exit_price, dividends):
    if not isinstance(dividends,list) or len(dividends) not in (3,4,5):
        raise ValueError("supply 3 to 5 annual per-share dividends")
    payments = [nonnegative(x) for x in dividends]
    payments[-1] += num(exit_price,True)
    def pv(rate):
        return sum(x/(1+rate)**t for t,x in enumerate(payments,1))
    low,high = -.999999,1.0
    if pv(low)<price:
        raise ValueError("return below numeric range")
    while pv(high)>price:
        high *= 2
    for _ in range(100):
        mid = (low+high)/2
        if pv(mid)>price:
            low = mid
        else:
            high = mid
    return (low+high)/2


def scenario(case, price=None):
    method = case["method"]
    result = {"method":method}
    if method == "fcfe":
        shares = num(case["shares"],True)
        bridge = [owners(x) for x in case["years"]]
        terminal = owners(case["terminal"])
        flows = [row["fcfe"] for row in bridge]
        rate,g = num(case["rate"],True),num(case["growth"])
        extra = num(case.get("extra",0))
        result.update(value(flows,terminal["fcfe"],rate,g,shares,price,extra))
        result.update(years=bridge, terminal=terminal)
        result["rate_sensitivity"] = {str(r):value(flows,terminal["fcfe"],r,g,shares,None,extra)["per_share"]
                                       for r in [rate-.01,rate,rate+.01] if r>max(0,g)}
        iv = result["per_share"]
    elif method == "bank":
        roe, g, r = num(case["roe"]),num(case["growth"]),num(case["rate"],True)
        if not 0<=g<min(roe,r):
            raise ValueError("stable bank needs nonnegative growth below ROE and required return")
        result["justified_pb"] = (roe-g)/(r-g)
        iv = num(case["bvps"],True)*result["justified_pb"]
    elif method == "pe":
        eps = num(case["normalized_eps"],True)
        pe = num(case["pe"],True)
        iv = eps*pe
        if price:
            result["required_eps"] = price/pe
            result["eps_for_20pct_discount"] = price/.8/pe
    elif method == "index":
        iv = num(case["reference_points"],True)/num(case["reference_pe"],True)*num(case["normalized_factor"],True)*num(case["pe"],True)
    elif method == "segments":
        parts = case["attributable_equity"]
        if not isinstance(parts,dict) or not parts:
            raise ValueError("need non-overlapping common-equity segment values")
        iv = (sum(num(x) for x in parts.values())+num(case["net_adjustment"]))/num(case["shares"],True)
    else:
        raise ValueError("unknown valuation method")
    result.update(per_share_or_points=iv, safety_margin=1-price/iv if price and iv>0 else None,
                  upside=iv/price-1 if price and iv>0 else None,
                  discount_prices={str(b):iv*(1-b/100) for b in (10,20,30)} if iv>0 else {})
    if "exit_price" in case or "dividends" in case:
        if method=="index" or not price:
            raise ValueError("exit analysis needs an equity quote")
        result["conditional_annual_irr"] = annual_return(price,case["exit_price"],case["dividends"])
    return result


def run(data):
    price = data.get("price")
    if price is not None:
        num(price,True)
        if not data.get("as_of"):
            raise ValueError("date the quote or omit price")
    cases = data["cases"]
    if not isinstance(cases,dict) or not cases:
        raise ValueError("need named cases")
    if len({case["method"]=="index" for case in cases.values()})>1:
        raise ValueError("do not mix index points with share prices")
    return {"as_of":data.get("as_of"),"price":price,
            "cases":{k:scenario(case,price) for k,case in cases.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        print(json.dumps(run(data),ensure_ascii=True,allow_nan=False,indent=2))
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError,OSError) as exc:
        parser.error(str(exc))
