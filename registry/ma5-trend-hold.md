+++
id = "ma5-trend-hold"
family = "equity-short-trend"
provenance = "own_observation"
source = "My own chart observation, drafted 2026-12-18 in docs/drafts/ma5-trend-hold.md before any return of the rule was computed on any instrument."
account = "individual-margin"
enabling_step = "None for the backtest. Paper trading needs a live daily feed for the whole universe, since the archive's full universe ends 2026-11-13."
stage = 1

[registration]
registered_on = "2026-12-18"
hypothesis = "Holding an index ETF, a sector or industry ETF or a blue chip only while its price closes above a rising 5-day average earns more, for the risk taken against the benchmark, than holding the same instruments all the time."
economic_reason = "Short-term continuation: news is absorbed over several days and buyers follow a move, so strength over five days carries on for a few more, and leaving on the first close below the average avoids the larger part of a decline. The opposing reason, which I think is stronger in large liquid names: over one to five days prices reverse, because the last move was partly pressure from traders who needed to trade, and that pressure fades."
prediction = "Written before any look, for the training window. The rule's active Sharpe against holding the same universe, before costs, is about -1.0, inside -2.0 to -0.2, so the kill gate fires. It is invested 45% to 60% of the time, makes 20 to 30 round trips a year per slot, and at 0.05% per side gives up 2% to 3.5% a year to costs. Its maximum drawdown is smaller than holding. Against the same universe held at the rule's own average exposure, before costs, it earns between -4% and +1% a year, centre -1.5%. Before costs the mirror arm has a higher active Sharpe than the rule. Weekly trades under a third as often as daily. The buffer arm trades less than the rule. None of the four volume and RSI questions passes."
universe = "SPY, QQQ, IWM, DIA; the 11 sector SPDRs (XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC); SMH, XBI, KRE, XOP, ITB, IYT, GDX, IBB, XRT, each from its listing; and the 50 largest S&P 500 members by market cap, chosen on the last trading day of each month from membership and market cap on that day and used from the next open. Daily market cap starts 2016-01-04, so the record starts at the first month-end after it, 2016-01-29."
horizon = "Decided at each close and traded at the next open. Trades last about four trading days."
benchmark = "HOLD_SAME_UNIVERSE"
parameters = { ma_bars = 5, blue_chips = 50, vol_lookback_days = 63, buffer_atr = 0.25, atr_days = 14 }
sizing_rules = ["equal_slot", "inverse_vol"]
slippage_sweep_pct = [0.0, 0.02, 0.05, 0.10, 0.25]
holdout_start = "2025-10-01"
kill_criteria = "Stage 1 reads the training window only (2022-10-03 to 2025-09-30), the `rule` cell, equal_slot sizing, next_open execution. Killed if its active Sharpe against HOLD_SAME_UNIVERSE at 0.0% per side is below 1.0, since no cost saving could then lift it to the floor. Another cell scoring better does not rescue it: it becomes a candidate only under its own registration, with this grid counted as trials."
kill_slippage_pct = 0.0
kill_training_sharpe_below = 1.0
grid_cells = ["rule", "weekly", "mirror", "buffer"]
decision_grid_cell = "rule"
ruleset = "v2"
decision_sizing = "equal_slot"
decision_execution = "next_open"
decision_slippage_pct = 0.05
round_trip = false
current_regime_rule = "Rule set v2's training window."
current_regime_start = "2022-10-03"
data_derived_burden = ""

[registration.questions]
draws = 1000
pass_percentile = 98.75
volume_multiple = 1.5
volume_days = 20
rsi_days = 14
rsi_entry_above = 60
rsi_exit_below = 40
exit_horizon_days = 5
+++

# ma5-trend-hold

## Stage 0 — definition

**Prices.** Signals and returns use prices adjusted for splits and dividends, so
an ex-dividend drop is not read as a close below the average. MA5 is the mean of
the last five closes, today's included.

**Entry.** At a close above MA5 while MA5 is above its value one bar earlier.
Moving the window one bar adds today's close and drops the one from five bars
back, so "rising" is exactly "today's close is above the close five bars ago".

**Exit.** At a close below MA5. A falling average alone is not an exit. Between
the two signals the position does not change.

**Execution.** The close that gives the signal is known only once trading ends,
so every trade fills at the next open. Returns run open to open.

**Universe changes.** A stock leaving the 50 is sold at the next open. One that
joins while its signal is already long is bought then, because the state belongs
to the instrument and not to the date it entered the list.

**Sizing.** Every eligible instrument has a slot whether or not it is held.
`equal_slot`, the decision rule, gives each 1/N. `inverse_vol` sizes slots by the
inverse of 63-day volatility, across all eligible names, held or not. Money in
idle slots sits in BIL. BIL trades are charged the same slippage as the rest,
which overstates their cost. Slots are restored daily; that trading is charged.

**Benchmark.** Every eligible instrument held in its equal slot all the time, on
the same open-to-open basis, the same lag and no cost charged.

**The grid.** `rule` is the verdict. `weekly` is the same rule on weekly closes,
decided on the last trading day of the week. `mirror` buys a close below a
falling MA5 and sells the first close above MA5. `buffer` leaves only on a close
more than 0.25 of the 14-day average true range below MA5.

## Volume and RSI

Four comparisons, on the `rule` cell's trades inside the training window, with
the thresholds in the registration. RSI is Wilder's over 14 days. The volume
median is over the 20 days before the signal day.

| question | group tested | measured by | passes when |
|---|---|---|---|
| entry volume | signal-day volume above 1.5 times the median | the trade's return | percentile at or above 98.75 |
| entry RSI | RSI above 60 | the trade's return | at or above 98.75 |
| exit volume | breakdown-day volume above 1.5 times the median | the five-day return after the sale | at or below 1.25 |
| exit RSI | RSI below 40 | the five-day return after the sale | at or below 1.25 |

The percentile places the group among 1,000 random groups that keep the same
number of signals on every date, so a filter gets no credit for picking good
days, only for picking better names on the same day. The line is 5% divided by
four questions. A pass justifies one registered variant. It does not change this
verdict.

## Flags

The ETF and stock sleeves on their own; the rule against the same universe held
at the rule's average exposure with the rest in BIL; trades per slot per year,
holding period, share of trades that gain; maximum drawdown beside holding.

## Binding constraint

Orders at the open in up to 74 names. An account-sized equal slot is a few
hundred dollars, so whole-share rounding matters for high-priced stocks and
needs fractional orders. It is not modelled.

## Stage results

### Stage 1, 2026-12-18: killed

Training window, 751 days, equal slots. The holdout was not read. Eight trials,
all recorded. Figures are a year and before costs unless marked.

| cell | invested | return | holding the universe | active Sharpe | active Sharpe at 0.05% a side | against the same exposure |
|---|---|---|---|---|---|---|
| **rule** | 47% | 8.2% | 21.8% | **-1.10** | -1.45 | -4.5% |
| weekly | 51% | 11.3% | 21.8% | -0.86 | -0.94 | -2.1% |
| mirror | 36% | 16.1% | 21.8% | -0.63 | -1.10 | +5.3% |
| buffer | 54% | 9.0% | 21.8% | -1.10 | -1.40 | -4.8% |

The kill gate reads -1.10 against a floor of 1.0 and fired. No cell reaches the
floor before costs. Being invested less than half the time explains part of the
gap to holding; the last column removes that, and the rule still lost 4.5% a
year, so its timing was worse than none. It lost in both sleeves: -7.1% in ETFs
and -3.3% in stocks on the same measure.

**Volume and RSI.** None of the four questions passed.

| question | signals | flagged | mean if flagged | mean if not | percentile |
|---|---|---|---|---|---|
| entry volume | 5,977 | 757 | +0.102% | +0.229% | 80.4 |
| entry RSI | 5,977 | 2,007 | +0.174% | +0.233% | 77.1 |
| exit volume | 5,920 | 842 | +0.518% | +0.488% | 20.7 |
| exit RSI | 5,920 | 504 | +0.741% | +0.469% | 49.3 |

After an exit the instrument rose about 0.5% over the next five days on average,
flagged or not: the sale tended to come just before a recovery.

**Prediction, scored.** Held: the active Sharpe (-1.10, predicted -2.0 to -0.2),
time invested (47%), round trips (26.9 a year per slot), the smaller drawdown
(-7.1% against -18.7%), the mirror above the rule, weekly under a third as many
trades (5.7 against 26.9), the buffer trading less, and all four questions
failing. Missed: the loss against the same exposure was -4.5%, just outside the
-4% to +1% predicted. Missed: costs at 0.05% a side were 4.5% a year against a
predicted 2% to 3.5%, because the prediction left out the trades in and out of
BIL, which the registration charges at the full rate.

**Checks.** A separate calculation of the ETF sleeve, written with plain loops
over raw rows and none of this lab's strategy or engine code, gave the same
returns and Sharpes for the rule, the mirror and holding. No open lay outside
its day's range. Four stocks that stopped trading while eligible (RAI, CELG,
AGN, WBA) were sold at their last close, a treatment fixed in code before the
run.

**What the mirror does and does not say.** Buying weakness beat the same
exposure by 5.3% a year before costs and trading took about 4.3% of it. It still
trailed holding. It is one cell of a grid, read in three rising years, and it is
not evidence for a strategy. It does bear on `ibs-etf`, which tests the same
idea under its own registration and has to count this grid among its trials.

## Variants

Every variant is a trial for deflation. One change at a time, the economic
reason written before the run.

| n | change | economic reason | run id | t before | t after | trials so far |
|---|--------|-----------------|--------|----------|---------|---------------|

## Verdicts

| date | verdict | run id | basis |
|------|---------|--------|-------|
| 2026-12-18 | Killed at Stage 1. No rescue: the score before costs is below the floor. | `49021db93b554d119f27e271bb930873` | Training active Sharpe -1.10 at 0.0% per side, floor 1.0. |
