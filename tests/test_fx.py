import unittest
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch

from ledger.fx import convert_trades
from ledger.parsing import Source, Trade


class CurrencyConversionTests(unittest.TestCase):
    def trade(self, currency):
        return Trade(Source("C", "broker_c.json", 1, ""), datetime(2026, 4, 11, tzinfo=UTC),
                     "ABC", "BUY", Decimal(2), Decimal(1000), currency, Decimal("0.5"))

    @patch("ledger.fx.fetch_rates")
    def test_weekend_cross_rate_preserves_precision(self, fetch):
        fetch.return_value = {"2026-04-10": {"USD": Decimal("1.2345"), "PLN": Decimal("4.37")}}
        pln, eur = convert_trades([self.trade("PLN"), self.trade("EUR")])
        fetch.assert_called_once()
        rate = Decimal("1.2345") / Decimal("4.37")
        self.assertEqual((pln.fx_date, pln.fx_rate), (date(2026, 4, 10), rate))
        self.assertEqual(pln.price_usd, 1000 * rate)
        self.assertEqual(pln.fee_usd, Decimal("0.5") * rate)
        self.assertEqual(eur.fx_rate, Decimal("1.2345"))

    @patch("ledger.fx.fetch_rates")
    def test_usd_keeps_weekend_date_without_a_request(self, fetch):
        usd, = convert_trades([self.trade("USD")])
        fetch.assert_not_called()
        self.assertEqual((usd.fx_date, usd.fx_rate), (date(2026, 4, 11), 1))
