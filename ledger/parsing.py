import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True)
class Source:
    broker: str
    source_file: str
    source_row: int
    raw: str

    @property
    def trade_id(self) -> str:
        return f"{self.broker}-{self.source_row}"


@dataclass(frozen=True)
class Trade:
    source: Source
    executed_at_utc: datetime
    ticker: str
    side: str
    quantity: Decimal
    price: Decimal
    currency: str
    fee: Decimal


@dataclass(frozen=True)
class Anomaly:
    source: Source
    reason: str


HEADERS = {
    "A": ("Date", "Symbol", "Side", "Quantity", "Price", "Commission"),
    "B": ("Trade Date", "Instrument", "Direction", "Quantity", "Price", "Currency", "Fee"),
}
SIDES = {"BUY": "BUY", "B": "BUY", "SELL": "SELL", "S": "SELL"}
CURRENCIES = {"USD", "EUR", "PLN", "CHF", "GBP"}


def csv_records(path, broker):
    delimiter = "," if broker == "A" else ";"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        header = next(csv.reader([stream.readline()], delimiter=delimiter))
        if tuple(field.strip() for field in header) != HEADERS[broker]:
            raise ValueError(f"Unexpected header in {path.name}")
        for line_num, line in enumerate(stream, 2):
            raw = line.rstrip("\r\n")
            if not raw.strip():
                continue
            source = Source(broker, path.name, line_num, raw)
            try:
                fields = next(csv.reader([raw], delimiter=delimiter, strict=True))
            except csv.Error:
                fields = []
            if len(fields) == len(header) - 1:
                fields.append("")
            if len(fields) != len(header):
                yield source, None
                continue
            if broker == "A":
                fields.insert(5, "USD")
            yield source, fields


def json_records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        text = stream.read()
    decoder = json.JSONDecoder(parse_float=Decimal)
    orders = decoder.decode(text)["orders"]
    tokens = re.finditer(r'"(?:[^"\\]|\\.)*"', text)
    arrays = (match.end() for token in tokens if token.group() == '"fills"'
              if (match := FILL_ARRAY.match(text, token.end())))
    row = 0
    for order, pos in zip(orders, arrays, strict=True):
        for fill in order["fills"]:
            start = JSON_SPACE.match(text, pos).end()
            parsed, end = decoder.raw_decode(text, start)
            if parsed != fill:
                raise ValueError(f"Cannot locate fill {row + 1} in {path.name}")
            pos = JSON_SPACE.match(text, end).end()
            if text[pos] == ",":
                pos += 1
            row += 1
            source = Source("C", path.name, row, text[start:end])
            if not isinstance(fill, dict):
                yield source, None
                continue
            yield source, (fill.get("executed_at"), order.get("symbol"), order.get("side"),
                           fill.get("quantity"), fill.get("price"), order.get("currency"),
                           fill.get("fee"))


FILL_ARRAY = re.compile(r'\s*:\s*\[')
JSON_SPACE = re.compile(r'\s*')


def number(value, broker):
    text = str(value).strip()
    if broker == "B":
        text = re.sub(r"[ \u00a0\u202f]", "", text).replace(",", ".")
    result = Decimal(text)
    if not result.is_finite():
        raise InvalidOperation
    return result


def normalized(source, fields):
    if fields is None:
        return Anomaly(source, "unparseable_number")
    date, symbol, side, quantity, price, currency, fee = fields
    try:
        if source.broker == "C":
            timestamp = datetime.fromisoformat(str(date).strip())
            if timestamp.utcoffset() is None:
                return Anomaly(source, "bad_date")
            timestamp = timestamp.astimezone(UTC)
        else:
            fmt = "%m/%d/%Y" if source.broker == "A" else "%d.%m.%Y"
            timestamp = datetime.strptime(date.strip(), fmt).replace(tzinfo=UTC)
    except (ValueError, OverflowError):
        return Anomaly(source, "bad_date")

    ticker = symbol.strip().upper().partition(".")[0].strip() if isinstance(symbol, str) else ""
    if not ticker:
        return Anomaly(source, "missing_ticker")
    side = SIDES.get(str(side).strip().upper())
    if side is None:
        return Anomaly(source, "bad_side")
    currency = str(currency).strip().upper()
    if currency not in CURRENCIES:
        return Anomaly(source, "unknown_currency")
    try:
        quantity = number(quantity, source.broker)
        price = number(price, source.broker)
        fee = Decimal(0) if fee is None or str(fee).strip() == "" else number(fee, source.broker)
    except InvalidOperation:
        return Anomaly(source, "unparseable_number")
    if quantity <= 0:
        return Anomaly(source, "non_positive_quantity")
    if price <= 0:
        return Anomaly(source, "non_positive_price")
    return Trade(source, timestamp, ticker, side, quantity, price, currency, fee)


def load_trades(directory: Path) -> tuple[list[Trade], list[Anomaly]]:
    trades = []
    anomalies = []
    seen = defaultdict(list)
    streams = (csv_records(directory / "broker_a.csv", "A"),
               csv_records(directory / "broker_b.csv", "B"),
               json_records(directory / "broker_c.json"))
    for records in streams:
        for source, fields in records:
            trade = normalized(source, fields)
            if isinstance(trade, Anomaly):
                anomalies.append(trade)
                continue
            key = source.broker, trade.ticker, trade.side, trade.quantity, trade.price
            times = seen[key]
            if any(abs(trade.executed_at_utc - previous) <= timedelta(seconds=1) for previous in times):
                anomalies.append(Anomaly(source, "duplicate"))
                continue
            times.append(trade.executed_at_utc)
            trades.append(trade)
    trades.sort(key=lambda t: (t.executed_at_utc.replace(microsecond=0), t.source.trade_id))
    return trades, anomalies
