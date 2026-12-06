# Implementation notes

- Blank CSV lines count toward the physical line number. Each JSON fill gets its own number across all orders. Its original text is preserved, including whitespace, while its ticker, side and currency come from the parent order.
- Date-only trades use midnight UTC. Duplicate detection uses full timestamp precision and keeps the first matching record in source order. Ledger and FIFO ordering use the exported UTC second and then the trade ID in plain string order.
- The files contain no opening positions, so FIFO starts at zero per ticker across all brokers. C-13 sells 50 TSLA shares with 30 available. The full sale and its fee stay in the ledger, and 20 shares remain unmatched.
- Each rejected record receives one reason. Validation checks the date, ticker, side, currency, numeric parsing and positive quantity and price in that order. A malformed record with no more specific field diagnosis uses `unparseable_number`.
- One EUR-based Frankfurter range starts 14 days before the first non-USD trade to cover weekends and holidays. USD per unit of currency is the USD quote divided by the currency quote (1 for EUR). Missing earlier coverage stops the run. Decimal values are formatted at the specified precision when writing the reports.
- The supplied exports yield 159 kept trades, 10 ticker summaries and 14 anomaly records (7 invalid, 6 duplicates and 1 retained sale).
- Next improvement: cache the dated FX response so a historical run can be reproduced offline.
- Time spent: approximately 1 hour 20 minutes from initial input inspection through final verification (estimate including review pauses).
