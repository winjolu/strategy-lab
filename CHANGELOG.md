# Changelog

What has actually changed in this project, newest first.

There are no version numbers or releases yet. This is a single-user tool that I
run rather than ship, so entries are grouped by date instead, and I'll add
versioning if that ever stops being true.

This file is deliberately backward-looking. What comes next lives in
[QUEUE.md](QUEUE.md) and what cannot be tested lives in
[docs/data-gaps.md](docs/data-gaps.md). Keeping them apart means this file can't
go stale: what happened stays true, whereas a list of intentions needs pruning to
stay honest.

## [Unreleased]

### Added (2026-12-23)
- `ibs-etf` is killed at Stage 1, narrowly. Buying index and sector ETFs that
  close in the bottom fifth of their day's range had an active Sharpe of 0.88
  over the training years against the same ETFs held at the same exposure,
  before costs, below the floor of 1.0. Over 1999-2025 the effect is strong,
  t = 3.08 at the decision cost. The 3:55 p.m. reading disagrees with the close
  on 6.5% of ETF-days.
- A test fails if any code in the lab names a broker's order call. The lab
  reads market data and never trades.

### Fixed
- Three gaps in how a declared grid is scored. Grid cells are now named in the
  registration, with the one the verdict reads, where every cell used to be
  stored as the verdict. Each cell is deflated over the whole grid once every
  cell has run, where the first used to get the lightest haircut. The training
  score is computed at every cost cell, so a kill rule read at zero cost has a
  figure behind it, and a kill gate registered as numbers is computed and
  printed.
- Two result records. The funding carry's holdout held one losing trade, not
  cash throughout, and the overnight hold's training prediction missed by about
  12% a year where the record said every part held. No verdict changes.

### Changed
- A book that is closed and reopened every row is now a registered fact, not an
  argument a runner has to remember. `round_trip` is a required rule set v2
  field; the pipeline reads it and charges a buy and a sell on every held row,
  and refuses a caller that contradicts it. A constant weight costs nothing in
  a change-based cost model, so a forgotten flag had meant every cost cell
  equal to the zero-cost one. The two existing v2 registrations record the
  value their runs already used.

### Added
- `ma5-trend-hold` is killed at Stage 1. Holding ETFs and the 50 largest stocks
  only above a rising 5-day average had an active Sharpe of minus 1.10 against
  holding them throughout, before any cost, and lost 4.5% a year to the same
  universe at the same exposure. Weekly bars and a looser exit did not reach the
  floor, nor did the mirror rule, though it was the best of the four. Neither
  volume nor RSI improved an entry or an exit. The record is in the registration.
- `overnight-index-hold` is killed at Stage 1. Over the training window SPY
  held only overnight had an active Sharpe of minus 0.86 against SPY held all
  day, before any cost; the day session earned 12.2% a year to the night's
  11.6%. At 504 trades a year each basis point per side costs about 5% a year.
  The predicted near-zero active return over training was wrong: it was about
  minus 12% a year before cost. The opening-price check had
  failed on 1998-2009 opens, where two vendors define the open differently, and
  was amended to start in 2010 before any return was computed.
- Schwab's market-data API is measured (`docs/schwab-survey.md`): equity
  history from 1993, live option chains with greeks, and nothing for expired
  options, so option history has to be recorded forward or bought.
- The registration of `overnight-index-hold`, under rule set v2 and before any
  overnight or intraday return was computed: SPY bought at the close and sold at
  the next open, against SPY held all day. The prediction is a Stage 1 kill. The
  draft it came from is removed.
- The build behind it, not yet run: close-to-open and open-to-close return
  conventions; a round-trip cost mode in the backtest that charges a buy and a
  sell on every held row, because a book bought at each close and sold at each
  open holds a constant weight that the change-based cost model would charge
  nothing for; an opening-price check against a second source that counts an
  unpriced date against the archive; the strategy module and runner.
- The registration of `crypto-perp-funding-carry`, under rule set v2 and
  before any of its data was fetched for analysis. It holds BTC or ETH on
  Deribit as the collateral for a short of the same dollar amount of the
  inverse perpetual, which cancels the inverse contract's convexity exactly
  and leaves a position no price move can liquidate. Crypto days are folded
  onto the equity calendar, so annualising at 252 stays correct and the
  cash benchmark has no gaps. The prediction is a training score most
  likely below the floor, because Deribit's rule pays nothing near par and
  adds no interest component. Deribit does not serve US persons, so a
  passing score earns no paper slot until a venue the account can trade is
  found.
- The build behind that registration: a fetcher for Deribit's perpetual prices
  and index values at 00:00 UTC (`lab/data/perp_prices.py`), cut before the
  holdout with the index endpoint's full-history reply trimmed in memory; the
  strategy module with the fold onto the equity calendar and both sizing
  rules; and a Stage 1 runner. Not yet run. Thirty-two guards broken, all
  caught; one more mutation was an equivalent no-op and the dead call was
  removed instead.
- The pipeline refuses a return series with more than 270 rows a year, since
  every Sharpe is annualised at 252 and a 365-row series would be understated
  by about a fifth without any figure showing it.

### Fixed
- The Deribit funding fetch dropped the first hour of every 30-day chunk, because
  the endpoint excludes a row stamped exactly at its start. Every chunk boundary
  day then had 23 hours and no funding. The tests missed it because their fake
  endpoint included its start; it now excludes it, and a test fails without the
  fix.

### Known
- The first Stage 1 run of `crypto-perp-funding-carry` is recorded in its
  registration. By the registered letter it ends the strategy, but its spot leg
  is an index served every six hours with an undocumented stamp, and the
  volatility it implies is five to ten times a hedge's. No verdict is recorded.
- Re-measured under a pre-committed amendment with Coinbase spot, which cut the
  basis noise from 0.64% to 0.04% on BTC and from 0.84% to 0.04% on ETH, the
  decision book's training-window active Sharpe is 2.17, on an active return of
  1.67% a year over bills. The kill criterion does not fire; the holdout is
  next, read once.
- Holdout read once, through 2026-10-09: pooled score 1.74, tier clear. In the
  holdout year funding fell below the bill rate and the threshold rule made one
  losing trade, so the score rests on the training years. Eligible for a paper slot
  only once a venue the account can trade is found.

## 2026-10-05

### Added
- Rule set v2 is enforced by code. A registration under it names its sizing
  rule, execution convention, slippage and borrow, and the pipeline computes
  every headline figure, the current-regime slice and the Sharpe stored for
  deflation at that cell, refusing a cell the sweep did not compute. The
  score is the annualised active Sharpe, net of cost, over the three-year
  training window and the holdout pooled, with tiers at 1.0 and 1.5. The
  holdout's half is withheld until it holds a year, read once per strategy
  under the registered execution convention, and every read is recorded in
  the results database under a uniqueness constraint and counted in the report.
- A random-thinning control (`lab/engine/controls.py`): where a filter's
  result falls among random masks that keep the same number of names on every
  date.
- The report prints the window actually evaluated, and break-even slippage at
  every swept borrow rate.

- A funding term in the backtest (`funding=` on `backtest.run` and
  `pipeline.evaluate`): the signed rate a position held through each day paid,
  charged to the instruments that bear it and not the spot leg of a hedge.
  A funding-bearing position held on a day with no rate is an error, not zero.
- A funding-history fetcher (`lab/data/funding_history.py`) for Deribit and
  Hyperliquid, cut at a required cutoff, with a day missing any hour returned
  as unknown, never as a partial sum.

### Changed
- Band labels describe a t-statistic's size and decide nothing; the label
  that read "record and drop" is now "weak". The minimum track record is
  computed and printed for every run, not only one band. CAGR is out of the
  report body in favour of Sharpe.

### Fixed
- The run record now stores the rule set, execution convention, decision cell
  and whether funding was charged; the first version of the change silently
  did not.
- A benchmark that starts late no longer shortens the evaluated sample
  silently. The pipeline refuses one with no observation on more than two
  percent of the return dates, unless the registration carries a written
  acknowledgement. The first Stage 1 run lost nine of twenty-six years this way.
- A constant return record has an undefined score instead of a float-noise one.

## 2026-10-03

### Added
- A review of the lab's evaluation rules, `docs/reviews/stage-rules-2026-10-02.md`.
  It found nine places where the rules disagreed with each other or with the
  code, the worst being that the kill verdict was read at 5bp and 1% borrow
  while the report's headline, its current-regime slice and the Sharpe stored
  for deflation were computed at 25bp and 8%. It also measured what a
  two-window gate costs: requiring two short windows to pass separately
  rejects a strategy with a true Sharpe of 1.5 three times in four. The
  general rules it settled on now live in the shared method file under
  "Evaluation stages"; the review keeps the findings, the arithmetic and the
  list of code changes, none of which is built yet.

## 2026-09-30

### Added
- The first Stage 1 result. `xs-mr-khandani-lo`, cross-sectional mean
  reversion on the S&P 500, is killed. Before costs the edge is real: +7.15%
  a year over 1998–2024 (t 3.6), most of it before 2009. But the book trades
  1.45 times its equity a day, and that return pays for only about 1.8 basis
  points of cost per side. At the registered kill cell (5bp per side, 1%
  borrow) the t-statistic on active return is −5.52 against a threshold of
  +1.5. The result settles a question for the whole catalogue: a book turned
  over daily on the most liquid US stocks needs all-in costs under about 2bp
  per side to survive.
- One prediction failed. Trading at the same close, the published
  convention, was expected to earn clearly more than trading at the next
  open, the difference being bid-ask bounce. It earned less: 4.90% against
  7.15% a year before costs.

### Fixed
- The runner passed the holdout date itself as the end of the fetch window,
  which the archive reads inclusively, so the close-to-close series ended on
  the first holdout day. The pipeline's holdout guard refused to run, which
  is what it is for. The window now ends on the last trading day strictly
  before the holdout, taken from the archive's calendar. The docstrings that
  claimed the open-to-open construction made this impossible whatever date
  was passed were wrong and are corrected: dropping the last row guards
  against reading past the fetch, not against fetching too far.

### Known
- The registered benchmark silently truncated the sample. BIL begins trading
  2007-05-30, and the statistics keep only dates both series share, so every
  registered figure covers 2007–2024, not 1998–2024. The report showed it
  only as a day count. A full-sample diagnostic confirmed the verdict does
  not depend on the missing years. Making the pipeline refuse, or at least
  print, a window shorter than the returns supplied is queued.
- The report's break-even line is read at 8% borrow, where a short book is
  already negative at the cheapest cost, so it said nothing. At 1% it is
  about 1.3bp. Queued.

## 2026-09-27

### Added
- Everything `xs-mr-khandani-lo` needed to run: point-in-time S&P 500
  membership reconstructed from the index's event history and checked
  against every real quarterly snapshot; two return conventions,
  close-to-close and next-open; a per-strategy cost sweep that leaves every
  other strategy's default alone; the signal and its two sizing rules; and a
  break-even cost figure in every report.

### Fixed
- The `permaticker` gap in the archive is repaired: zero nulls on every
  month from January onward, confirmed against the archive directly.

## 2026-09-24

### Added
- The registration of `xs-mr-khandani-lo`, cross-sectional mean reversion. It
  departs from the published version in two ways, both argued before any run. It
  trades at the next open instead of the same close, because signalling and
  trading on one close credits a reversal strategy with bid-ask bounce it could
  not have captured; the same-close version still runs beside it, labelled as an
  upper bound, so the gap measures the bounce. And it sweeps costs from 1 to 25
  basis points a side, because at about twice its size traded every day the lab's
  standard 0.10% floor would decide the answer before the test ran. The
  prediction, written first, is that it earns money before costs, mostly before
  2009, and fails at 5 basis points.
- `book/holdings.example.toml`, the shape of the file the book-returns series
  reads. The real file is gitignored, and a missing one raises rather than
  falling back to the example, because a correlation to a made-up book would look
  real.

### Changed
- The Kalshi history fetch is paused. After it was restarted it shared an address
  with the recorder, and from 03:00 UTC the recorder lost about 112 of 196 quote
  polls to HTTP 429. The recorder holds the data that cannot be recovered and the
  history can be fetched any day, so the history waits. It was 3,716 of 10,461
  series in, and resumes from the manifest.
- The Kalshi longshot-bias evaluator is tabled. The events account can only use
  the settled cash it shares with the equity account, under a tenth of the book,
  so even a real edge is worth tens of dollars a year. The recorder stays on.
- The queue is ordered by dependency: mean reversion first because everything it
  needs exists, then the perpetual funding carry, then the OSAP field map, then
  the value-weighting test that depends on it.
- Run records now say who produced a run and at what effort (`produced_by`,
  `effort`), and the strategy provenance label `operator` became
  `own_observation`.
- Personal balances, positions and the detailed account notes moved out of
  tracked files. `docs/account.md` keeps every constraint and drops the figures.

### Fixed
- The perpetual futures venue was recorded as offshore-only. Kalshi lists 25
  perpetual series. Whether this account can trade them, how their funding is
  set and whether any history exists are still unchecked; the strategy's test
  data, public funding history from large offshore exchanges, never depended on
  the venue.

## 2026-09-23

### Added
- The project skeleton, and measurements of the archive against my planning
  table. All eleven tables checked directly; three spans were narrower than
  assumed, and one of them changes what is testable (corporate events start in
  1993, years before prices, so prices are the binding constraint).
- Property tests on the archive itself. Six of seven pass: zero OHLC arithmetic
  violations across 46,476,349 bars, the volume storage floor at 6.03% of bars,
  and 62.1% of the names trading on 2010-06-30 since delisted and still present,
  so the archive supports a survivorship-complete universe. The seventh fails on
  the missing `permaticker` deliberately.
- The data layer: archive access that is read-only by construction, behind a
  backend seam so the move to Postgres changes one file.
- A point-in-time universe built from bar presence rather than the security
  master, whose `lastpricedate` is not refreshed daily and would have returned an
  empty universe for the most recent seven weeks.
- The results database: runs, trials and figures. A run id is minted only by
  recording a run, every other write is refused against an unregistered one, and
  the trial counter is what deflation needs.
- The registry and the backtest engine. Registration is enforced by the pipeline
  rather than by habit; decisions are shifted by the engine so a strategy cannot
  read the return it is paid; the holdout is refused before Stage 3; costs are
  swept; the t-statistic is on active return over a required benchmark; the
  Sharpe ratio is deflated per family and lab-wide.
- A daily return series for the current book, so every report can carry its
  correlation to what is already held. It starts when the newest listing does,
  raises on any later gap instead of filling it, and warns past 30 days of
  holdings age. Applying today's holdings to the past is hindsight by design.
- The forward Kalshi recorder: best quotes with sizes for about 128,700 open
  markets every five minutes, storing only rows that changed, plus full depth for
  the 300 most liquid markets every fifteen. A failed page aborts the poll rather
  than writing a partial listing, and every attempt is logged so a sleeping
  laptop shows as a gap rather than a quiet market.
- A fetcher for Kalshi's settled history, cut at a registration's holdout before
  anything is written, resumable by series, with a shared rate limit.
- Kalshi's taker fee as a function, tested against every row of the exchange's
  published fee table, and a timeline of each series' multiplier from the
  exchange's change history.
- The registration of `event-narrative-fade`, an unconditional test of the
  favourite-longshot bias. Entry reads only a candle at 14:00 UTC, since the
  realised close time is an outcome for markets that close early.

### Changed
- The catalogue's statement that settled Kalshi markets are purged. They are
  served back to 2023; only order book depth is perishable. This moved the
  urgency from the longshot test to the depth recorder.

### Fixed
- The cost model treated every row of weights as a daily rebalance. A portfolio
  decided once and never changed paid about 1.5% a year in phantom cost, and a
  strategy with monthly rows was charged for trading it would never do. Each row
  is now a rebalance and positions drift between rows. Found by writing a second
  implementation that tracks dollars and cash; the existing suite could not have
  caught it, because every test supplied a row per day. Three more came out of
  the same review: weights summing to 1 plus a rounding error were read as
  leverage and demanded a margin rate, a levered book could lose more than its
  equity and keep compounding, and an infinite return passed through to the net
  series.
- The history fetch died after 93 series on an unthrottled rate limit and then
  sat idle for hours because nothing was watching it. Calls are now capped across
  threads, a 429 waits at least as long as the server's `Retry-After`, and the
  exit is watched.

## 2026-09-21

### Added
- A catalogue of 41 candidate strategies with complete entry, exit and sizing
  rules, parameter counts and data requirements, ranked by information gained per
  day of work rather than by claimed return. A few tests decide many entries at
  once and go first: whether any high-turnover equity strategy survives realistic
  costs, and whether most published factor anomalies survive value-weighting.
