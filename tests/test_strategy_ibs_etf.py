"""`ibs-etf`: the signal by hand, no look-ahead, sizing, benchmark and the 3:55 check."""
import unittest

import numpy as np
import pandas as pd

from lab.engine import backtest, costs
from lab.engine.registry import load as load_registration
from lab.strategies import ibs_etf as strat

DAYS = pd.bdate_range("2023-01-02", periods=400)


def bars(seed=1, names=("SPY", "XLK", "XLU", "BIL"), days=DAYS):
    rng = np.random.default_rng(seed)
    out = []
    for name in names:
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, len(days))))
        open_ = close * np.exp(rng.normal(0, 0.004, len(days)))
        high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, len(days)))
        low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, len(days)))
        out.append(pd.DataFrame({"ticker": name, "date": days, "open": open_, "high": high, "low": low,
                                 "close": close, "closeadj": close * 0.8, "volume": 1e6}))
    return pd.concat(out, ignore_index=True)


class Signal(unittest.TestCase):
    def test_ibs_by_hand(self):
        h, l, c = (pd.DataFrame({"A": v}) for v in ([10.0, 10, 10, 10], [0.0, 0, 0, 10], [1.0, 2, 1.99, 10]))
        got = strat.ibs(h, l, c)["A"]
        self.assertEqual(got.iloc[:3].tolist(), [0.1, 0.2, 0.199])
        self.assertTrue(np.isnan(got.iloc[3]))
        self.assertEqual(strat.signal(h, l, c)["A"].tolist(), [True, False, True, False])

    def test_a_bar_with_its_high_below_its_low_has_no_ibs(self):
        h, l, c = (pd.DataFrame({"A": [v]}) for v in (9.0, 10.0, 9.95))
        self.assertTrue(np.isnan(strat.ibs(h, l, c)["A"].iloc[0]))
        self.assertFalse(strat.signal(h, l, c)["A"].iloc[0])

    def test_eligible_from_the_fifth_bar(self):
        c = pd.DataFrame({"A": [np.nan, np.nan, 1, 1, 1, 1, 1, np.nan, 1]})
        self.assertEqual(strat.eligible(c)["A"].tolist(),
                         [False, False, False, False, False, False, True, False, True])

    def test_a_signal_earns_the_next_close_not_its_own(self):
        i = strat.assemble(bars())
        r = i.returns["close_to_close"]
        perfect = (r > 0).astype(float).shift(-1).fillna(0.0)        # knows tomorrow
        same_day = (r > 0).astype(float)                              # knows today
        w_same = same_day.div(same_day.shape[1])
        self.assertLess(abs(backtest.run(w_same, r, costs.CostModel(0.0)).gross.mean()), 0.002)
        w_cheat = perfect.div(perfect.shape[1])
        self.assertGreater(backtest.run(w_cheat, r, costs.CostModel(0.0)).gross.mean(), 0.003)

    def test_no_weight_or_benchmark_changes_when_the_future_is_removed(self):
        full = bars()
        cut = DAYS[300]
        a, b = strat.assemble(full), strat.assemble(full[full["date"] <= cut])
        for rule in ("equal_slot", "signal_equal"):
            wa = strat.weights(a.signal(), a.eligible(), rule)
            wb = strat.weights(b.signal(), b.eligible(), rule)
            pd.testing.assert_frame_equal(wa.loc[:cut], wb, check_freq=False)
        ea = strat.benchmark_weights(a.eligible(), strat.weights(a.signal(), a.eligible(), "equal_slot"))
        eb = strat.benchmark_weights(b.eligible(), strat.weights(b.signal(), b.eligible(), "equal_slot"))
        pd.testing.assert_frame_equal(ea.loc[:cut], eb, check_freq=False)


class Sizing(unittest.TestCase):
    def setUp(self):
        self.sig = pd.DataFrame({"A": [True, True, False], "B": [False, True, False], "C": [False] * 3})
        self.elig = pd.DataFrame(True, self.sig.index, self.sig.columns)

    def test_equal_slot_holds_a_third_of_the_book_per_signal(self):
        w = strat.weights(self.sig, self.elig, "equal_slot")
        np.testing.assert_allclose(w.sum(axis=1), [1 / 3, 2 / 3, 0.0])
        self.assertAlmostEqual(w.at[0, "A"], 1 / 3)

    def test_signal_equal_puts_the_whole_book_in_what_signals(self):
        w = strat.weights(self.sig, self.elig, "signal_equal")
        self.assertEqual(w.sum(axis=1).tolist(), [1.0, 1.0, 0.0])
        self.assertEqual(w.loc[1].tolist(), [0.5, 0.5, 0.0])

    def test_an_ineligible_etf_neither_trades_nor_takes_a_slot(self):
        elig = self.elig.copy()
        elig["C"] = False
        sig = self.sig.copy()
        sig["C"] = True
        for rule in ("equal_slot", "signal_equal"):
            self.assertEqual(strat.weights(sig, elig, rule)["C"].abs().sum(), 0.0)
        self.assertAlmostEqual(strat.weights(sig, elig, "equal_slot").at[0, "A"], 0.5)

    def test_the_benchmark_gives_no_slot_to_an_ineligible_etf(self):
        idx = pd.RangeIndex(100)
        elig = pd.DataFrame({"A": True, "B": True, "C": False}, idx)
        w = pd.DataFrame({"A": 0.5, "B": 0.0, "C": 0.0}, idx)
        bw = strat.benchmark_weights(elig, w)
        self.assertEqual(bw["C"].abs().sum(), 0.0)
        self.assertAlmostEqual(bw.loc[80, "A"], 0.25)

    def test_the_benchmark_matches_past_exposure_and_holds_every_slot(self):
        idx = pd.RangeIndex(400)
        elig = pd.DataFrame(True, idx, ["A", "B"])
        w = pd.DataFrame({"A": np.r_[np.full(200, 0.5), np.zeros(200)], "B": 0.0}, idx)
        bw = strat.benchmark_weights(elig, w)
        self.assertEqual(bw.index[0], 62)
        self.assertAlmostEqual(bw.loc[150].sum(), 0.5)
        self.assertAlmostEqual(bw.loc[150, "A"], bw.loc[150, "B"])
        # rows 49 to 300: the 151 of them before row 200 held half the book
        self.assertAlmostEqual(bw.loc[300].sum(), 0.5 * 151 / 252)


class Preclose(unittest.TestCase):
    def bars(self):
        t = pd.date_range("2026-05-01 09:30", "2026-05-01 15:55", freq="5min")
        f = pd.DataFrame({"ticker": "SPY", "start": t, "high": 101.0, "low": 99.0, "close": 100.0})
        f.loc[f["start"] == "2026-05-01 10:00", "low"] = 90.0           # the day's low
        f.loc[f["start"] == "2026-05-01 15:50", "close"] = 91.0          # 3:55 price
        f.loc[f["start"] == "2026-05-01 15:55", ["close", "high"]] = [200.0, 200.0]   # after the cutoff
        return f

    def test_the_last_bar_counted_ends_at_the_cutoff(self):
        got = strat.preclose_ibs(self.bars()).iloc[0]["SPY"]
        self.assertAlmostEqual(got, (91 - 90) / (101 - 90))

    def test_disagreement_counts_misses_and_false_signals(self):
        idx = pd.to_datetime(["2026-05-01", "2026-05-04", "2026-05-05", "2026-05-06"])
        early = pd.DataFrame({"SPY": [0.1, 0.1, 0.5, np.nan]}, idx)
        final = pd.DataFrame({"SPY": [0.1, 0.3, 0.15, 0.1]}, idx)
        got = strat.disagreement(early, final)
        self.assertEqual((got["etf_days"], got["missed"], got["false"], got["signals_at_close"]), (3, 1, 1, 2))
        self.assertAlmostEqual(got["differ"], 2 / 3)


class MatchesTheRegistration(unittest.TestCase):
    def test_the_numbers_in_the_code_are_the_registered_ones(self):
        reg = load_registration("ibs-etf")["registration"]
        self.assertEqual(reg["parameters"], {"ibs_below": strat.IBS_BELOW,
                                             "exposure_lookback_days": strat.EXPOSURE_LOOKBACK_DAYS,
                                             "exposure_min_days": strat.EXPOSURE_MIN_DAYS})
        self.assertEqual(tuple(reg["grid_cells"]), strat.CELLS)
        self.assertEqual(reg["benchmark"], strat.BENCHMARK)
        for etf in strat.ETFS:
            self.assertIn(etf, reg["universe"])


if __name__ == "__main__":
    unittest.main()
