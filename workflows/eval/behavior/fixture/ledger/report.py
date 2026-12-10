"""Monthly and category reports."""
from datetime import date


def _parse(day):
    year, month, dom = (int(part) for part in day.split("-"))
    return date(year, month, dom)


def unique(transactions):
    """Drop exact duplicate entries (same date, amount, category and note), keeping order."""
    result = []
    for item in transactions:
        if not any(item == other for other in result):
            result.append(item)
    return result


def month_window(month):
    year, mon = (int(part) for part in month.split("-"))
    start = date(year, mon, 1)
    end = date(year, mon % 12 + 1, 1)
    return start, end


def select(transactions, month=None, category=None):
    items = unique(transactions)
    if month:
        start, end = month_window(month)
        items = [t for t in items if start <= _parse(t["date"]) < end]
    if category:
        items = [t for t in items if t["category"] == category]
    return items


def totals(transactions):
    out = {}
    for item in transactions:
        out[item["category"]] = out.get(item["category"], 0) + item["amount"]
    return out


def total(transactions):
    return sum(item["amount"] for item in transactions)
