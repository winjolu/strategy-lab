"""Universe, signals, sizing and trade questions for `ma5-trend-hold`.

The registered strategy in one sentence: hold an instrument only from a close
above a rising 5-day average until a close below that average, trading at the
next open. The reasoning is in `registry/ma5-trend-hold.md`; this module is the
code that reasoning describes and nothing more.

Every frame is dates by tickers. A row dated `t` uses closes through `t` and is
applied by the engine from the open of the next trading day.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from lab.data import sp500_membership
from lab.engine import backtest, controls, costs
from lab.engine import returns as returns_mod

INDEX_ETFS = ("SPY", "QQQ", "IWM", "DIA")
SECTOR_ETFS = ("XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC")
INDUSTRY_ETFS = ("SMH", "XBI", "KRE", "XOP", "ITB", "IYT", "GDX", "IBB", "XRT")
ETFS = INDEX_ETFS + SECTOR_ETFS + INDUSTRY_ETFS
CASH = "BIL"
BENCHMARK = "HOLD_SAME_UNIVERSE"
CELLS = ("rule", "weekly", "mirror", "buffer")

# Registered parameters, kept here because the code needs the numbers.
MA_BARS = 5
BLUE_CHIPS = 50
VOL_LOOKBACK_DAYS = 63
BUFFER_ATR = 0.25
ATR_DAYS = 14

BAR_COLUMNS = ["ticker", "date", "open", "high", "low", "close", "closeadj", "volume"]


# ----- the universe ------------------------------------------------------

def period_ends(index, freq):
    """The last trading day of each complete week or month in `index`.

    The final date is left out: whether it ends its period depends on the next
    trading day, which is not in the data.
    """
    periods = index.to_period(freq)
    return index[:-1][periods[:-1] != periods[1:]]


def largest(membership, caps, n=BLUE_CHIPS):
    """The `n` largest members on one date, from that date's market caps."""
    eligible = caps[caps.index.isin(membership)].dropna()
    if len(eligible) < n:
        raise ValueError(f"only {len(eligible)} members have a market cap; need {n}")
    return list(eligible.sort_values(ascending=False, kind="stable").index[:n])


def blue_chip_lists(archive, days, n=BLUE_CHIPS):
    """{month-end: tickers}, each from membership and market cap on that day."""
    ends = period_ends(days, "M")
    panel = sp500_membership.membership_panel(archive, ends)
    out = {}
    for day in ends:
        members = list(panel.columns[panel.loc[day]])
        iso = str(day.date())
        caps = archive.daily_fundamentals(members, start=iso, end=iso,
                                          columns=["ticker", "date", "marketcap"])
        out[day] = largest(members, caps.set_index("ticker")["marketcap"], n)
    return out


def universe_mask(close, lists, etfs=ETFS):
    """True where an instrument is in the universe at that close.

    An ETF is in from its fifth bar, when its average exists; a stock is in
    from the month-end that chose it until the next one. Nothing is in before
    the first list, or on a day it has no close.
    """
    mask = pd.DataFrame(False, close.index, close.columns)
    ends = sorted(lists)
    for i, day in enumerate(ends):
        rows = close.index >= day
        if i + 1 < len(ends):
            rows &= close.index < ends[i + 1]
        mask.loc[rows, lists[day]] = True
    mask.loc[close.index >= ends[0], [e for e in etfs if e in close.columns]] = True
    return mask & close.notna() & close.rolling(MA_BARS).mean().notna()


# ----- the signals -------------------------------------------------------

def _state(entry, exit_):
    """1 from an entry until the next exit, 0 otherwise. Never both at once."""
    raw = pd.DataFrame(np.nan, entry.index, entry.columns)
    raw = raw.mask(exit_, 0.0).mask(entry, 1.0)
    return raw.ffill().fillna(0.0).astype(bool)


def true_range_average(high, low, close, days=ATR_DAYS):
    prev = close.shift(1)
    tr = np.maximum(high - low, np.maximum((high - prev).abs(), (low - prev).abs()))
    return tr.rolling(days).mean()


def signals(cell, close, high=None, low=None):
    """(entry, exit) at each close for one grid cell, from adjusted prices.

    "The average is rising" is written as today's close above the close five
    bars ago, which is the same statement without the rounding error of
    subtracting two means.
    """
    ma = close.rolling(MA_BARS).mean()
    rising, falling = close > close.shift(MA_BARS), close < close.shift(MA_BARS)
    if cell in ("rule", "weekly"):
        return (close > ma) & rising, close < ma
    if cell == "mirror":
        return (close < ma) & falling, close > ma
    if cell == "buffer":
        line = ma - BUFFER_ATR * true_range_average(high, low, close)
        return (close > ma) & rising, close < line
    raise ValueError(f"unknown grid cell {cell!r}")


def state(cell, close, high, low):
    """Whether each instrument's signal is long at each close."""
    if cell == "weekly":
        weekly = close.loc[period_ends(close.index, "W-FRI")]
        held = _state(*signals(cell, weekly))
        return held.reindex(close.index, method="ffill").fillna(False).astype(bool)
    return _state(*signals(cell, close, high, low))


# ----- sizing ------------------------------------------------------------

def slots(universe, rule, vol=None):
    """Each eligible instrument's slot, held or not. Rows sum to one."""
    if rule == "equal_slot":
        raw = universe.astype(float)
    elif rule == "inverse_vol":
        raw = (1.0 / vol.where(vol > 0)).where(universe).fillna(0.0)
    else:
        raise ValueError(f"unknown sizing rule {rule!r}")
    return raw.div(raw.sum(axis=1).replace(0.0, np.nan), axis=0).fillna(0.0)


def with_cash(weights):
    """The same weights with everything idle in BIL."""
    out = weights.copy()
    out[CASH] = (1.0 - weights.sum(axis=1)).clip(lower=0.0)
    return out


# ----- assembly ----------------------------------------------------------

@dataclass
class Inputs:
    open: pd.DataFrame         # adjusted, like the three below
    close: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    volume: pd.DataFrame
    returns: pd.DataFrame      # open to open, BIL included
    universe: pd.DataFrame
    closed_out: list           # (ticker, date) of names sold at their last close


def sell_at_last_close(returns, open_, close):
    """Give a name that stops trading its last day, then nothing.

    Open-to-open returns need a next open. A company taken over has none, so
    its last row would be missing while it is still held. It earns its last
    open to its last close, and is cash the day after, when the next decision
    drops it. Any other missing return is left missing, for the engine to refuse.
    """
    out, done = returns.copy(), []
    for ticker in returns.columns:
        last = close[ticker].last_valid_index()
        if last is None or last >= returns.index[-1]:
            continue
        out.loc[last, ticker] = close.at[last, ticker] / open_.at[last, ticker] - 1.0
        out.loc[returns.index[returns.index.get_loc(last) + 1], ticker] = 0.0
        done.append((ticker, last))
    return out, done


def assemble(bars, lists, etfs=ETFS):
    factor = bars["closeadj"] / bars["close"]
    adj = bars.assign(open=bars["open"] * factor, high=bars["high"] * factor,
                      low=bars["low"] * factor, close=bars["closeadj"])
    wide = {k: returns_mod._pivot(adj, k) for k in ("open", "high", "low", "close", "volume")}
    returns, closed = sell_at_last_close(returns_mod.open_to_open(bars), wide["open"], wide["close"])
    names = [c for c in wide["close"].columns if c != CASH]
    mask = universe_mask(wide["close"][names], lists, etfs)
    return Inputs(*(wide[k][names] for k in ("open", "close", "high", "low", "volume")),
                  returns, mask, [x for x in closed if x[0] != CASH])


def weights(inputs, cell, rule, universe=None):
    """Decision weights for one grid cell and sizing rule, cash included."""
    universe = inputs.universe if universe is None else universe
    vol = inputs.close.pct_change(fill_method=None).rolling(VOL_LOOKBACK_DAYS).std()
    held = state(cell, inputs.close, inputs.high, inputs.low)
    w = slots(universe, rule, vol).where(held, 0.0)
    return with_cash(w.loc[universe.any(axis=1)])


def hold(inputs, universe=None, exposure=1.0):
    """Every eligible instrument in its equal slot all the time, before costs."""
    universe = inputs.universe if universe is None else universe
    w = with_cash(slots(universe, "equal_slot").loc[universe.any(axis=1)] * exposure)
    return backtest.run(w, inputs.returns, costs.CostModel(0.0)).gross.rename(BENCHMARK)


# ----- trades, and the four questions ------------------------------------

def trades(inputs, cell="rule"):
    """One row per completed trade: signal dates, return and holding period."""
    held = (state(cell, inputs.close, inputs.high, inputs.low) & inputs.universe).to_numpy()
    open_ = inputs.open.to_numpy()
    dates, rows = inputs.close.index, []
    for j, ticker in enumerate(inputs.close.columns):
        step = np.diff(held[:, j].astype(int), prepend=0)
        for a, b in zip(np.flatnonzero(step == 1), np.flatnonzero(step == -1)):
            if b + 1 < len(dates):
                rows.append((ticker, dates[a], dates[b], open_[b + 1, j] / open_[a + 1, j] - 1.0, b - a))
    return pd.DataFrame(rows, columns=["ticker", "entry", "exit", "ret", "days"])


def rsi(close, days):
    """Wilder's relative strength index."""
    move = close.diff()
    up = move.clip(lower=0).ewm(alpha=1.0 / days, adjust=False, min_periods=days).mean()
    down = (-move.clip(upper=0)).ewm(alpha=1.0 / days, adjust=False, min_periods=days).mean()
    return 100.0 * up / (up + down)


def questions(inputs, q, start, end, seed=0):
    """The four registered comparisons over signals dated `start` to `end`."""
    index, columns = inputs.close.index, inputs.close.columns
    entry, exit_ = signals("rule", inputs.close)
    entry_value = pd.DataFrame(np.nan, index, columns)
    exit_value = entry_value.copy()
    n = q["exit_horizon_days"]
    after = inputs.open.shift(-1 - n) / inputs.open.shift(-1) - 1.0
    for t in trades(inputs).itertuples():
        if entry.at[t.entry, t.ticker]:
            entry_value.at[t.entry, t.ticker] = t.ret
        if exit_.at[t.exit, t.ticker]:
            exit_value.at[t.exit, t.ticker] = after.at[t.exit, t.ticker]
    volume = inputs.volume
    loud = volume > q["volume_multiple"] * volume.shift(1).rolling(q["volume_days"]).median()
    strength = rsi(inputs.close, q["rsi_days"])
    rows = (index >= pd.Timestamp(start)) & (index <= pd.Timestamp(end))
    out = {}
    for name, value, flag, high_is_good in (
            ("entry volume", entry_value, loud, True),
            ("entry RSI", entry_value, strength > q["rsi_entry_above"], True),
            ("exit volume", exit_value, loud, False),
            ("exit RSI", exit_value, strength < q["rsi_exit_below"], False)):
        v = value.loc[rows]
        eligible = v.notna()
        kept = eligible & flag.loc[rows]
        arr = v.to_numpy()
        got = controls.random_thinning(
            eligible, kept, lambda m: arr[m.to_numpy(bool)].mean(), draws=q["draws"], seed=seed)
        pct = got["percentile"] * 100.0
        line = q["pass_percentile"]
        out[name] = {"n": int(eligible.to_numpy().sum()), "n_flagged": int(kept.to_numpy().sum()),
                     "mean_flagged": got["filtered"],
                     "mean_rest": float(arr[(eligible & ~kept).to_numpy()].mean()),
                     "mean_random": got["random_mean"], "percentile": pct,
                     "passed": pct >= line if high_is_good else pct <= 100.0 - line}
    return out


def load(archive, start, end):
    """`Inputs` from the archive, reading nothing after `end`."""
    days = pd.DatetimeIndex(archive.trading_days(start=start, end=end))
    lists = blue_chip_lists(archive, days)
    stocks = sorted(set().union(*lists.values()))
    warm = str((pd.Timestamp(start) - pd.Timedelta(days=150)).date())
    bars = pd.concat([archive.bars(stocks, start=warm, end=end, columns=BAR_COLUMNS),
                      archive.fund_bars(list(ETFS) + [CASH], start=warm, end=end, columns=BAR_COLUMNS)],
                     ignore_index=True)
    return assemble(bars, lists)
