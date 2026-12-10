"""Flag unusual transactions: z-score of the amount within its category."""
import statistics


def scores(transactions):
    by_cat = {}
    for item in transactions:
        by_cat.setdefault(item["category"], []).append(item["amount"])
    out = []
    for item in transactions:
        values = by_cat[item["category"]]
        sd = statistics.pstdev(values) or 1.0
        out.append((item["amount"] - statistics.mean(values)) / sd)
    return out


def top(transactions, k=20):
    ranked = sorted(zip(scores(transactions), range(len(transactions))), reverse=True)
    return [index for _, index in ranked[:k]]
