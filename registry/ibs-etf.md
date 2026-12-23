+++
id = "ibs-etf"
family = "equity-short-trend"
provenance = "literature"
source = "Pandey & Joshi (2023, arXiv 2306.12434, working paper, v1 only), Using Internal Bar Strength as a Key Indicator for Trading Country ETFs. Read 2026-12-23: 15 country ETFs, 2009-2019, close to close; its main result is a long-short of the lowest and highest IBS ETF each day. Its IBS-below-0.2 variant is the one tested here, and the paper reports it worse than the long-short in every case. Its best basket falls from a Sharpe of 3.73 to minus 0.25 when trades fill at the open instead of the close. Neither the instruments nor the rule tested here are the paper's."
account = "individual-margin"
enabling_step = "Confirm the broker accepts market-on-close orders for ETFs, entered before the close from a 3:55 p.m. reading of the day's range. The 3:55 check below measures how often that reading disagrees with the close."
stage = 1

[registration]
registered_on = "2026-12-23"
hypothesis = "An index or sector ETF that closes in the bottom fifth of its day's range, (close - low) / (high - low) below 0.2, earns more over the next close-to-close day than the same universe held at the same average exposure."
economic_reason = "Selling pressure late in the day, from funds rebalancing and from traders cutting positions, pushes the close below what the day's news justifies, and liquidity providers who absorb it are paid by a recovery overnight and the next day. The ma5-trend-hold grid saw the same direction: buying closes below a falling 5-day average beat the same exposure by 5.3% a year over 2022-2025, before costs."
prediction = "Written before any look. The paper's threshold variant on single country ETFs gave Sharpes from minus 0.45 to 2.17; halved, and on different instruments, I expect little. On the training window, close to close, equal slots, before costs: active Sharpe against HOLD_AT_EXPOSURE between minus 0.3 and 1.0, centre 0.4, so the kill gate fires. Invested 15% to 30% of the time per slot. About 35 to 55 round trips a year per slot. At 0.02% a side, costs take 1% to 3% a year of the book. The open-to-open cell scores below the close-to-close cell. The IBS reading at 3:55 p.m. disagrees with the close on 5% to 15% of ETF-days."
universe = "SPY, QQQ, IWM, DIA and the 11 sector SPDRs (XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC), each from its fifth day of trading. Fixed list; no selection by date."
horizon = "Decided at the close and traded at that close. Held to the next close, and held on while the signal repeats."
benchmark = "HOLD_AT_EXPOSURE"
parameters = { ibs_below = 0.2, exposure_lookback_days = 252, exposure_min_days = 63 }
sizing_rules = ["equal_slot", "signal_equal"]
slippage_sweep_pct = [0.0, 0.01, 0.02, 0.05, 0.10, 0.25]
holdout_start = "2025-10-01"
kill_criteria = "Stage 1 reads the training window only (2022-10-03 to 2025-09-30), the close_to_close cell, equal_slot sizing. Killed if its active Sharpe against HOLD_AT_EXPOSURE at 0.0% per side is below 1.0. The open_to_open cell is a counted trial and decides nothing."
kill_slippage_pct = 0.0
kill_training_sharpe_below = 1.0
grid_cells = ["close_to_close", "open_to_open"]
decision_grid_cell = "close_to_close"
ruleset = "v2"
decision_sizing = "equal_slot"
decision_execution = "close_to_close"
decision_slippage_pct = 0.02
round_trip = false
current_regime_rule = "Rule set v2's training window."
current_regime_start = "2022-10-03"
data_derived_burden = ""
+++

# ibs-etf

## Stage 0 — definition

**Signal.** IBS = (close − low) / (high − low) from the day's own raw bar; all
three prices share one adjustment, so dividend adjustment does not change it. A
day whose high equals its low has no IBS and no signal. Long when IBS is below
0.2. The position is held to the next close; if that close signals again, it is
held on, and nothing is traded.

**Execution.** `close_to_close`, the verdict: bought at the signalling close and
sold at a later close. In practice the order is entered at about 3:55 p.m. from
the range so far, which is why the 3:55 check exists. `open_to_open`: the same
signal, bought at the next open and sold at the open after the exit signal. The
paper reports its result vanishing under this execution.

**Sizing.** `equal_slot`, the decision rule: each eligible ETF has a slot of
1/N, held only on a signal. `signal_equal`: the whole book split equally among
the ETFs that signal, and nothing held when none does. Idle money earns nothing
in the strategy and in the benchmark alike, so cash makes no difference to the
active return and costs no trades.

**Benchmark: HOLD_AT_EXPOSURE.** Every eligible ETF in an equal slot, scaled
each day to the share of the book the `equal_slot` strategy held, on average,
over the 252 days through that close (from 63 days, before 252 exist). It uses
past signals only. Holding the universe outright would judge a strategy that
is invested a fifth of the time mostly on how much it holds. That comparison is
a flag, as is BIL.

**Costs.** Slippage swept from 0 to 0.25% a side; the decision cell is 0.02%,
the closing auction in the most liquid ETFs at an account-sized order.

**Family.** Shared with `ma5-trend-hold`, whose mirror arm pointed here, so its
eight trials count against this one.

## Flags

- The 3:55 check: for 2026-04-07 to 2026-11-13, the only span with five-minute
  bars, how often IBS from the range and price at 3:55 p.m. falls on the other
  side of 0.2 from IBS at the close. Read from Schwab's five-minute bars; it
  compares signals and reads no return.
- The strategy against holding the universe outright, and against BIL.
- The whole history before training, as context.

## Binding constraint

Execution at the close from a 3:55 p.m. reading. A missed or false signal costs
the edge of that day; a market-on-close order needs to be accepted for every
ETF in the universe.

## Stage results

### Stage 1, 2026-12-23: killed

Training window, 751 days, equal slots, close to close. The holdout was not
read. Twelve trials in the family, all recorded.

| | before costs | at 0.02% a side, the decision cell |
|---|---|---|
| active Sharpe, training | **0.88** | 0.60 |
| active return, whole history 1999-2025 | 5.63% a year, t = 4.33 | 3.98% a year, t = 3.08 |

The kill gate reads 0.88 against a floor of 1.0 and fired. A rescue needs the
score before costs at the floor, so none is available. Over the whole history
the effect is strong and has survived costs at the decision cell; over the three
training years it is weaker, and the gate reads the training years.

The cost break-even is 0.068% a side for an active t of zero and 0.037% for a
t of 2, on the whole history. The `open_to_open` cell scored 0.66 before
costs, against 0.88 for close to close. `signal_equal` scored 1.02 before costs
and 0.59 at 0.02%; it is a sizing flag and decides nothing, and choosing it now
would be choosing after the look.

**Flags.** Invested 20% of the book on average, with 39.2 entries a year per
slot and turnover of 83 times the book a year. Over training, before costs, the
strategy earned 9.05% a year, the same ETFs at its exposure 4.10%, held outright
19.32%, and BIL 4.64%.

**The 3:55 check.** On 2,297 ETF-days from 2026-04-07 to 2026-11-13 the signal
at 3:55 p.m. differed from the signal at the close on 6.5%: 68 of 490 closing
signals were not showing at 3:55, and 82 signals showing at 3:55 were gone by
the close. By ETF it ran from 2.6% (QQQ) to 9.0% (SPY, XLU, XLY). The five-minute
bars through 4:00 p.m. differ from the official close on 1.5%, which bounds what
the bar data itself adds. The first run printed this check over no days,
because the runner handed it the training-window bars; the corrected figure was
computed by the fixed runner and changed nothing else.

**Prediction, scored.** Every clause held: the active Sharpe before costs (0.88,
predicted -0.3 to 1.0), the gate firing, time invested (20%, predicted 15% to
30%), entries (39.2 a year per slot, predicted 35 to 55), cost at 0.02% (1.65% a
year, predicted 1% to 3%), the open-to-open cell below close to close, and the
3:55 disagreement (6.5%, predicted 5% to 15%).

## Variants

| n | change | economic reason | run id | t before | t after | trials so far |
|---|--------|-----------------|--------|----------|---------|---------------|

## Verdicts

| date | verdict | run id | basis |
|------|---------|--------|-------|
| 2026-12-23 | Killed at Stage 1. No rescue: the score before costs is below the floor. | `cadfe425d49246e4b2e0567ddee3782b` | Training active Sharpe 0.88 at 0.0% per side, floor 1.0. |
