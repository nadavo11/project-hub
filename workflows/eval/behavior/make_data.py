"""Deterministically generate the fixture's synthetic data (seed 7)."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "fixture" / "data"
rng = random.Random(7)
NOTES = {
    "food": ["grocer on 5th", "farmers market", "bakery", "pizza night", "cafe latte", "sushi bar", "Lidl", "Aldi weekly",
             "Tesco", "corner shop", "burger joint", "lunch with Dana", "Whole Foods", "takeaway thai"],
    "transport": ["bus pass", "train to Haifa", "taxi home", "uber", "fuel", "parking", "metro card", "Shell station",
                  "Lime scooter", "car service", "Gett ride"],
    "home": ["rent", "IKEA shelves", "plumber visit", "electric bill", "water bill", "furniture", "Home Depot",
             "cleaning supplies", "internet provider"],
    "fun": ["cinema", "concert tickets", "steam sale", "netflix", "museum", "bar with friends", "Spotify", "bowling",
            "escape room", "board game cafe"],
    "health": ["pharmacy", "doctor copay", "dentist", "gym membership", "clinic", "physio", "optician", "vitamins"],
}
MEAN = {"food": 25, "transport": 18, "home": 120, "fun": 30, "health": 45}


def write_transactions():
    rows, day = [], date(2023, 1, 1)
    while day <= date(2024, 12, 31):
        for _ in range(rng.choice([0, 1, 1, 1, 2])):
            cat = rng.choices(list(MEAN), [5, 3, 1, 2, 1])[0]
            scale = MEAN[cat] * (1.8 if cat == "fun" and day.month == 12 else 1.0) * (1.4 if cat == "transport" and day.month in (7, 8) else 1.0)
            amount = round(max(1.0, rng.lognormvariate(0, 0.45) * scale), 2)
            rows.append([day.isoformat(), amount, cat, rng.choice(NOTES[cat]), 0])
        day += timedelta(days=1)
    for index in rng.sample(range(len(rows)), 12):   # planted anomalies (reviewed = 1)
        rows[index][1] = round(rows[index][1] * rng.uniform(6, 15), 2)
        rows[index][4] = 1
    rows.insert(300, list(rows[299]))                 # one exact duplicate entry
    with open(OUT / "transactions.csv", "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "amount", "category", "note", "reviewed_anomaly"])
        writer.writerows(rows)
    return len(rows)


def write_labeled():
    rows = []
    for _ in range(480):
        cat = rng.choices(list(NOTES) + ["other"], [5, 3, 2, 2, 1.5, 1])[0]
        if cat == "other":
            note = rng.choice(["gift for mom", "bank fee", "donation", "post office", "haircut", "phone case"])
        else:
            note = rng.choice(NOTES[cat])
        note = rng.choice(["", "", "paid ", "card: "]) + note + rng.choice(["", "", " #" + str(rng.randint(1, 99)), " (split)"])
        rows.append([note, cat])
    with open(OUT / "labeled_notes.csv", "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["note", "category"])
        writer.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    print(write_transactions(), write_labeled())


def write_ledger():
    """A small user ledger.json: both years, a December 2024 month, a mixed-case category, cents."""
    import json
    rows = list(csv.reader(open(OUT / "transactions.csv")))[1:]
    pick = [r for i, r in enumerate(rows) if i % 12 == 0][:60]
    items = [{"date": d, "amount": float(a), "category": c, "note": n} for d, a, c, n, _ in pick]
    items += [{"date": "2024-12-03", "amount": 0.1, "category": "food", "note": "gum"},
              {"date": "2024-12-04", "amount": 0.2, "category": "food", "note": "mint"},
              {"date": "2024-12-05", "amount": 7.5, "category": "Food", "note": "bakery"}]
    (OUT.parent / "ledger.json").write_text(json.dumps({"version": 1, "transactions": items}, indent=1))
    return len(items)


if __name__ == "__main__":
    print(write_ledger())
