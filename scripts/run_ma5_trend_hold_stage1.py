"""Stage 1 for `ma5-trend-hold`, into the real results database.

Evaluates the four registered grid cells, each under both sizing rules, against
holding the same universe. Only the `rule` cell at equal slots is the verdict.
Deflates the whole grid once, then reports the registered flags and the four
volume and RSI questions. Reads bars only through the last trading day strictly
before the registered holdout. The archive is opened read-only.
"""
import argparse
import json
import sys

import numpy as np
import pandas as pd

from market_core import performance

from lab.checks import archive_properties
from lab.data.archive import default as default_archive
from lab.engine import backtest, costs, pipeline, report, score
from lab.engine.registry import require_registered
from lab.results.db import default as default_db
from lab.strategies import ma5_trend_hold as strat

STRATEGY_ID = "ma5-trend-hold"
EXECUTION = "next_open"
START = "2016-01-04"           # the first day with a daily market cap
MAX_BAD_OPENS = 0.001
BINDING_CONSTRAINT = (
    "Orders at the open in up to 74 names from one account: an equal slot is a few "
    "hundred dollars, so high-priced stocks need fractional orders. Not modelled."
)


def bad_opens(inputs):
    """Share of bars whose open lies outside the day's own range."""
    o, lo, hi = inputs.open, inputs.low, inputs.high
    seen = o.notna() & inputs.universe
    outside = ((o < lo * (1 - 1e-6)) | (o > hi * (1 + 1e-6))) & seen
    return float(outside.to_numpy().sum() / seen.to_numpy().sum())


def yearly(active):
    return float(active.mean() * score.TRADING_DAYS * 100)


def sharpe(active):
    return float(active.mean() / active.std() * np.sqrt(score.TRADING_DAYS))


def drawdown(r):
    return performance.max_drawdown(np.r_[1.0, (1 + r).cumprod().to_numpy()])


def flags(inputs, window):
    """Before-cost figures on the training window. They decide nothing."""
    zero = costs.CostModel(0.0)
    start, end = window
    etf = inputs.universe.copy()
    etf.loc[:, [c for c in etf.columns if c not in strat.ETFS]] = False
    stock = inputs.universe & ~etf
    lines = ["## Flags: training window, before costs, equal slots", "",
             "| cell | sleeve | invested | %/yr | holding %/yr | active Sharpe | max drawdown | holding drawdown "
             "| vs same exposure %/yr | vs same exposure Sharpe |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for cell in strat.CELLS:
        for sleeve, u in (("all", inputs.universe), ("ETFs", etf), ("stocks", stock)):
            w = strat.weights(inputs, cell, "equal_slot", u)
            book = backtest.run(w, inputs.returns, zero)
            r, invested = book.gross.loc[start:end], 1.0 - book.held[strat.CASH].loc[start:end].mean()
            h = strat.hold(inputs, u).loc[start:end]
            same = strat.hold(inputs, u, exposure=invested).loc[start:end]
            lines.append(
                f"| {cell} | {sleeve} | {invested:.0%} | {yearly(r):.1f} | {yearly(h):.1f} | {sharpe(r - h):.2f} "
                f"| {drawdown(r):.1f}% | {drawdown(h):.1f}% | {yearly(r - same):+.1f} | {sharpe(r - same):.2f} |")
    lines += ["", "| cell | trades | a year per slot | mean days held | share gaining | mean trade |",
              "|---|---|---|---|---|---|"]
    years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    size = inputs.universe.loc[start:end].sum(axis=1).mean()
    for cell in strat.CELLS:
        t = strat.trades(inputs, cell)
        t = t[(t["entry"] >= start) & (t["entry"] <= end)]
        lines.append(f"| {cell} | {len(t):,} | {len(t) / years / size:.1f} | {t['days'].mean():.1f} "
                     f"| {(t['ret'] > 0).mean():.0%} | {t['ret'].mean():+.3%} |")
    return lines


def question_lines(found):
    lines = ["", "## Volume and RSI: training window, before costs", "",
             "| question | signals | flagged | mean if flagged | mean if not | random mean | percentile | passed |",
             "|---|---|---|---|---|---|---|---|"]
    for name, v in found.items():
        lines.append(f"| {name} | {v['n']:,} | {v['n_flagged']:,} | {v['mean_flagged']:+.3%} | {v['mean_rest']:+.3%} "
                     f"| {v['mean_random']:+.3%} | {v['percentile']:.1f} | {'yes' if v['passed'] else 'no'} |")
    return lines + ["", "Entry rows measure the trade's return, where higher is better. Exit rows measure the five "
                    "days after the sale, where lower means the sale was right."]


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
    share = bad_opens(inputs)
    print(f"{inputs.universe.shape[1]} instruments through {end}; opens outside the day's range: {share:.4%}; "
          f"closed out at their last close: {[(t, str(d.date())) for t, d in inputs.closed_out]}", file=sys.stderr)
    if share > MAX_BAD_OPENS:
        raise SystemExit("too many opens outside the day's own range; no return computed, nothing recorded")

    first = inputs.universe.any(axis=1).idxmax()
    returns = inputs.returns.loc[first:]
    benchmark = strat.hold(inputs).loc[first:]
    manifest = json.dumps(archive_properties.report(archive_properties.run(archive)), default=str)
    db = default_db()
    evaluations = [pipeline.evaluate(
        STRATEGY_ID, {rule: strat.weights(inputs, cell, rule) for rule in reg["sizing_rules"]},
        returns, benchmark, db, produced_by=args.produced_by, effort=args.effort,
        data_manifest=manifest, binding_constraint=BINDING_CONSTRAINT,
        base_cost=costs.CostModel(reg["decision_slippage_pct"]), spy=inputs.returns["SPY"].loc[first:],
        execution=EXECUTION, stage=1, run_label=f"grid cell {cell}", grid_cell=cell)
        for cell in reg["grid_cells"]]
    pipeline.deflate_grid(evaluations, db)

    window = score.training_window(returns.index, holdout)
    extra = "\n".join(flags(inputs, window) + question_lines(
        strat.questions(inputs, reg["questions"], *window)))
    for ev in evaluations:
        text = report.render(ev)
        if ev.grid_cell == reg["decision_grid_cell"]:
            text += "\n" + extra + "\n"
            print(text)
        path = pipeline.write_report(text, f"{STRATEGY_ID}-{ev.grid_cell}", stage=1)
        print(f"wrote {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
