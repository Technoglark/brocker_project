import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from .fx import convert_trades
from .parsing import load_trades
from .pnl import calculate_pnl


LEDGER_COLUMNS = (
    "trade_id", "broker", "executed_at_utc", "ticker", "side", "quantity", "price",
    "currency", "fee", "price_usd", "fee_usd", "fx_rate", "fx_date", "source_file", "source_row",
)


PNL_COLUMNS = (
    "ticker", "buys", "sells", "quantity_bought", "quantity_sold",
    "realized_pnl_usd", "fees_usd", "open_quantity",
)
ANOMALY_COLUMNS = ("source_file", "source_row", "reason", "raw")


def ledger_rows(trades):
    for converted in trades:
        trade = converted.trade
        source = trade.source
        timestamp = trade.executed_at_utc.isoformat(timespec="seconds").replace("+00:00", "Z")
        yield (
            source.trade_id, source.broker, timestamp, trade.ticker, trade.side,
            f"{trade.quantity:f}", f"{trade.price:f}", trade.currency, f"{trade.fee:f}",
            f"{converted.price_usd:.4f}", f"{converted.fee_usd:.4f}", f"{converted.fx_rate:.6f}",
            converted.fx_date, source.source_file, source.source_row,
        )


def pnl_rows(positions):
    for ticker, p in sorted(positions.items()):
        yield (ticker, p.buys, p.sells, f"{p.quantity_bought:.2f}", f"{p.quantity_sold:.2f}",
               f"{p.realized_pnl_usd:.2f}", f"{p.fees_usd:.2f}", f"{p.open_quantity:.2f}")


def anomaly_rows(anomalies):
    for issue in sorted(anomalies, key=lambda a: (a.source.source_file, a.source.source_row)):
        yield issue.source.source_file, issue.source.source_row, issue.reason, issue.source.raw


def write_reports(directory, trades, anomalies):
    positions, oversells = calculate_pnl(trades)
    reports = (
        ("ledger.csv", LEDGER_COLUMNS, ledger_rows(trades)),
        ("pnl.csv", PNL_COLUMNS, pnl_rows(positions)),
        ("anomalies.csv", ANOMALY_COLUMNS, anomaly_rows(anomalies + oversells)),
    )
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as tmp:
        for name, columns, rows in reports:
            with (Path(tmp) / name).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(columns)
                writer.writerows(rows)
        for name, _, _ in reports:
            (Path(tmp) / name).replace(directory / name)


def main():
    parser = argparse.ArgumentParser(description="Build a USD trade ledger from three broker exports.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    trades, anomalies = load_trades(args.input)
    write_reports(args.out, convert_trades(trades), anomalies)


if __name__ == "__main__":
    main()
