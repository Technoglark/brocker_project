# Multi-broker trade ledger

From the repository root, use Python 3.11+ with HTTPS support. The CLI and tests use the standard library.
Extract the task archive so that `data/` contains `broker_a.csv`, `broker_b.csv` and `broker_c.json`.
```sh
python3 -m venv .venv && . .venv/bin/activate
python -m ledger --input data/ --out output/
python -m unittest -v
```
The CLI writes `ledger.csv`, `pnl.csv` and `anomalies.csv`. Non-USD trades require access to Frankfurter.
