"""Stage 1 evaluation: the one path from a registered strategy to a report.

Everything the methodology says must not be skipped is a check on this
path rather than a habit: the strategy is registered, the sizing rules
reported are the ones registered, the benchmark measured is the one
registered, no data on or after the holdout date is touched before
Stage 3, the binding constraint is stated, costs are swept, and every run
and figure lands in the results database with its code version.

Each sizing rule is one run and one trial. Counting them as trials errs
towards over-deflation, which is the safe direction: they are different
return streams and any of them could have been the one reported.
"""
import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from lab import config
from lab.engine import backtest, costs, registry, score, sizing, stats
from lab.engine.book import Book
from lab.results import db as results_db

HOLDOUT_STAGE = 3


class HoldoutViolation(RuntimeError):
    """Data on or after the registered holdout date reached a pre-Stage-3 run."""


class BenchmarkCoverage(RuntimeError):
    """The benchmark does not cover the returns being evaluated."""


#: The share of return dates with no benchmark observation that is tolerated
#: without a written acknowledgement. Two percent absorbs holidays and a late
#: listing of a few weeks; nine years of a twenty-six year sample does not fit.
BENCHMARK_GAP_TOLERANCE = 0.02


class RegistrationMismatch(RuntimeError):
    """What was passed to evaluate is not what was registered."""


@dataclass
class SizingResult:
    name: str
    run_id: str
    headline: dict
    regime: object
    sweep: list
    turnover_annual: float
    gross_used: float
    kelly_quarter: float
    zeroed_position_days: int
    has_shorts: bool
    cell: tuple = None          # (slippage_pct, borrow_apr) the figures above are read at
    decides: bool = None        # True: the verdict reads this one; None: rule set v1
    training: dict = None       # rule set v2: training-window Sharpe, before the holdout opens
    pooled: dict = None         # rule set v2, Stage 3: the score, training and holdout pooled
    kill: dict = None           # the registered kill gate, computed; None when not registered as numbers
    active: object = None       # net minus benchmark, kept so a whole grid can be deflated at the end


@dataclass
class Evaluation:
    strategy_id: str
    stage: int
    spec: dict
    binding_constraint: str
    benchmark_name: str
    ruleset: str = "v1"
    execution: str = None
    decision_cell: tuple = None
    holdout_candidates: int = None   # how many candidates have read this holdout, this one included
    book_note: str = None
    grid_cell: str = None
    grid_deflated: bool = None       # False until deflate_grid has seen every declared cell
    results: list = field(default_factory=list)


def sharpe_variance(db, family, name="active_sharpe_periodic"):
    """Sample variance of Sharpe across the family's recorded runs, or None
    when fewer than two exist. Not assumed: with one point there is no
    dispersion to measure, and the report says it did not deflate."""
    values = db.family_figures(family, name)  # family=None: lab-wide
    return float(np.var(values, ddof=1)) if len(values) >= 2 else None


def _guard_holdout(spec, stage, *frames):
    holdout = pd.Timestamp(spec["registration"]["holdout_start"])
    if stage >= HOLDOUT_STAGE:
        return
    for f in frames:
        if len(f.index) and f.index.max() >= holdout:
            raise HoldoutViolation(
                f"data through {f.index.max():%Y-%m-%d} reaches the holdout starting "
                f"{holdout:%Y-%m-%d}; it stays unseen until Stage {HOLDOUT_STAGE}"
            )


MAX_ROWS_PER_YEAR = 270        # weekdays with no holidays give 261; crypto's own calendar gives 365
RATE_CHECK_MIN_DAYS = 90       # a shorter span says nothing about a rate


def _guard_row_rate(returns):
    """Refuse a return series with more rows a year than the equity calendar.

    Every Sharpe here is annualised with 252, which is only right for rows on
    that calendar. A 365-row crypto series annualised at 252 understates its
    Sharpe by about a fifth, and nothing in the figures would show it.
    """
    index = returns.index
    span = (index.max() - index.min()).days if len(index) > 1 else 0
    if span < RATE_CHECK_MIN_DAYS:
        return
    per_year = (len(index) - 1) / (span / 365.25)
    if per_year > MAX_ROWS_PER_YEAR:
        raise ValueError(
            f"the return series has {per_year:.0f} rows a year; the lab annualises at 252, "
            f"so a series on another calendar must be folded onto the equity calendar first")


def _guard_benchmark(reg, returns, benchmark):
    """Refuse a benchmark that silently shortens the evaluated sample.

    `stats.summarise` keeps only the dates both series share, so a benchmark
    that starts late drops every earlier year from every reported figure and
    leaves only a smaller day count to show it. A registration that accepts
    the shorter sample says so in `benchmark_coverage_acknowledged`, before
    the run.
    """
    covered = returns.index.isin(benchmark.dropna().index)
    gap = 1.0 - float(covered.mean()) if len(covered) else 0.0
    if gap <= BENCHMARK_GAP_TOLERANCE:
        return
    first = benchmark.dropna().index.min() if benchmark.notna().any() else None
    if str(reg.get("benchmark_coverage_acknowledged", "")).strip():
        return
    raise BenchmarkCoverage(
        f"benchmark {reg['benchmark']!r} has no observation on {gap:.1%} of the "
        f"{len(covered)} return dates (it starts {first:%Y-%m-%d}; the returns start "
        f"{returns.index.min():%Y-%m-%d}), so those dates would drop out of every "
        "figure. Name a benchmark that covers the sample, or write the shorter "
        "sample into the registration as benchmark_coverage_acknowledged before running."
    )


def evaluate(strategy_id, weights_by_sizing, returns, benchmark, db, produced_by,
             effort, data_manifest, binding_constraint, base_cost,
             spy=None, book=None, stage=1, lag=1, on_missing="raise",
             registry_directory=None, today=None, execution=None, funding=None,
             round_trip=None, run_label=None, grid_cell=None):
    spec = registry.require_registered(strategy_id, registry_directory, today=today)
    reg = spec["registration"]
    if not (binding_constraint or "").strip():
        raise ValueError("every Stage 1 report states its binding constraint")
    if set(weights_by_sizing) != set(reg["sizing_rules"]):
        raise RegistrationMismatch(
            f"sizing rules passed {sorted(weights_by_sizing)} differ from "
            f"registered {sorted(reg['sizing_rules'])}"
        )
    if getattr(benchmark, "name", None) != reg["benchmark"]:
        raise RegistrationMismatch(
            f"benchmark series is named {getattr(benchmark, 'name', None)!r}; "
            f"registered benchmark is {reg['benchmark']!r}"
        )
    _guard_holdout(spec, stage, returns, benchmark, *weights_by_sizing.values())
    _guard_benchmark(reg, returns, benchmark)
    _guard_row_rate(returns)

    registered_trip = reg.get("round_trip")
    if isinstance(registered_trip, bool):
        if round_trip is not None and round_trip != registered_trip:
            raise RegistrationMismatch(
                f"round_trip={round_trip!r} passed; the registration says {registered_trip!r}")
        round_trip = registered_trip
    round_trip = bool(round_trip)

    if grid_cell not in (reg.get("grid_cells") or [None]):
        raise RegistrationMismatch(
            f"grid_cell={grid_cell!r} passed; the registered cells are {reg.get('grid_cells')}")
    deciding_cell = grid_cell == reg.get("decision_grid_cell")

    regime_start = pd.Timestamp(reg["current_regime_start"])
    family = spec["family"]
    version = registry.ruleset(spec)
    if version == "v2" and not (execution or "").strip():
        raise ValueError("a rule set v2 evaluation states its execution convention")
    if version == "v2" and stage >= HOLDOUT_STAGE and execution != reg["decision_execution"]:
        raise RegistrationMismatch(
            f"the holdout is read once, under the registered execution convention "
            f"{reg['decision_execution']!r}; {execution!r} would be a second look")
    if version == "v2" and stage >= HOLDOUT_STAGE:
        score.require_holdout_days(returns.index.intersection(benchmark.dropna().index),
                                   reg["holdout_start"])
        if db.has_read_holdout(strategy_id, reg["holdout_start"]):
            raise results_db.HoldoutAlreadyRead(
                f"{strategy_id!r} has already read the holdout from {reg['holdout_start']}")
    out = Evaluation(strategy_id, stage, spec, binding_constraint, reg["benchmark"],
                     ruleset=version, execution=execution, grid_cell=grid_cell,
                     grid_deflated=False if grid_cell is not None else None)
    if isinstance(book, Book):
        out.book_note = book.note(today)
        book = book.returns

    for name, weights in weights_by_sizing.items():
        probe = backtest.run(weights, returns, base_cost.with_(borrow_apr=0.0, margin_apr=0.0), lag, on_missing,
                             funding=funding, round_trip=round_trip)
        models = costs.sweep(base_cost, probe.has_shorts, probe.max_long_gross > 1.0 + backtest.EXPOSURE_TOLERANCE,
                             margin_apr=base_cost.margin_apr,
                             slippage_sweep=reg.get("slippage_sweep_pct"))
        if version == "v2":
            if probe.has_shorts and reg.get("decision_borrow_apr") is None:
                raise costs.CostNotStated(
                    "this book shorts, so the registration must state decision_borrow_apr")
            head = costs.cell(models, reg["decision_slippage_pct"],
                              reg.get("decision_borrow_apr") if probe.has_shorts else None)
            decides = (name == reg["decision_sizing"] and execution == reg["decision_execution"]
                       and deciding_cell)
            out.decision_cell = (head.slippage_pct, head.borrow_apr)
        else:
            head, decides = costs.headline(models), None

        run_id = db.record_run(
            strategy_id, stage,
            {"sizing": name, "parameters": reg["parameters"], "lag": lag,
             "ruleset": version, "execution": execution, "funding": funding is not None,
             "cell": [head.slippage_pct, head.borrow_apr], "decides": decides,
             "on_missing": on_missing, "base_cost": vars(base_cost),
             "round_trip": round_trip, "label": run_label, "grid_cell": grid_cell,
             "sweep": [vars(m) for m in models]},
            produced_by, effort, data_manifest=data_manifest,
        )
        db.record_trial(run_id, family, reason=f"stage {stage} evaluation, sizing {name}")
        if version == "v2" and stage >= HOLDOUT_STAGE:
            probe_net = probe.net
            score.require_holdout_ready(probe_net, benchmark, reg["holdout_start"])
            if out.holdout_candidates is None:
                db.record_holdout_look(strategy_id, reg["holdout_start"], run_id)
                out.holdout_candidates = db.holdout_look_count(reg["holdout_start"])

        sweep_rows, head_bt, kill = [], None, None
        for m in models:
            bt = backtest.run(weights, returns, m, lag, on_missing, funding=funding, round_trip=round_trip)
            s = stats.summarise(bt.net, benchmark)
            sweep_rows.append({"slippage_pct": m.slippage_pct, "borrow_apr": m.borrow_apr,
                               "active_t": s["active_t_newey_west"], "band": s["band"],
                               "active_pct_per_year": s["active_mean_pct_per_year"],
                               "absolute_sharpe_annual": s["absolute_sharpe_annual"]})
            tag = f"slip={m.slippage_pct}|borrow={m.borrow_apr}"
            db.record_figure(run_id, f"active_t|{tag}", s["active_t_newey_west"])
            if version == "v2":
                at_cell = score.training_score(bt.net, benchmark, reg["holdout_start"])["sharpe"]
                sweep_rows[-1]["training_sharpe"] = at_cell
                db.record_figure(run_id, f"training_active_sharpe|{tag}", at_cell, "annualised")
                if decides and m.slippage_pct == reg.get("kill_slippage_pct") \
                        and m.borrow_apr == head.borrow_apr:
                    floor = reg["kill_training_sharpe_below"]
                    # An undefined Sharpe cannot clear a floor, so it fires.
                    kill = {"slippage_pct": m.slippage_pct, "sharpe": at_cell, "floor": floor,
                            "fired": not at_cell >= floor}
            if m is head:
                head_bt = bt
                db.record_figure(run_id, "active_sharpe_periodic", s["active_sharpe_periodic"], "per day")
                db.record_figure(run_id, "active_t", s["active_t_newey_west"], "t on active return")
                db.record_figure(run_id, "annual_turnover", bt.annual_turnover, "x equity per year")

        trials, var = db.trial_count(family), sharpe_variance(db, family)
        headline = stats.summarise(
            head_bt.net, benchmark, spy=spy, book=book, trials=trials, sharpe_variance=var,
            lab_trials=db.trial_count(), lab_sharpe_variance=sharpe_variance(db, None))
        regime_net = head_bt.net[head_bt.net.index >= regime_start]
        try:
            regime = stats.summarise(regime_net, benchmark)
        except ValueError as exc:
            regime = str(exc)

        training = pooled = None
        if version == "v2":
            training = score.training_score(head_bt.net, benchmark, reg["holdout_start"])
            db.record_figure(run_id, "training_active_sharpe", training["sharpe"], "annualised")
            if stage >= HOLDOUT_STAGE:
                pooled = score.pooled_score(head_bt.net, benchmark, reg["holdout_start"])
                db.record_figure(run_id, "pooled_active_sharpe", pooled["sharpe"], "annualised")

        gross_used = float(head_bt.held.abs().sum(axis=1).max())
        out.results.append(SizingResult(
            name, run_id, headline, regime, sweep_rows, head_bt.annual_turnover,
            gross_used, sizing.kelly_leverage(head_bt.net), head_bt.zeroed_position_days,
            head_bt.has_shorts, (head.slippage_pct, head.borrow_apr), decides,
            training, pooled, kill, score._active(head_bt.net, benchmark),
        ))
    return out


def deflate_grid(evaluations, db):
    """Deflate every cell of a declared grid over the whole grid, once.

    Deflating each cell as it ran gave the first cell the lightest haircut and
    the last the heaviest, by order alone, and the cells not yet run were
    missing from both the count and the dispersion. Every registered cell has
    to be present, so a grid cannot be reported with a bad cell left out.
    """
    first = evaluations[0]
    declared = first.spec["registration"].get("grid_cells") or []
    have = [ev.grid_cell for ev in evaluations]
    if sorted(map(str, have)) != sorted(declared) or len({ev.strategy_id for ev in evaluations}) != 1:
        raise RegistrationMismatch(f"cells evaluated {have} differ from the registered grid {declared}")
    family = first.spec["family"]
    trials, var = db.trial_count(family), sharpe_variance(db, family)
    lab_trials, lab_var = db.trial_count(), sharpe_variance(db, None)
    for ev in evaluations:
        for r in ev.results:
            r.headline["deflated"] = stats.deflate(r.active, trials, var)
            r.headline["deflated_lab"] = stats.deflate(r.active, lab_trials, lab_var)
        ev.grid_deflated = True


def write_report(text, strategy_id, stage):
    d = os.path.join(config.data_dir(), "reports")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{strategy_id}-stage{stage}.md")
    with open(path, "w") as handle:
        handle.write(text)
    return path
