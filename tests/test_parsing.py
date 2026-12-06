import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from ledger.parsing import load_trades


class BrokerParsingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.a = self.data / "broker_a.csv"
        self.b = self.data / "broker_b.csv"
        self.c = self.data / "broker_c.json"
        self.a.write_text("\ufeffDate,Symbol,Side,Quantity,Price,Commission\n", encoding="utf-8")
        self.b.write_text("Trade Date;Instrument;Direction;Quantity;Price;Currency;Fee\n")
        self.c.write_text('{"orders": []}')

    def test_csv_rows_and_local_formats(self):
        with self.a.open("a") as stream:
            stream.write("\n01/02/2026,ABC,BUY,1,25,\n13/45/2026,ABC,BUY,1,25,0\n")
        with self.b.open("a") as stream:
            stream.write("02.01.2026; sap.de ;Buy;2;1 250,50;EUR;2,50\n")
        trades, anomalies = load_trades(self.data)
        a, b = trades
        self.assertEqual((a.source.trade_id, a.fee), ("A-3", 0))
        self.assertEqual(b.executed_at_utc, a.executed_at_utc)
        self.assertEqual((b.ticker, b.price, b.fee), ("SAP", Decimal("1250.50"), Decimal("2.50")))
        self.assertEqual([(a.source.source_row, a.reason) for a in anomalies], [(4, "bad_date")])

    def test_only_kept_fills_can_match_a_duplicate(self):
        def fill(second):
            return ('{ "executed_at": "2026-05-05T00:40:%02d+02:00", '
                    '"quantity":"10", "price":2.25 }' % second)

        order = '{"symbol":"XYZ","side":"b","currency":"GBP","fills":[%s]}'
        orders = [order % fill(1), order % (' \n, '.join([fill(0), fill(2), fill(3)]))]
        self.c.write_text('{"orders":[' + ','.join(orders) + ']}')
        trades, anomalies = load_trades(self.data)
        self.assertEqual([t.source.trade_id for t in trades], ["C-1", "C-4"])
        self.assertEqual(trades[0].executed_at_utc.isoformat(), "2026-05-04T22:40:01+00:00")
        self.assertEqual([(a.source.trade_id, a.reason, a.source.raw) for a in anomalies],
                         [("C-2", "duplicate", fill(0)), ("C-3", "duplicate", fill(2))])

    def test_invalid_values_preserve_source_and_reason(self):
        cases = [
            ("31.02.2026;ABC;Buy;1;2;EUR;", "bad_date"),
            ("01.04.2026;;Buy;1;2;EUR;", "missing_ticker"),
            ("01.04.2026;ABC;hold;1;2;EUR;", "bad_side"),
            ("01.04.2026;ABC;Buy;1;2;XYZ;", "unknown_currency"),
            ("01.04.2026;ABC;Buy;1O;2;EUR;", "unparseable_number"),
            ("01.04.2026;ABC;Buy;0;2;EUR;", "non_positive_quantity"),
            ("01.04.2026;ABC;Buy;1;-2;EUR;", "non_positive_price"),
        ]
        with self.b.open("a") as stream:
            for raw, _ in cases:
                stream.write(raw + "\n")
        trades, anomalies = load_trades(self.data)
        self.assertEqual(trades, [])
        self.assertEqual([(a.source.raw, a.reason) for a in anomalies], cases)

    def test_ledger_ties_use_string_ids_after_formatting_to_seconds(self):
        fills = ['{"executed_at":"2026-04-01T10:00:00.%dZ","quantity":"%d","price":2}'
                 % (10 - i, i) for i in range(1, 11)]
        self.c.write_text('{"orders":[{"symbol":"ABC","side":"buy","currency":"USD","fills":['
                          + ','.join(fills) + ']}]}')
        trades, anomalies = load_trades(self.data)
        self.assertEqual(anomalies, [])
        self.assertEqual([t.source.trade_id for t in trades],
                         sorted(f"C-{i}" for i in range(1, 11)))

    def test_malformed_fill_does_not_hide_the_following_trade(self):
        self.c.write_text('{"orders":[{"symbol":"ABC","side":"buy","currency":"USD",'
                          '"fills":[null,{"executed_at":"2026-04-01T10:00:00Z",'
                          '"quantity":"1","price":2}]}]}')
        trades, anomalies = load_trades(self.data)
        self.assertEqual([t.source.trade_id for t in trades], ["C-2"])
        self.assertEqual([(a.source.trade_id, a.source.raw, a.reason) for a in anomalies],
                         [("C-1", "null", "unparseable_number")])
