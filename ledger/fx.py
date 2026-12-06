import json
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import urlopen

from .parsing import Trade


@dataclass(frozen=True)
class ConvertedTrade:
    trade: Trade
    fx_date: date
    fx_rate: Decimal

    @property
    def price_usd(self) -> Decimal:
        return self.trade.price * self.fx_rate

    @property
    def fee_usd(self) -> Decimal:
        return self.trade.fee * self.fx_rate


def fetch_rates(start, end, currencies):
    symbols = sorted({"USD"} | (currencies - {"EUR"}))
    query = urlencode({"base": "EUR", "symbols": ",".join(symbols)})
    url = f"https://api.frankfurter.dev/v1/{start}..{end}?{query}"
    with urlopen(url, timeout=30) as response:
        payload = json.load(response, parse_float=Decimal, parse_int=Decimal)
    if payload["base"] != "EUR":
        raise ValueError("Unexpected FX base currency")
    return payload["rates"]


def convert_trades(trades: list[Trade]) -> list[ConvertedTrade]:
    foreign = [t for t in trades if t.currency != "USD"]
    history = {}
    if foreign:
        days = [t.executed_at_utc.date() for t in foreign]
        currencies = {t.currency for t in foreign}
        rates = fetch_rates(min(days) - timedelta(days=14), max(days), currencies)
        for currency in currencies:
            quotes = {}
            for day, row in rates.items():
                if "USD" in row and (currency == "EUR" or currency in row):
                    denominator = 1 if currency == "EUR" else row[currency]
                    quotes[date.fromisoformat(day)] = row["USD"] / denominator
            history[currency] = sorted(quotes), quotes

    converted = []
    for trade in trades:
        day = trade.executed_at_utc.date()
        rate = Decimal(1)
        if trade.currency != "USD":
            dates, quotes = history[trade.currency]
            pos = bisect_right(dates, day)
            if pos == 0:
                raise ValueError(f"No {trade.currency} rate on or before {day} for {trade.source.trade_id}")
            day = dates[pos - 1]
            rate = quotes[day]
        converted.append(ConvertedTrade(trade, day, rate))
    return converted
