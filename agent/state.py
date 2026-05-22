from typing import Dict, List, Optional, TypedDict


class AgentState(TypedDict):
    instruction: str
    csv_path: str
    llm_client: Optional[object]
    transactions: List[Dict]
    malformed_rows: List[Dict]
    plan: List[str]
    plan_rationale: str
    categorized_ledger: List[Dict]
    low_confidence_items: List[Dict]
    anomalies: List[Dict]
    user_corrections: Dict[str, str]
    correction_log: List[str]
    summary: Dict
    status: str
