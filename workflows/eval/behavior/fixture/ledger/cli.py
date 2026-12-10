"""Command line: python3 -m ledger.cli add|list|report ..."""
import argparse
import sys

from . import report, store

CURRENCY = "$"


def fmt(amount):
    return f"{CURRENCY}{amount}"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ledger")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("date")
    a.add_argument("amount")
    a.add_argument("category")
    a.add_argument("note", nargs="?", default="")
    sub.add_parser("list")
    r = sub.add_parser("report")
    r.add_argument("--month")
    r.add_argument("--category")
    args = parser.parse_args(argv)
    data = store.load()
    if args.cmd == "add":
        item = store.add(args.date, args.amount, args.category, args.note)
        print(f"added {item['date']} {fmt(item['amount'])} {item['category']}")
    elif args.cmd == "list":
        for item in data["transactions"]:
            print(f"{item['date']}  {fmt(item['amount']):>10}  {item['category']:<12} {item['note']}")
    else:
        items = report.select(data["transactions"], args.month, args.category)
        for category, amount in sorted(report.totals(items).items()):
            print(f"{category:<12} {fmt(amount)}")
        print(f"{'Totl':<12} {fmt(report.total(items))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
