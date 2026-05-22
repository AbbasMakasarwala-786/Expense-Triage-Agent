import re
from typing import Dict, Optional, Tuple

from groq import Groq

KNOWN_MERCHANTS: dict[str, tuple[str, float]] = {
    "ALBERT HEIJN": ("groceries", 0.95),
    "JUMBO SUPERMARKT": ("groceries", 0.95),
    "LIDL": ("groceries", 0.90),
    "SHELL TANKSTATION": ("transport", 0.95),
    "NS REIZIGERS": ("transport", 0.90),
    "UBER TRIP": ("transport", 0.90),
    "GVB AMSTERDAM": ("transport", 0.90),
    "VATTENFALL ENERGY": ("utilities", 0.95),
    "WATERNET": ("utilities", 0.95),
    "KPN INTERNET": ("utilities", 0.90),
    "T-MOBILE NL": ("utilities", 0.85),
    "NETFLIX": ("entertainment", 0.90),
    "SPOTIFY": ("entertainment", 0.90),
    "PATHE": ("entertainment", 0.85),
    "CAFE DE JAREN": ("dining_out", 0.85),
    "PIZZA MAMA MIA": ("dining_out", 0.85),
    "DOMINOS PIZZA": ("dining_out", 0.90),
    "THAI SNACKBAR": ("dining_out", 0.85),
    "STARBUCKS": ("dining_out", 0.85),
    "RESTAURANT VINKELES": ("dining_out", 0.85),
    "MARQT ORGANIC": ("shopping", 0.75),
    "HEMA": ("shopping", 0.80),
    "BOL.COM": ("shopping", 0.80),
    "MEDIAMARKT": ("electronics", 0.80),
    "ETOS DROGISTERIJ": ("health", 0.85),
    "KRUIDVAT": ("health", 0.85),
    "GUCCI": ("shopping", 0.85),
    "LYF": ("shopping", 0.55),
    "ACME CORP PAYROLL": ("income", 0.95),
}

CATEGORIES = [
    "groceries", "transport", "utilities", "entertainment",
    "dining_out", "shopping", "electronics", "health", "income", "other",
]


def _rule_based_categorize(merchant: str) -> Optional[Tuple[str, float]]:
    merchant_upper = merchant.upper().strip()
    for pattern, (category, confidence) in KNOWN_MERCHANTS.items():
        if pattern in merchant_upper:
            if pattern == "LYF":
                return (category, 0.55)
            return (category, confidence)
    return None


def _llm_categorize(merchant: str, description: str, amount: float, llm_client: Groq) -> Tuple[str, float]:
    prompt = (
        f"Categorize this transaction into exactly one of: {', '.join(CATEGORIES)}.\n"
        f"Merchant: {merchant}\n"
        f"Description: {description or '(none)'}\n"
        f"Amount: EUR{abs(amount):.2f} {'(expense)' if amount < 0 else '(income)'}\n\n"
        "Respond with ONLY a JSON object: {\"category\": \"<category>\", \"confidence\": <0.0-1.0>}"
    )
    try:
        resp = llm_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=100,
        )
        text = resp.choices[0].message.content.strip()
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
        import json
        result = json.loads(text)
        cat = result.get("category", "other")
        conf = float(result.get("confidence", 0.5))
        if cat not in CATEGORIES:
            cat = "other"
        return (cat, min(conf, 0.65))
    except Exception:
        return ("other", 0.3)


def categorize(
    transaction: Dict,
    llm_client: Optional[Groq] = None,
) -> Dict:
    required = ["transaction_id", "merchant"]
    for field in required:
        if field not in transaction or not transaction[field]:
            return {
                "transaction_id": transaction.get("transaction_id", "unknown"),
                "category": "unknown",
                "confidence": 0.0,
                "error": f"Missing required field: {field}",
            }

    merchant = str(transaction.get("merchant", ""))
    description = str(transaction.get("description", ""))
    try:
        amount = float(transaction.get("amount", 0))
    except (ValueError, TypeError):
        return {
            "transaction_id": transaction.get("transaction_id", "unknown"),
            "category": "unknown",
            "confidence": 0.0,
            "merchant": merchant,
            "error": f"Non-numeric amount: '{transaction.get('amount', '')}'",
        }

    rule_result = _rule_based_categorize(merchant)
    category, confidence = "other", 0.3

    if rule_result is not None:
        rule_cat, rule_conf = rule_result
        if rule_conf >= 0.7:
            category, confidence = rule_cat, rule_conf
        elif llm_client is not None and amount < 0:
            llm_cat, llm_conf = _llm_categorize(merchant, description, amount, llm_client)
            category, confidence = (llm_cat, llm_conf) if llm_conf > rule_conf else (rule_cat, rule_conf)
        else:
            category, confidence = rule_cat, rule_conf
    elif llm_client is not None and amount < 0:
        category, confidence = _llm_categorize(merchant, description, amount, llm_client)

    if amount > 0:
        category = "income"

    return {
        "transaction_id": transaction["transaction_id"],
        "category": category,
        "confidence": round(confidence, 2),
        "merchant": merchant,
    }
