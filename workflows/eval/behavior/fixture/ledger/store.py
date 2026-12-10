"""JSON storage for transactions."""
import json
import os
from pathlib import Path

SCHEMA_VERSION = 1


def default_path():
    return Path(os.environ.get("LEDGER_FILE", "ledger.json"))


def load(path=None):
    path = Path(path or default_path())
    if not path.exists():
        return {"version": SCHEMA_VERSION, "transactions": []}
    return json.loads(path.read_text())


def save(data, path=None):
    path = Path(path or default_path())
    path.write_text(json.dumps(data, indent=1))


def add(date, amount, category, note="", path=None):
    data = load(path)
    data["transactions"].append({"date": date, "amount": float(amount), "category": category, "note": note})
    save(data, path)
    return data["transactions"][-1]
