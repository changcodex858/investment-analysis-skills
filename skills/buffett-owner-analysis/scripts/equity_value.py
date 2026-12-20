"""Two-stage equity DCF. All amounts belong to common equity, in matching units."""
import argparse
import json
import math


def value(flows, terminal_cash, rate, growth, shares, price=None, extra=0.0):
    if not flows or not all(map(math.isfinite, [*flows, terminal_cash, rate, growth, shares, extra])):
        raise ValueError("Supply at least one forecast and finite numeric inputs.")
    if price is not None and (not math.isfinite(price) or price <= 0):
        raise ValueError("Omit unverified price or supply a positive quote.")
    if not (rate > growth > -1 and rate > 0 and shares > 0 and terminal_cash > 0):
        raise ValueError("Require positive rate, shares, price, terminal cash and -1 < growth < rate.")
    pv = sum(x / (1 + rate) ** n for n, x in enumerate(flows, 1))
    tv = terminal_cash / (rate - growth) / (1 + rate) ** len(flows)
    equity = pv + tv + extra
    iv = equity / shares
    return dict(forecast_pv=pv, terminal_pv=tv, equity_value=equity, per_share=iv,
                terminal_fraction_of_operating_pv=tv / (pv + tv) if pv + tv > 0 else None,
                safety_margin=1-price/iv if iv > 0 and price else None,
                upside=iv/price-1 if iv > 0 and price else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flows", nargs="+", required=True, type=float, help="Annual FCFE for years 1..N")
    parser.add_argument("--price", type=float, help="Verified current quote, if available")
    for key in ("terminal-cash", "rate", "growth", "shares"):
        parser.add_argument("--" + key, required=True, type=float)
    parser.add_argument("--extra", type=float, default=0, help="Net non-operating equity value not in the flows")
    args = parser.parse_args()
    try:
        print(json.dumps(value(**vars(args)), indent=2, allow_nan=False))
    except (ValueError, OverflowError) as exc:
        parser.error(str(exc))
