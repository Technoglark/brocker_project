import argparse
import csv
from pathlib import Path
from tempfile import NamedTemporaryFile

from .fx import ConvertedTrade, convert_trades
from .parsing import load_trades


LEDGER_COLUMNS = (
    "trade_id", "broker", "executed_at_utc", "ticker", "side", "quantity", "price",
    "currency", "fee", "price_usd", "fee_usd", "fx_rate", "fx_date", "source_file", "source_row",
)


def write_ledger(path: Path, trades: list[ConvertedTrade]):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", newline="", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(LEDGER_COLUMNS)
            for converted in trades:
                trade = converted.trade
                source = trade.source
                writer.writerow((
                    source.trade_id, source.broker, trade.executed_at_utc.isoformat(timespec="seconds").replace("+00:00", "Z"),
                    trade.ticker, trade.side, f"{trade.quantity:f}", f"{trade.price:f}", trade.currency,
                    f"{trade.fee:f}", f"{converted.price_usd:.4f}", f"{converted.fee_usd:.4f}",
                    f"{converted.fx_rate:.6f}", converted.fx_date, source.source_file, source.source_row,
                ))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Build a USD trade ledger from three broker exports.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    trades, _ = load_trades(args.input)
    write_ledger(args.out / "ledger.csv", convert_trades(trades))


if __name__ == "__main__":
    main()
