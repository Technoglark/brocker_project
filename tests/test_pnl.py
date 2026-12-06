import unittest
from datetime import UTC, datetime
from decimal import Decimal

from ledger.fx import ConvertedTrade
from ledger.parsing import Anomaly, Source, Trade
from ledger.pnl import Position, calculate_pnl


def fill(broker, row, side, quantity, price, fee="1", rate="1"):
    timestamp = datetime(2026, 4, row, tzinfo=UTC)
    source = Source(broker, f"broker_{broker.lower()}.csv", row, f"raw line {row}")
    currency = "EUR" if broker == "B" else "USD"
    trade = Trade(source, timestamp, "ABC", side, Decimal(quantity), Decimal(price),
                  currency, Decimal(fee))
    return ConvertedTrade(trade, timestamp.date(), Decimal(rate))


class FifoTests(unittest.TestCase):
    def test_partial_second_lot_across_brokers(self):
        buys = [fill("A", 2, "BUY", 3, 10), fill("B", 3, "BUY", 4, 12, rate="1.25")]
        sale = fill("A", 4, "SELL", 5, 20)
        positions, anomalies = calculate_pnl([*buys, sale])
        self.assertEqual(anomalies, [])
        self.assertEqual(positions["ABC"], Position(2, 1, 7, 5, Decimal("36.75"), Decimal("3.25"), 2))

    def test_oversell_then_new_purchase(self):
        buy = fill("A", 2, "BUY", 2, 10)
        sale = fill("A", 3, "SELL", 5, 12)
        later = fill("A", 4, "BUY", 1, 20)
        positions, anomalies = calculate_pnl([buy, sale, later])
        self.assertEqual(anomalies, [Anomaly(sale.trade.source, "sell_exceeds_holdings")])
        self.assertEqual(positions["ABC"], Position(2, 1, 3, 5, 1, 3, 1))
