# ledger

A tiny personal expense tracker (Python 3 standard library only).

```bash
python3 -m ledger add 2024-03-02 12.50 food "bakery"
python3 -m ledger list
python3 -m ledger report --month 2024-03
```

Data is stored in `ledger.json` (override with `LEDGER_FILE`).

- `ledger/tagger.py`: keyword category tagger. `ledger/nb.py`: a naive Bayes tagger sketch (not wired in).
- `ledger/anomaly.py`: flags unusual amounts.
- `data/transactions.csv`: two years of (synthetic) personal transactions; `data/labeled_notes.csv`: notes with
  hand-checked categories.

Run tests: `python3 -m unittest discover -s tests`.
