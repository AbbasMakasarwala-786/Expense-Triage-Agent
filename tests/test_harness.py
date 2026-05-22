import json
import os
import sys
import tempfile
import traceback
from typing import Callable, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.anomaly_detector import detect_anomalies
from tools.categorizer import categorize
from tools.summarizer import summarize

PASS = "PASS"
FAIL = "FAIL"

ScenarioFn = Callable[[], Tuple[bool, str]]


def _make_txn(overrides: dict) -> dict:
    base = {
        "transaction_id": "TX9999",
        "date": "2025-10-01",
        "merchant": "TEST MERCHANT",
        "description": "test",
        "amount": "-10.00",
        "currency": "EUR",
        "account": "NL99BANK0123456789",
    }
    base.update(overrides)
    return base


def _load_transactions(path: str) -> Tuple[List[Dict], List[Dict]]:
    import csv
    valid = []
    malformed = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):
            tid = row.get("transaction_id", "").strip()
            if not tid:
                malformed.append({"row": row_num, "error": "Empty transaction_id"})
                continue
            raw_amount = row.get("amount", "").strip()
            if not raw_amount:
                malformed.append({"row": row_num, "error": "Empty amount"})
                continue
            try:
                float(raw_amount)
            except ValueError:
                malformed.append({"row": row_num, "error": f"Non-numeric: {raw_amount}"})
                continue
            valid.append(row)
    return valid, malformed


def test_malformed_row_skipped() -> Tuple[bool, str]:
    txn = _make_txn({"amount": "N/A", "transaction_id": "TX9999"})
    result = categorize(txn)
    if result.get("error"):
        return (True, f"Malformed correctly caught: {result['error']}")
    return (False, f"Malformed row not caught, got category={result.get('category')}")


def test_duplicate_detection() -> Tuple[bool, str]:
    ledger = [
        {**_make_txn({"transaction_id": "TX001", "merchant": "SHOP", "date": "2025-10-01", "amount": "-50.00", "category": "shopping"})},
        {**_make_txn({"transaction_id": "TX002", "merchant": "SHOP", "date": "2025-10-01", "amount": "-50.00", "category": "shopping"})},
    ]
    anomalies = detect_anomalies(ledger)
    types = [a["type"] for a in anomalies]
    if "duplicate" in types:
        return (True, f"Duplicate detected: {sum(1 for t in types if t == 'duplicate')} flags")
    return (False, "Duplicate not detected")


def test_outlier_detection() -> Tuple[bool, str]:
    ledger = [
        {**_make_txn({"transaction_id": "TX010", "merchant": "CAFE", "date": "2025-10-01", "amount": "-10.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX011", "merchant": "CAFE", "date": "2025-10-02", "amount": "-12.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX012", "merchant": "CAFE", "date": "2025-10-03", "amount": "-11.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX013", "merchant": "CAFE", "date": "2025-10-04", "amount": "-9.50", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX014", "merchant": "CAFE", "date": "2025-10-05", "amount": "-13.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX015", "merchant": "CAFE", "date": "2025-10-06", "amount": "-10.50", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX016", "merchant": "BISTRO", "date": "2025-10-07", "amount": "-11.50", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX017", "merchant": "CAFE", "date": "2025-10-08", "amount": "-10.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX018", "merchant": "FANCY RESTAURANT", "date": "2025-10-09", "amount": "-500.00", "category": "dining_out"})},
    ]
    anomalies = detect_anomalies(ledger)
    if any(a["type"] == "outlier" for a in anomalies):
        return (True, "Outlier detected for -€500.00 dining_out (z-score method)")
    return (False, "Outlier not detected")


def test_new_merchant_detection() -> Tuple[bool, str]:
    ledger = [
        {**_make_txn({"transaction_id": "TX020", "merchant": "REGULAR CAFE", "date": "2025-10-01", "amount": "-10.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX021", "merchant": "REGULAR CAFE", "date": "2025-10-02", "amount": "-12.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX022", "merchant": "NEVER SEEN BEFORE", "date": "2025-10-03", "amount": "-50.00", "category": "shopping"})},
    ]
    anomalies = detect_anomalies(ledger)
    if any(a["type"] == "new_merchant" for a in anomalies):
        return (True, "New merchant 'NEVER SEEN BEFORE' flagged")
    return (False, "New merchant not detected")


def test_spend_spike_detection() -> Tuple[bool, str]:
    ledger = [
        {**_make_txn({"transaction_id": "TX030", "merchant": "COFFEE SHOP", "date": "2025-10-01", "amount": "-5.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX031", "merchant": "COFFEE SHOP", "date": "2025-10-02", "amount": "-5.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX032", "merchant": "COFFEE SHOP", "date": "2025-10-03", "amount": "-5.00", "category": "dining_out"})},
        {**_make_txn({"transaction_id": "TX033", "merchant": "COFFEE SHOP", "date": "2025-10-04", "amount": "-5.00", "category": "dining_out"})},
    ]
    anomalies = detect_anomalies(ledger)
    if any(a["type"] == "spend_spike" for a in anomalies):
        return (True, "Spend spike detected for COFFEE SHOP (4 txns in week 1)")
    return (False, "Spend spike not detected")


def test_empty_ledger_no_crash() -> Tuple[bool, str]:
    try:
        result = detect_anomalies([])
        return (True, f"Empty ledger returned {result}")
    except Exception as e:
        return (False, f"Crash on empty ledger: {e}")


def test_summarize_structured_output() -> Tuple[bool, str]:
    ledger = [
        {**_make_txn({"transaction_id": "TX030", "merchant": "SHOP", "amount": "-30.00", "category": "shopping"})},
        {**_make_txn({"transaction_id": "TX031", "merchant": "CAFE", "amount": "-15.00", "category": "dining_out"})},
    ]
    result = summarize(ledger, [])
    fields = ["totals_by_category", "total_expenses", "anomalies", "narrative"]
    missing = [f for f in fields if f not in result]
    if not missing:
        return (True, f"All fields present: {list(result.keys())}")
    return (False, f"Missing fields: {missing}")


def test_categorize_known_merchant() -> Tuple[bool, str]:
    txn = _make_txn({"merchant": "ALBERT HEIJN 1023", "transaction_id": "TX1008"})
    result = categorize(txn)
    if result["category"] == "groceries" and result["confidence"] >= 0.9:
        return (True, f"ALBERT HEIJN -> groceries ({result['confidence']})")
    return (False, f"ALBERT HEIJN -> {result['category']} ({result['confidence']})")


def test_categorize_income() -> Tuple[bool, str]:
    txn = _make_txn({"merchant": "ACME CORP PAYROLL", "amount": "3200.00", "transaction_id": "TX1001"})
    result = categorize(txn)
    if result["category"] == "income":
        return (True, f"Payroll correctly -> income")
    return (False, f"Payroll -> {result['category']}")


def test_real_data_malformed() -> Tuple[bool, str]:
    csv_path = os.path.join(os.path.dirname(__file__), "..", "transactions.csv")
    if not os.path.exists(csv_path):
        return (False, "transactions.csv not found")
    valid, malformed = _load_transactions(csv_path)
    malformed_ids = [m.get("row") for m in malformed]
    if any("N/A" in str(m) or "TX9999" in str(m) for m in malformed):
        return (True, f"Malformed TX9999 caught. {len(malformed)} malformed row(s): {malformed_ids}")
    return (False, f"No malformed rows detected. Valid: {len(valid)}, Malformed: {len(malformed)}")


def test_real_data_duplicate_expected() -> Tuple[bool, str]:
    csv_path = os.path.join(os.path.dirname(__file__), "..", "transactions.csv")
    valid, _ = _load_transactions(csv_path)
    ledger = [{**t, "category": "shopping" if "BOL" in t.get("merchant", "") else "other"} for t in valid]
    anomalies = detect_anomalies(ledger)
    if any(a["type"] == "duplicate" and ("TX1118" in str(a) or "TX1119" in str(a)) for a in anomalies):
        return (True, "Duplicate TX1118/TX1119 detected in real data")
    return (False, "Expected duplicate TX1118/TX1119 not found")


SCENARIOS: List[Tuple[str, ScenarioFn]] = [
    ("malformed_row_skipped", test_malformed_row_skipped),
    ("duplicate_detection", test_duplicate_detection),
    ("outlier_detection", test_outlier_detection),
    ("new_merchant_detection", test_new_merchant_detection),
    ("spend_spike_detection", test_spend_spike_detection),
    ("empty_ledger_no_crash", test_empty_ledger_no_crash),
    ("summarize_structured_output", test_summarize_structured_output),
    ("categorize_known_merchant", test_categorize_known_merchant),
    ("categorize_income", test_categorize_income),
    ("real_data_malformed", test_real_data_malformed),
    ("real_data_duplicate_expected", test_real_data_duplicate_expected),
]


def run_harness():
    passed = 0
    failed = 0
    results = []

    print("=" * 60)
    print("  Expense Triage Agent — Test Harness")
    print("=" * 60)
    print()

    for name, fn in SCENARIOS:
        try:
            ok, msg = fn()
        except Exception as e:
            ok, msg = False, f"Exception: {e}\n{traceback.format_exc()}"

        status = PASS if ok else FAIL
        results.append((name, ok, msg))
        if ok:
            passed += 1
        else:
            failed += 1

        print(f"  {status} {name}")
        if not ok:
            for line in msg.strip().split("\n"):
                print(f"         {line}")
        print()

    print("=" * 60)
    print(f"  Results: {passed}/{len(SCENARIOS)} passed, {failed} failed")
    print("=" * 60)

    return failed == 0


if __name__ == "__main__":
    success = run_harness()
    sys.exit(0 if success else 1)
