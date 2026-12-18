# ma5-trend-hold: draft, not registered

Drafted 2026-12-18 from my own chart observation. No return of this rule has
been computed on any instrument. It is registered by moving it to `registry/`
under rule set v2, and nothing runs before that commit.

## The idea as first stated

Buy when a candle closes above a rising 5-bar moving average (MA5). Hold, and
sell when a candle closes below MA5. High volume and RSI may strengthen either
signal. Instruments: index ETFs, sector and industry ETFs, and blue chips.

## Two facts that follow from the arithmetic

- **"MA5 is rising" is the same statement as "today's close is above the close
  five bars ago".** Moving the window one bar adds today's close and drops the
  one from five bars back. So the entry is 5-bar momentum plus a close above the
  recent average, and nothing more.
- **On a pure random walk the rule still trades about 27 round trips a year per
  instrument, is in the market about 41% of the time and holds about 4 bars**
  (simulated, 400 years of random daily bars). At 0.05% a side that is about
  2.7% a year of cost on the money assigned to the slot, before any edge.

## The opposing hypothesis

Over one to five days, index and large-stock prices may tend to reverse rather
than continue. `xs-mr-khandani-lo` found a one-day reversal effect in S&P 500
members before costs, and `ibs-etf`, queued, buys weak closes on the same ETFs.
If reversal dominates, this rule buys strength just before it fades and sells
weakness just before it recovers. The mirror rule therefore runs beside it as a
declared arm.

## Proposed design

- **Verdict book.** Daily bars. Signal at the close, filled at the next open,
  because the close that triggers the signal is not known until trading ends.
- **Universe.** Index ETFs SPY, QQQ, IWM, DIA; the 11 sector SPDRs; industry ETFs
  SMH, XBI, KRE, XOP, ITB, IYT, GDX, IBB, XRT; and the 50 largest S&P 500 members
  by market cap, reset monthly as of that date. Choosing today's blue chips
  would be hindsight. Each ETF enters when it lists. Market cap starts
  2016-01-04, so the stock sleeve's history does too.
- **Sleeves.** ETFs and stocks are reported separately. The verdict reads the
  two combined.
- **Sizing.** `equal_slot`, the decision rule: every instrument has a fixed equal
  slot, and an idle slot sits in BIL. `inverse_vol` is the second.
- **Benchmark.** Buying and holding the same universe in the same slots. A
  flag compares it with that universe held at the rule's average exposure,
  which separates timing skill from simply owning less.
- **Costs.** Swept from 0 to 0.25% a side; decided at 0.05%.
- **Windows.** Training 2022-10-03 to 2025-09-30. Holdout 2025-10-01 to
  2026-11-13, where the archive's full universe ends: about 280 trading days,
  above the 252 required.

## Declared arms, each a counted trial

1. The rule as stated, daily. The verdict.
2. The same rule on weekly bars: fewer trades, so less cost and noise.
3. The mirror: buy a close below a falling MA5, sell the first close above MA5.
4. A buffer: exit only when the close is more than a quarter of the 14-day
   average true range below MA5, to cut whipsaws.

## Volume and RSI, tested as questions before they are used as filters

Four yes-or-no comparisons, fixed in advance, on the verdict book's trades:

| question | split |
|---|---|
| entry volume | the day's volume above 1.5 times its 20-day median, or not |
| entry RSI | 14-day RSI above 60, or not |
| exit volume | the breakdown day's volume above 1.5 times its median, or not |
| exit RSI | 14-day RSI below 40, or not |

Entry comparisons read the trade's return; exit comparisons read the five days
after the exit. Any filter keeps fewer trades and can look better by luck, so
each is measured against random subsets of the same size
(`lab.engine.controls.random_thinning`). RSI is built from the same closes as
the signal and may add little. A filter that earns its place becomes one
registered variant, never a search over thresholds.

## Not testable now

Intraday bars. The broker's feed refuses minute and hourly history older than
180 days (measured 2026-12-18), against the three years of training the rules
need. A pass on daily bars says nothing about 5-minute bars.

## Prediction, to be finalised at registration

Killed at Stage 1: the active Sharpe against holding the same universe is below
1.0 before costs, with smaller drawdowns than holding. The mirror arm does
better than the rule on ETFs. Neither volume nor RSI beats random thinning.
Numeric ranges with tolerances go in at registration.

## Sequence

1. Register. 2. Build and break the guards. 3. Stage 1 on training only.
4. If it passes, one holdout read. 5. Paper trading. A strategy that fails may
run only as a shadow log labelled "not evidence", and takes no paper slot.
