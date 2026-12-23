"""Signal, sizing and benchmark for `ibs-etf`.

The registered strategy in one sentence: hold an index or sector ETF from a
close in the bottom fifth of its day's range to the next close, held on while
the signal repeats. The reasoning is in `registry/ibs-etf.md`; this module is
the code that reasoning describes and nothing more.

Frames are dates by tickers. A weight dated `t` uses the bar of `t` and is
applied by the engine from the close of `t` (close to close) or the open of the
next day (open to open).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from lab.engine import backtest, costs
from lab.engine import returns as returns_mod

ETFS = ("SPY", "QQQ", "IWM", "DIA",
        "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC")
BENCHMARK = "HOLD_AT_EXPOSURE"
CELLS = ("close_to_close", "open_to_open")

# Registered parameters, kept here because the code needs the numbers.
IBS_BELOW = 0.2
EXPOSURE_LOOKBACK_DAYS = 252
EXPOSURE_MIN_DAYS = 63
MIN_BARS = 5

BAR_COLUMNS = ["ticker", "date", "open", "high", "low", "close", "closeadj", "volume"]


def ibs(high, low, close):
    """(close - low) / (high - low); undefined on a day with no range."""
    span = high - low
    return ((close - low) / span.where(span > 0)).clip(0.0, 1.0)


def signal(high, low, close, below=IBS_BELOW):
    return (ibs(high, low, close) < below).fillna(False)


def eligible(close):
    """From an ETF's fifth bar, on every day it has one."""
    return close.notna() & (close.notna().cumsum() >= MIN_BARS)


def weights(sig, elig, rule):
    """Decision weights. Each row sums to at most one; idle money earns nothing."""
    held = (sig & elig).astype(float)
    if rule == "equal_slot":
        n = elig.sum(axis=1)
    elif rule == "signal_equal":
        n = held.sum(axis=1)
    else:
        raise ValueError(f"unknown sizing rule {rule!r}")
    return held.div(n.replace(0, np.nan), axis=0).fillna(0.0)


def exposure(w, lookback=EXPOSURE_LOOKBACK_DAYS, min_days=EXPOSURE_MIN_DAYS):
    """The average share of the book held over the days through each close."""
    return w.sum(axis=1).rolling(lookback, min_periods=min_days).mean()


def benchmark_weights(elig, equal_slot_weights):
    """Every eligible ETF in an equal slot, scaled to the strategy's past exposure."""
    slots = elig.astype(float).div(elig.sum(axis=1).replace(0, np.nan), axis=0)
    level = exposure(equal_slot_weights)
    return slots.mul(level, axis=0).dropna(how="all").fillna(0.0)


def held_return(w, returns):
    """What `w` earned before costs, on the engine's own timing."""
    return backtest.run(w, returns, costs.CostModel(0.0)).gross


@dataclass
class Inputs:
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    returns: dict              # cell -> dates by tickers
    bil: dict                  # cell -> BIL's return on the same basis

    def signal(self):
        return signal(self.high, self.low, self.close)

    def eligible(self):
        return eligible(self.close)


def assemble(bars):
    """Raw high, low and close for the signal; adjusted returns for both cells."""
    wide = {k: returns_mod._pivot(bars, k) for k in ("high", "low", "close")}
    names = [c for c in wide["close"].columns if c != "BIL"]
    cc, oo = returns_mod.close_to_close(bars), returns_mod.open_to_open(bars)
    return Inputs(*(wide[k][names] for k in ("high", "low", "close")),
                  {"close_to_close": cc[names], "open_to_open": oo[names]},
                  {"close_to_close": cc["BIL"], "open_to_open": oo["BIL"]})


def load(archive, start, end):
    """`Inputs` from the archive, reading nothing after `end`."""
    return assemble(archive.fund_bars(list(ETFS) + ["BIL"], start=start, end=end, columns=BAR_COLUMNS))


# ----- the 3:55 check -----------------------------------------------------

def preclose_ibs(five_minute, cutoff="15:55"):
    """IBS per day from the bars that end by `cutoff`, Eastern time.

    `five_minute` has `ticker`, `start` (bar start, Eastern) and the bar's
    `high`, `low` and `close`. A bar starting at 15:50 ends at 15:55, so it is
    the last one counted; its close is the 3:55 price.
    """
    f = five_minute.copy()
    f["start"] = pd.to_datetime(f["start"])
    end = f["start"] + pd.Timedelta(minutes=5)
    f = f[(f["start"].dt.strftime("%H:%M") >= "09:30") & (end.dt.strftime("%H:%M") <= cutoff)]
    f = f.sort_values("start")
    f["date"] = f["start"].dt.normalize()
    day = f.groupby(["ticker", "date"]).agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    return ibs(day["high"], day["low"], day["close"]).unstack("ticker")


def disagreement(at_cutoff, at_close, below=IBS_BELOW):
    """Share of ETF-days whose signal at the cutoff differs from the one at the close."""
    a, b = at_cutoff.align(at_close, join="inner")
    both = a.notna() & b.notna()
    early, final = (a < below) & both, (b < below) & both
    n = int(both.to_numpy().sum())
    return {"etf_days": n, "differ": float((early != final).to_numpy().sum() / n) if n else float("nan"),
            "missed": int((final & ~early).to_numpy().sum()), "false": int((early & ~final).to_numpy().sum()),
            "signals_at_close": int(final.to_numpy().sum())}
