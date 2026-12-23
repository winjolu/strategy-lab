"""Stage 1 for `ibs-etf`, into the real results database.

Evaluates the two registered grid cells, close to close and open to open, each
under both sizing rules, against the ETFs held at the strategy's own past
exposure. Only close to close at equal slots is the verdict. Deflates the
grid once, then reports the registered flags, including the 3:55 check from
`scripts/fetch_ibs_preclose.py`. Reads daily bars only through the last trading
day strictly before the registered holdout; the 3:55 check reads signals in a
later span and no returns. The archive is opened read-only.
"""
import argparse
import json
import sys

import numpy as np
import pandas as pd

from lab import config
from lab.checks import archive_properties
from lab.data.archive import default as default_archive
from lab.engine import backtest, costs, pipeline, report, score
from lab.engine.registry import require_registered
from lab.results.db import default as default_db
from lab.strategies import ibs_etf as strat

STRATEGY_ID = "ibs-etf"
START = "1998-12-22"           # the sector SPDRs' first day
CHECK_SPAN = ("2026-04-07", "2026-11-13")
BINDING_CONSTRAINT = (
    "Execution at the close from a 3:55 p.m. reading of the day's range, through "
    "market-on-close orders for up to 15 ETFs. Not yet confirmed with the broker."
)


def yearly(r):
    return float(r.mean() * score.TRADING_DAYS * 100)


def sharpe(r):
    return float(r.mean() / r.std() * np.sqrt(score.TRADING_DAYS))


def flags(inputs, window, weights, benchmark):
    start, end = window
    zero = costs.CostModel(0.0)
    r = inputs.returns["close_to_close"]
    book = backtest.run(weights, r, zero)
    elig = inputs.eligible()
    slots = elig.astype(float).div(elig.sum(axis=1), axis=0).fillna(0.0)
    hold = strat.held_return(slots.loc[elig.any(axis=1)], r)
    g, b, h = (x.loc[start:end] for x in (book.gross, benchmark, hold))
    bil = inputs.bil["close_to_close"].loc[start:end]
    invested = book.held.sum(axis=1).loc[start:end].mean()
    sig = (inputs.signal() & elig).loc[start:end]
    entries = (sig & ~sig.shift(1, fill_value=False)).to_numpy().sum()
    years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    return [
        "## Flags: training window, close to close, equal slots, before costs", "",
        f"- Invested {invested:.0%} of the book on average; {entries / years / elig.loc[start:end].sum(axis=1).mean():.1f} "
        f"entries a year per slot; turnover {book.annual_turnover:.1f}x the book a year over the whole history.",
        f"- Strategy {yearly(g):.2f}% a year; HOLD_AT_EXPOSURE {yearly(b):.2f}%; the ETFs held outright {yearly(h):.2f}%; "
        f"BIL {yearly(bil):.2f}%.",
        f"- Active Sharpe against holding outright {sharpe(g - h):.2f}; against BIL {sharpe(g - bil.reindex(g.index).fillna(0)):.2f}.",
        "- Idle money earns nothing here, so the absolute figures understate a book that keeps cash in bills.",
    ]


def preclose_lines(archive):
    """The registered 3:55 check. Its span is after the training window, so it
    reads its own high, low and close for that span and computes no return."""
    bars = pd.read_csv(config.data_file("ibs-preclose-bars.csv"))
    early = strat.preclose_ibs(bars)
    daily = archive.fund_bars(list(strat.ETFS), start=CHECK_SPAN[0], end=CHECK_SPAN[1],
                              columns=["ticker", "date", "high", "low", "close"])
    wide = {k: daily.pivot(index="date", columns="ticker", values=k) for k in ("high", "low", "close")}
    final = strat.ibs(wide["high"], wide["low"], wide["close"])
    early, final = (x.loc[CHECK_SPAN[0]:CHECK_SPAN[1]] for x in (early, final))
    d = strat.disagreement(early, final)
    return ["", "## The 3:55 check (signals only, no returns)", "",
            f"From {early.index.min():%Y-%m-%d} to {early.index.max():%Y-%m-%d}, {d['etf_days']:,} ETF-days: the signal at "
            f"3:55 p.m. differs from the signal at the close on {d['differ']:.1%} of them. Of {d['signals_at_close']:,} "
            f"signals at the close, {d['missed']:,} were not showing at 3:55; {d['false']:,} signals showing at 3:55 "
            "were gone by the close."]


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--produced-by", required=True,
                   help="who ran this, for the results database; never hardcoded here")
    p.add_argument("--effort", required=True)
    args = p.parse_args()

    reg = require_registered(STRATEGY_ID)["registration"]
    holdout = reg["holdout_start"]
    archive = default_archive()
    calendar = archive.trading_days(start=START, end=holdout)
    end = str(calendar[calendar < holdout].max().date())
    inputs = strat.load(archive, START, end)
    elig, sig = inputs.eligible(), inputs.signal()
    w = {rule: strat.weights(sig, elig, rule) for rule in reg["sizing_rules"]}
    bench_w = strat.benchmark_weights(elig, w["equal_slot"])

    manifest = json.dumps(archive_properties.report(archive_properties.run(archive)), default=str)
    db = default_db()
    evaluations, benchmarks = [], {}
    for cell in reg["grid_cells"]:
        returns = inputs.returns[cell]
        bench = strat.held_return(bench_w, returns).rename(strat.BENCHMARK)
        first = bench_w.index[0]
        returns, bench = returns.loc[first:], bench.loc[first:]
        benchmarks[cell] = bench
        evaluations.append(pipeline.evaluate(
            STRATEGY_ID, w, returns, bench, db, produced_by=args.produced_by, effort=args.effort,
            data_manifest=manifest, binding_constraint=BINDING_CONSTRAINT,
            base_cost=costs.CostModel(reg["decision_slippage_pct"]),
            spy=returns["SPY"], execution=cell, stage=1, run_label=f"grid cell {cell}", grid_cell=cell))
    pipeline.deflate_grid(evaluations, db)

    window = score.training_window(benchmarks["close_to_close"].index, holdout)
    extra = "\n".join(flags(inputs, window, w["equal_slot"], benchmarks["close_to_close"]) + preclose_lines(archive))
    for ev in evaluations:
        text = report.render(ev)
        if ev.grid_cell == reg["decision_grid_cell"]:
            text += "\n" + extra + "\n"
            print(text)
        path = pipeline.write_report(text, f"{STRATEGY_ID}-{ev.grid_cell}", stage=1)
        print(f"wrote {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
