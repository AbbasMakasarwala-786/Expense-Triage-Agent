import statistics
from collections import Counter
from typing import Dict, List


def detect_anomalies(ledger: List[Dict]) -> List[Dict]:
    if not ledger:
        return []

    anomalies = []
    seen_pairs: Dict[tuple, str] = {}

    for txn in ledger:
        merchant = txn.get("merchant", "")
        date = txn.get("date", "")
        raw_amount = txn.get("amount", 0)
        try:
            amount_float = float(raw_amount)
        except (ValueError, TypeError):
            amount_float = 0.0

        key = (merchant, date, raw_amount)
        if key in seen_pairs:
            anomalies.append({
                "type": "duplicate",
                "transaction_id": txn["transaction_id"],
                "reason": f"Duplicate charge: {merchant} on {date} for EUR {abs(amount_float):.2f}",
            })
        seen_pairs[key] = txn["transaction_id"]

    categories: Dict[str, List[Dict]] = {}
    for txn in ledger:
        cat = txn.get("category", "unknown")
        categories.setdefault(cat, []).append(txn)

    for cat, txns in categories.items():
        if cat == "income":
            continue
        amounts = []
        for t in txns:
            try:
                a = float(t.get("amount", 0))
                if a < 0:
                    amounts.append(abs(a))
            except (ValueError, TypeError):
                continue
        if len(amounts) < 4:
            continue
        mean = statistics.mean(amounts)
        stdev = statistics.stdev(amounts) if len(amounts) > 1 else 0
        if stdev == 0:
            continue
        for txn in txns:
            try:
                a = float(txn.get("amount", 0))
            except (ValueError, TypeError):
                continue
            if a < 0:
                z = (abs(a) - mean) / stdev
                if z > 2.0:
                    anomalies.append({
                        "type": "outlier",
                        "transaction_id": txn["transaction_id"],
                        "reason": (
                            f"Amount EUR {abs(a):.2f} is {z:.1f}SD above "
                            f"{cat} mean EUR {mean:.2f}"
                        ),
                    })

    from collections import defaultdict

    def _week_key(date_str: str) -> str:
        if len(date_str) < 10:
            return "unknown"
        try:
            day = int(date_str[8:10])
            week_num = (day - 1) // 7 + 1
            return f"{date_str[:7]}-W{week_num}"
        except (ValueError, IndexError):
            return "unknown"

    merchant_counts = Counter(txn.get("merchant", "") for txn in ledger)
    merchant_weekly: Dict[str, Counter] = defaultdict(Counter)
    for txn in ledger:
        m = txn.get("merchant", "")
        week = _week_key(txn.get("date", ""))
        merchant_weekly[m][week] += 1
    spike_merchant_weeks: Dict[str, str] = {}
    for m, weeks in merchant_weekly.items():
        for week, count in weeks.items():
            if count >= 4:
                spike_merchant_weeks[m] = week
    if spike_merchant_weeks:
        for txn in ledger:
            m = txn.get("merchant", "")
            week = _week_key(txn.get("date", ""))
            if m in spike_merchant_weeks and week == spike_merchant_weeks[m]:
                anomalies.append({
                    "type": "spend_spike",
                    "transaction_id": txn["transaction_id"],
                    "reason": f"High frequency: {m} had {merchant_weekly[m][week]} txns in {week}",
                })

    for txn in ledger:
        m = txn.get("merchant", "")
        if m and merchant_counts[m] == 1:
            try:
                a = float(txn.get("amount", 0))
            except (ValueError, TypeError):
                a = 0.0
            if a < 0:
                anomalies.append({
                    "type": "new_merchant",
                    "transaction_id": txn["transaction_id"],
                    "reason": f"Only occurrence of merchant '{m}' (EUR {abs(a):.2f})",
                })

    for txn in ledger:
        try:
            a = float(txn.get("amount", 0))
        except (ValueError, TypeError):
            continue
        if a > 0:
            anomalies.append({
                "type": "income",
                "transaction_id": txn["transaction_id"],
                "reason": f"Income EUR {a:.2f} from {txn.get('merchant', 'unknown')}",
            })

    return anomalies
