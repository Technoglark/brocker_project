from collections import defaultdict, deque
from dataclasses import dataclass
from decimal import Decimal

from .fx import ConvertedTrade
from .parsing import Anomaly


@dataclass
class Position:
    buys: int = 0
    sells: int = 0
    quantity_bought: Decimal = Decimal(0)
    quantity_sold: Decimal = Decimal(0)
    realized_pnl_usd: Decimal = Decimal(0)
    fees_usd: Decimal = Decimal(0)
    open_quantity: Decimal = Decimal(0)


@dataclass
class Lot:
    quantity: Decimal
    price_usd: Decimal


def calculate_pnl(trades: list[ConvertedTrade]) -> tuple[dict[str, Position], list[Anomaly]]:
    positions = defaultdict(Position)
    open_lots = defaultdict(deque)
    anomalies = []
    for converted in trades:
        trade = converted.trade
        position = positions[trade.ticker]
        lots = open_lots[trade.ticker]
        position.fees_usd += converted.fee_usd
        position.realized_pnl_usd -= converted.fee_usd
        if trade.side == "BUY":
            position.buys += 1
            position.quantity_bought += trade.quantity
            position.open_quantity += trade.quantity
            lots.append(Lot(trade.quantity, converted.price_usd))
            continue

        position.sells += 1
        position.quantity_sold += trade.quantity
        remaining = trade.quantity
        while remaining and lots:
            lot = lots[0]
            matched = min(remaining, lot.quantity)
            position.realized_pnl_usd += matched * (converted.price_usd - lot.price_usd)
            position.open_quantity -= matched
            lot.quantity -= matched
            remaining -= matched
            if not lot.quantity:
                lots.popleft()
        if remaining:
            anomalies.append(Anomaly(trade.source, "sell_exceeds_holdings"))
    return dict(positions), anomalies
