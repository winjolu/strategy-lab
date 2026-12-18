"""`ma5-trend-hold`: the rule by hand, no look-ahead, sizing, and the questions."""
import unittest

import numpy as np
import pandas as pd

from lab.engine import backtest, costs
from lab.engine.registry import load as load_registration
from lab.strategies import ma5_trend_hold as strat

DAYS = pd.bdate_range("2024-01-01", periods=260)


def frame(values, name="A", start="2024-01-01"):
    return pd.DataFrame({name: np.asarray(values, float)}, pd.bdate_range(start, periods=len(values)))


def bars(seed=1, names=("A", "B", "C", "SPY", "BIL"), days=DAYS):
    rng = np.random.default_rng(seed)
    out = []
    for name in names:
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.0001 if name == "BIL" else 0.015, len(days))))
        open_ = close * np.exp(rng.normal(0, 0.004, len(days)))
        out.append(pd.DataFrame({
            "ticker": name, "date": days, "open": open_, "close": close, "closeadj": close * 0.9,
            "high": np.maximum(open_, close) * 1.004, "low": np.minimum(open_, close) * 0.996,
            "volume": rng.lognormal(10, 0.5, len(days))}))
    return pd.concat(out, ignore_index=True)


LISTS = {DAYS[22]: ["A", "B"], DAYS[43]: ["B", "C"]}


def inputs(seed=1, **kw):
    return strat.assemble(bars(seed, **kw), LISTS)


class Signals(unittest.TestCase):
    def held(self, cell, values):
        c = frame(values)
        return strat.state(cell, c, c, c)["A"].astype(int).tolist()

    def test_the_rule_by_hand(self):
        # MA5 at 12 is 10.4 and 12 > 10: buy. 11 still beats 10.6. 10 is below 10.6: sell.
        self.assertEqual(self.held("rule", [10, 10, 10, 10, 10, 12, 11, 10, 10]),
                         [0, 0, 0, 0, 0, 1, 1, 0, 0])

    def test_a_close_above_a_falling_average_is_no_entry_but_keeps_a_position(self):
        # Row 5: 12 is above the mean (11.2) but below the close five bars back (20).
        self.assertEqual(self.held("rule", [20, 11, 11, 11, 11, 12]), [0] * 6)
        # Row 6: long, close above the mean but below five bars back: still held.
        values = [10, 14, 10, 10, 10, 13, 12]
        self.assertGreater(12, np.mean(values[-5:]))
        self.assertLess(12, values[1])
        self.assertEqual(self.held("rule", values)[-2:], [1, 1])

    def test_rising_is_the_average_above_its_previous_value(self):
        c = inputs().close
        ma = c.rolling(5).mean()
        pd.testing.assert_frame_equal((c > c.shift(5)).iloc[6:], (ma.diff() > 0).iloc[6:])

    def test_the_mirror_is_the_rule_on_the_reflected_price(self):
        c = inputs().close
        flipped = 500.0 - c
        for a, b in zip(strat.signals("mirror", c), strat.signals("rule", flipped)):
            pd.testing.assert_frame_equal(a, b)

    def test_the_buffer_tolerates_a_small_break_and_leaves_on_a_large_one(self):
        base = [100 + i for i in range(20)]
        ma = np.mean(base[-4:] + [116.9])
        for last, kept in ((116.9, True), (110.0, False)):
            c = frame(base + [last])
            high, low = c + 2, c - 2
            self.assertLess(last, ma if last == 116.9 else 200)
            self.assertFalse(strat.state("rule", c, high, low)["A"].iloc[-1])
            self.assertEqual(bool(strat.state("buffer", c, high, low)["A"].iloc[-1]), kept)

    def test_weekly_changes_only_at_a_completed_week(self):
        i = inputs()
        held = strat.state("weekly", i.close, i.high, i.low)
        changed = held.index[(held != held.shift(1, fill_value=False)).any(axis=1)]
        self.assertGreater(len(changed), 5)
        self.assertTrue(set(changed) <= set(strat.period_ends(i.close.index, "W-FRI")))

    def test_the_last_date_never_counts_as_a_period_end(self):
        wed = pd.bdate_range("2024-01-01", "2024-01-10")
        self.assertEqual(list(strat.period_ends(wed, "W-FRI")), [pd.Timestamp("2024-01-05")])


class NoLookAhead(unittest.TestCase):
    def test_no_weight_changes_when_the_future_is_removed(self):
        full, cut = bars(), DAYS[180]
        short = strat.assemble(full[full["date"] <= cut], LISTS)
        whole = strat.assemble(full, LISTS)
        for cell in strat.CELLS:
            for rule in ("equal_slot", "inverse_vol"):
                a = strat.weights(whole, cell, rule)
                b = strat.weights(short, cell, rule)
                # The last date of the short panel cannot be known to end a week.
                rows = b.index[:-1]
                pd.testing.assert_frame_equal(a.loc[rows], b.loc[rows], check_freq=False)

    def test_a_jump_at_the_signal_close_is_not_earned(self):
        # Flat, then one close up 20%: the rule buys at the next open, after the jump.
        b = bars()
        flat = b["ticker"] == "A"
        b.loc[flat, ["open", "high", "low", "close", "closeadj"]] = 100.0
        late = flat & (b["date"] >= DAYS[35])
        b.loc[late, ["open", "high", "low", "close", "closeadj"]] = 120.0
        b.loc[flat & (b["date"] == DAYS[35]), "open"] = 100.0
        i = strat.assemble(b, {DAYS[22]: ["A"]}, etfs=())
        net = backtest.run(strat.weights(i, "rule", "equal_slot")[["A"]], i.returns, costs.CostModel(0.0)).gross
        self.assertAlmostEqual(net.abs().max(), 0.0)


class Universe(unittest.TestCase):
    def test_a_stock_is_in_from_its_month_end_to_the_next(self):
        u = inputs().universe
        self.assertFalse(u.loc[:DAYS[21]].any().any())
        self.assertTrue(u.loc[DAYS[22]:DAYS[42], "A"].all())
        self.assertFalse(u.loc[DAYS[43]:, "A"].any())
        self.assertTrue(u.loc[DAYS[43]:, "C"].all())
        self.assertFalse(u.loc[:DAYS[42], "C"].any())
        self.assertTrue(u.loc[DAYS[22]:, "SPY"].all())

    def test_largest_takes_members_only_and_refuses_a_thin_list(self):
        caps = pd.Series({"X": 9.0, "A": 3.0, "B": 5.0, "C": np.nan, "D": 4.0})
        self.assertEqual(strat.largest(["A", "B", "C", "D"], caps, 2), ["B", "D"])
        with self.assertRaises(ValueError):
            strat.largest(["A", "C"], caps, 2)

    def test_a_name_that_stops_trading_is_sold_at_its_last_close(self):
        b = bars()
        last = DAYS[60]
        b = b[~((b["ticker"] == "B") & (b["date"] > last))]
        i = strat.assemble(b, LISTS)
        self.assertEqual(i.closed_out, [("B", last)])
        self.assertAlmostEqual(i.returns.at[last, "B"], i.close.at[last, "B"] / i.open.at[last, "B"] - 1)
        self.assertEqual(i.returns.at[DAYS[61], "B"], 0.0)
        self.assertFalse(i.universe.loc[DAYS[61]:, "B"].any())
        strat.hold(i)          # holds B throughout, and must not raise

    def test_a_gap_in_the_middle_is_still_refused(self):
        b = bars()
        b = b[~((b["ticker"] == "B") & (b["date"] == DAYS[60]))]
        with self.assertRaises(backtest.MissingReturn):
            strat.hold(strat.assemble(b, LISTS))


class Sizing(unittest.TestCase):
    def test_a_slot_does_not_grow_when_others_are_idle(self):
        i = inputs()
        w = strat.weights(i, "rule", "equal_slot")
        n = i.universe.sum(axis=1).loc[w.index]
        stocks = w.drop(columns="BIL")
        self.assertTrue(((stocks.sub(1 / n, axis=0).abs() < 1e-12) | (stocks == 0)).all().all())
        self.assertTrue(np.allclose(w.sum(axis=1), 1.0))
        self.assertGreater(w["BIL"].max(), 0.5)

    def test_inverse_vol_slots_count_names_not_held(self):
        u = pd.DataFrame(True, DAYS[:1], ["A", "B"])
        vol = pd.DataFrame([[0.01, 0.03]], DAYS[:1], ["A", "B"])
        self.assertTrue(np.allclose(strat.slots(u, "inverse_vol", vol), [[0.75, 0.25]]))

    def test_the_benchmark_is_the_equal_slot_mean_one_day_later(self):
        i = inputs()
        got = strat.hold(i)
        day = DAYS[100]
        names = i.universe.columns[i.universe.loc[DAYS[99]]]
        self.assertAlmostEqual(got[day], i.returns.loc[day, names].mean())


class TradesAndQuestions(unittest.TestCase):
    Q = dict(draws=200, pass_percentile=98.75, volume_multiple=1.5, volume_days=20, rsi_days=14,
             rsi_entry_above=60, rsi_exit_below=40, exit_horizon_days=5)

    def test_trades_compound_to_the_book(self):
        i = inputs()
        one = i.universe.copy()
        one.loc[:, [c for c in one.columns if c != "SPY"]] = False
        w = strat.weights(i, "rule", "equal_slot", one)[["SPY"]]
        gross = backtest.run(w, i.returns, costs.CostModel(0.0)).gross
        t = strat.trades(i)
        t = t[t["ticker"] == "SPY"]
        still_open = w["SPY"].iloc[-1] > 0
        book = gross if not still_open else gross.loc[:t["exit"].max()]
        self.assertGreater(len(t), 10)
        self.assertAlmostEqual(np.prod(1 + t["ret"]), np.prod(1 + book), places=10)

    def test_rsi_is_fifty_balanced_and_a_hundred_when_only_rising(self):
        self.assertAlmostEqual(strat.rsi(frame(range(1, 40)), 14)["A"].iloc[-1], 100.0)
        saw = frame([100 + (i % 2) for i in range(400)])
        self.assertAlmostEqual(strat.rsi(saw, 14)["A"].iloc[-2:].mean(), 50.0, places=0)

    def big(self):
        names = [f"S{k}" for k in range(30)] + ["BIL"]
        b = bars(seed=5, names=names)
        return strat.assemble(b, {DAYS[22]: names[:-1]}, etfs=())

    def test_planted_volume_information_is_found_and_noise_is_not(self):
        i = self.big()
        noise = strat.questions(i, self.Q, DAYS[30], DAYS[-10])
        self.assertFalse(any(v["passed"] for v in noise.values()))
        t = strat.trades(i)
        quiet = pd.DataFrame(100.0, i.volume.index, i.volume.columns)
        for row in t[t["ret"] > 0.01].itertuples():
            quiet.at[row.entry, row.ticker] = 1000.0
        i.volume = quiet
        found = strat.questions(i, self.Q, DAYS[30], DAYS[-10])["entry volume"]
        self.assertTrue(found["passed"])
        self.assertGreater(found["mean_flagged"], found["mean_rest"])

    def test_an_exit_passes_when_price_falls_after_it(self):
        i = self.big()
        after = i.open.shift(-6) / i.open.shift(-1) - 1.0
        quiet = pd.DataFrame(100.0, i.volume.index, i.volume.columns)
        i.volume = quiet.mask(after < -0.01, 1000.0)
        found = strat.questions(i, dict(self.Q, volume_multiple=1.5), DAYS[30], DAYS[-10])["exit volume"]
        self.assertTrue(found["passed"])
        self.assertLess(found["mean_flagged"], found["mean_rest"])

    def test_signals_outside_the_window_are_not_counted(self):
        i = self.big()
        whole = strat.questions(i, self.Q, DAYS[30], DAYS[-10])["entry volume"]["n"]
        half = strat.questions(i, self.Q, DAYS[130], DAYS[-10])["entry volume"]["n"]
        t = strat.trades(i)
        self.assertLess(half, whole)
        self.assertEqual(half, int(t["entry"].between(DAYS[130], DAYS[-10]).sum()))


class MatchesTheRegistration(unittest.TestCase):
    def test_the_numbers_in_the_code_are_the_registered_ones(self):
        reg = load_registration("ma5-trend-hold")["registration"]
        self.assertEqual(reg["parameters"], {
            "ma_bars": strat.MA_BARS, "blue_chips": strat.BLUE_CHIPS,
            "vol_lookback_days": strat.VOL_LOOKBACK_DAYS, "buffer_atr": strat.BUFFER_ATR,
            "atr_days": strat.ATR_DAYS})
        self.assertEqual(tuple(reg["grid_cells"]), strat.CELLS)
        self.assertEqual(reg["benchmark"], strat.BENCHMARK)
        for etf in strat.ETFS:
            self.assertIn(etf, reg["universe"])


if __name__ == "__main__":
    unittest.main()
