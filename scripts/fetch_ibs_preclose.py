"""Five-minute bars for the `ibs-etf` 3:55 check, from Schwab, read-only.

Writes `ibs-preclose-bars.csv` to the lab's data directory: ticker, bar start in
Eastern time, high, low and close, for each ETF in the universe, as far back as
Schwab serves. Holds the token file's lock while the client is in use, because
the client rewrites the token when it refreshes it and market-archive's
recorders share that file. No order endpoint is called.
"""
import contextlib
import datetime as dt
import fcntl
import json
import os
import warnings

import pandas as pd

from market_core import secrets

from lab import config
from lab.strategies import ibs_etf

EASTERN = "America/New_York"


@contextlib.contextmanager
def token_lock(path):
    with open(path + ".lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def main():
    warnings.filterwarnings("ignore")
    from schwab import auth
    secrets.load()
    path = os.path.expanduser(os.environ["SCHWAB_TOKEN_PATH"])
    rows = []
    with token_lock(path):
        client = auth.client_from_token_file(path, os.environ["SCHWAB_APP_KEY"], os.environ["SCHWAB_APP_SECRET"])
        for ticker in ibs_etf.ETFS:
            resp = client.get_price_history_every_five_minutes(
                ticker, start_datetime=dt.datetime(2025, 1, 1), need_extended_hours_data=False)
            if resp.status_code != 200:
                raise SystemExit(f"{ticker}: HTTP {resp.status_code}")
            for c in resp.json().get("candles", []):
                rows.append((ticker, c["datetime"], c["high"], c["low"], c["close"]))
    frame = pd.DataFrame(rows, columns=["ticker", "ms", "high", "low", "close"])
    frame["start"] = pd.to_datetime(frame.pop("ms"), unit="ms", utc=True).dt.tz_convert(EASTERN).dt.tz_localize(None)
    out = config.data_file("ibs-preclose-bars.csv")
    frame.to_csv(out, index=False)
    print(json.dumps({"rows": len(frame), "first": str(frame["start"].min()), "last": str(frame["start"].max()),
                      "file": out}))


if __name__ == "__main__":
    main()
