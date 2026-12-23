"""No code in this lab can place, change or cancel a broker order.

The lab reads market data and simulates fills; it never trades. A broker client
library exposes its order calls beside its data calls, so importing the client
is allowed and naming an order call anywhere in the code is not.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDER_CALLS = re.compile(
    r"\b(place_order|replace_order|cancel_order|preview_order|order_builder|"
    r"place_orders|submit_order|modify_order|equity_buy_market|equity_sell_market|"
    r"option_buy_to_open|option_sell_to_open)\b|/orders\b")


def sources():
    for folder in ("lab", "scripts"):
        for base, _, files in os.walk(os.path.join(ROOT, folder)):
            for name in files:
                if name.endswith(".py"):
                    yield os.path.join(base, name)


class NoOrderEndpoints(unittest.TestCase):
    def test_no_source_file_names_an_order_call(self):
        found = []
        for path in sources():
            with open(path) as handle:
                for n, line in enumerate(handle, 1):
                    if ORDER_CALLS.search(line):
                        found.append(f"{os.path.relpath(path, ROOT)}:{n}")
        self.assertEqual(found, [])

    def test_the_check_would_see_one(self):
        self.assertTrue(ORDER_CALLS.search("client.place_order(account, spec)"))
        self.assertTrue(ORDER_CALLS.search('url = base + "/accounts/x/orders"'))
        self.assertIsNone(ORDER_CALLS.search("client.get_price_history_every_five_minutes"))


if __name__ == "__main__":
    unittest.main()
