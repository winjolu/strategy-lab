"""A declared grid: named cells, one verdict, one deflation, a computed kill gate."""
import tempfile
import unittest

import numpy as np

from lab.engine import costs, pipeline, registry, report
from tests.engine_fixtures import TODAY, fresh_db, panel, write_registration
from tests.test_engine_pipeline import weights_for

EXTRA = '''ruleset = "v2"
decision_sizing = "equal_weight"
decision_execution = "next_open"
decision_slippage_pct = 0.10
decision_borrow_apr = 1.0
round_trip = false
slippage_sweep_pct = [0.0, 0.10, 0.25]
grid_cells = ["rule", "mirror"]
decision_grid_cell = "rule"
kill_slippage_pct = 0.0
kill_training_sharpe_below = 1.0'''


class Grid(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        write_registration(self.dir, extra=EXTRA)
        self.ret, self.bench = panel()
        self.db = fresh_db()

    def go(self, cell, seed=2, **overrides):
        args = dict(strategy_id="toy", weights_by_sizing=weights_for(self.ret, seed), returns=self.ret,
                    benchmark=self.bench, db=self.db, produced_by="analyst-a", effort="medium",
                    data_manifest="synthetic", binding_constraint="settled cash",
                    base_cost=costs.CostModel(0.1), registry_directory=self.dir, today=TODAY,
                    execution="next_open", grid_cell=cell)
        args.update(overrides)
        return pipeline.evaluate(**args)

    def both(self):
        evs = [self.go("rule"), self.go("mirror", seed=3)]
        pipeline.deflate_grid(evs, self.db)
        return evs

    def test_only_the_registered_cell_decides_and_every_run_names_its_cell(self):
        rule, mirror = self.both()
        self.assertEqual([r.decides for r in rule.results], [True, False])
        self.assertEqual([r.decides for r in mirror.results], [False, False])
        config = self.db.run(mirror.results[0].run_id)["config"]
        self.assertEqual((config["grid_cell"], config["decides"]), ("mirror", False))

    def test_an_unnamed_or_unregistered_cell_is_refused_before_it_is_recorded(self):
        for cell in (None, "other"):
            with self.assertRaises(pipeline.RegistrationMismatch):
                self.go(cell)
        self.assertEqual(self.db.trial_count(), 0)

    def test_a_cell_is_refused_where_no_grid_is_registered(self):
        write_registration(self.dir, extra=EXTRA.replace(
            'grid_cells = ["rule", "mirror"]\ndecision_grid_cell = "rule"\n', ""))
        with self.assertRaises(pipeline.RegistrationMismatch):
            self.go("rule")

    def test_every_cell_is_deflated_over_the_same_whole_grid(self):
        rule, mirror = self.both()
        seen = {(r.headline["deflated"]["trials"], r.headline["deflated"]["benchmark_sharpe_periodic"])
                for ev in (rule, mirror) for r in ev.results}
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen.pop()[0], 4)

    def test_a_grid_with_a_cell_left_out_cannot_be_deflated_or_reported(self):
        rule = self.go("rule")
        with self.assertRaises(pipeline.RegistrationMismatch):
            pipeline.deflate_grid([rule], self.db)
        with self.assertRaises(ValueError):
            report.render(rule)

    def test_the_kill_gate_is_the_training_sharpe_at_its_own_cost_cell(self):
        rule, mirror = self.both()
        r = rule.results[0]
        zero = next(row for row in r.sweep if row["slippage_pct"] == 0.0 and row["borrow_apr"] == 1.0)
        self.assertEqual(r.kill["sharpe"], zero["training_sharpe"])
        self.assertGreater(r.kill["sharpe"], r.training["sharpe"])
        self.assertEqual(r.kill["fired"], r.kill["sharpe"] < 1.0)
        self.assertIsNone(rule.results[1].kill)
        self.assertIsNone(mirror.results[0].kill)
        stored = self.db.figure(r.run_id, "training_active_sharpe|slip=0.0|borrow=1.0")
        self.assertAlmostEqual(stored["value"], r.kill["sharpe"])

    def test_the_gate_passes_a_strategy_above_the_floor(self):
        write_registration(self.dir, extra=EXTRA.replace("below = 1.0", "below = -99.0"))
        self.assertFalse(self.go("rule").results[0].kill["fired"])

    def test_an_undefined_sharpe_fires_the_gate(self):
        flat = weights_for(self.ret)
        flat = {k: v * 0.0 for k, v in flat.items()}
        write_registration(self.dir, extra=EXTRA.replace("decision_borrow_apr = 1.0\n", ""))
        ev = self.go("rule", weights_by_sizing=flat, benchmark=self.bench * 0.0)
        self.assertTrue(np.isnan(ev.results[0].kill["sharpe"]))
        self.assertTrue(ev.results[0].kill["fired"])

    def test_the_report_names_the_cell_and_the_gate(self):
        rule, mirror = self.both()
        self.assertIn("the one the verdict reads", report.render(rule))
        self.assertIn("Kill gate", report.render(rule))
        self.assertIn("a counted trial, not the verdict", report.render(mirror))
        self.assertNotIn("Kill gate", report.render(mirror))


class GridRegistration(unittest.TestCase):
    def check(self, extra):
        d = tempfile.mkdtemp()
        write_registration(d, extra=extra)
        return registry.problems(registry.load("toy", d), today=TODAY)

    def test_a_complete_grid_and_gate_are_accepted(self):
        self.assertEqual(self.check(EXTRA), [])

    def test_a_malformed_grid_is_refused(self):
        for old, new in (('["rule", "mirror"]', '["rule"]'), ('["rule", "mirror"]', '["rule", "rule"]'),
                         ('decision_grid_cell = "rule"', 'decision_grid_cell = "x"'),
                         ('decision_grid_cell = "rule"\n', "")):
            self.assertTrue(self.check(EXTRA.replace(old, new)), new)

    def test_a_gate_nothing_computes_is_refused(self):
        for old, new in (("kill_slippage_pct = 0.0", "kill_slippage_pct = 0.03"),
                         ("kill_slippage_pct = 0.0\n", ""),
                         ("\nkill_training_sharpe_below = 1.0", ""),
                         ("below = 1.0", 'below = "1"')):
            self.assertTrue(self.check(EXTRA.replace(old, new)), new)


if __name__ == "__main__":
    unittest.main()
