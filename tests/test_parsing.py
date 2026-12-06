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
