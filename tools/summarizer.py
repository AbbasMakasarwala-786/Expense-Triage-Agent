import re
from typing import Dict, List, Optional

from groq import Groq


def _build_narrative(
    totals: Dict[str, float],
    anomalies: List[Dict],
    llm_client: Optional[Groq],
) -> str:
    if llm_client is None:
        return "LLM narrative not available (no API key configured)."

    top_cats = sorted(totals.items(), key=lambda x: abs(x[1]), reverse=True)[:5]
    anomaly_types = {}
    for a in anomalies:
        anomaly_types.setdefault(a.get("type", "other"), 0)
        anomaly_types[a["type"]] += 1

    prompt = (
        "Write a brief 2-3 sentence narrative summarizing this month's spending:\n"
        f"Total spending: EUR{sum(abs(v) for k, v in totals.items() if k != 'income'):.2f}\n"
        f"Income: EUR{totals.get('income', 0):.2f}\n"
        f"Top categories: {', '.join(f'{c} EUR{abs(a):.2f}' for c, a in top_cats if c != 'income')}\n"
        f"Anomalies found: {len(anomalies)} ({', '.join(f'{k}: {v}' for k, v in anomaly_types.items())})\n\n"
        "Narrative:"
    )
    try:
        resp = llm_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=200,
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return "Narrative generation unavailable."


def summarize(
    ledger: List[Dict],
    anomalies: List[Dict],
    llm_client: Optional[Groq] = None,
) -> Dict:
    totals: Dict[str, float] = {}
    category_txns: Dict[str, List[Dict]] = {}

    for txn in ledger:
        cat = txn.get("category", "unknown")
        try:
            amount = float(txn.get("amount", 0))
        except (ValueError, TypeError):
            continue
        totals[cat] = totals.get(cat, 0) + amount
        category_txns.setdefault(cat, []).append(txn)

    anomaly_report = []
    for a in anomalies:
        anomaly_report.append({
            "transaction_id": a.get("transaction_id", ""),
            "type": a.get("type", ""),
            "reason": a.get("reason", ""),
        })

    narrative = _build_narrative(totals, anomalies, llm_client)

    return {
        "totals_by_category": {k: round(v, 2) for k, v in sorted(totals.items())},
        "total_expenses": round(sum(abs(v) for k, v in totals.items() if k != "income"), 2),
        "total_income": round(totals.get("income", 0), 2),
        "anomalies": anomaly_report,
        "anomaly_count": len(anomaly_report),
        "narrative": narrative,
    }
