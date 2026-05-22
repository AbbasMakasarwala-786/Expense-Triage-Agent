import csv
import json
import re
from typing import Any, Dict, List, Optional

from groq import Groq
from langgraph.graph import END, StateGraph
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agent.state import AgentState
from tools.anomaly_detector import detect_anomalies
from tools.categorizer import categorize
from tools.summarizer import summarize

console = Console()
CATEGORIES_LIST = [
    "groceries", "transport", "utilities", "entertainment",
    "dining_out", "shopping", "electronics", "health", "income", "other",
]


def load_csv(path: str) -> tuple[List[Dict], List[Dict]]:
    valid = []
    malformed = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):
            tid = row.get("transaction_id", "").strip()
            if not tid:
                malformed.append({"row": row_num, "error": "Empty transaction_id", "raw": dict(row)})
                continue
            raw_amount = row.get("amount", "").strip()
            if raw_amount == "":
                malformed.append({"row": row_num, "transaction_id": tid, "error": "Empty amount", "raw": dict(row)})
                continue
            try:
                float(raw_amount)
            except ValueError:
                malformed.append({"row": row_num, "transaction_id": tid, "error": f"Non-numeric amount: '{raw_amount}'", "raw": dict(row)})
                continue
            merchant = row.get("merchant", "").strip()
            if not merchant:
                malformed.append({"row": row_num, "transaction_id": tid, "error": "Empty merchant", "raw": dict(row)})
                continue
            valid.append({
                "transaction_id": tid,
                "date": row.get("date", "").strip(),
                "merchant": merchant,
                "description": row.get("description", "").strip(),
                "amount": raw_amount,
                "currency": row.get("currency", "EUR").strip(),
                "account": row.get("account", "").strip(),
            })
    return valid, malformed


def _get_amount_for_tid(ledger: List[Dict], tid: str) -> str:
    for t in ledger:
        if t["transaction_id"] == tid:
            try:
                return f"EUR{abs(float(t['amount'])):.2f}"
            except (ValueError, TypeError):
                return "?"
    return "?"


def planner_node(state: AgentState) -> AgentState:
    instruction = state.get("instruction", "")
    console.print(Panel(f"[bold cyan]Planner[/bold cyan] interpreting: \"{instruction}\""))

    client = state.get("llm_client")
    if client is None:
        plan = ["load", "categorize", "detect_anomalies", "human_checkpoint", "summarize"]
        rationale = "Standard pipeline: load -> categorize -> detect_anomalies -> human_checkpoint -> summarize"
    else:
        prompt = (
            f"Decompose this request into sub-tasks:\n\"{instruction}\"\n\n"
            "Steps you can use: load_csv (reads CSV file), "
            "categorize(txn) (classifies each transaction), "
            "detect_anomalies(ledger) (finds duplicates, outliers, new merchants, spend spikes), "
            "human_checkpoint (shows low-confidence items to user), "
            "summarize(ledger, anomalies).\n"
            "Return ONLY a JSON object:\n"
            '{"plan": ["step1", "step2", ...], "rationale": "why this order"}'
        )
        try:
            resp = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=300,
            )
            text = resp.choices[0].message.content.strip()
            text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
            result = json.loads(text)
            plan = result.get("plan", ["load", "categorize", "detect_anomalies", "human_checkpoint", "summarize"])
            rationale = result.get("rationale", "LLM-generated plan")
        except Exception:
            plan = ["load", "categorize", "detect_anomalies", "human_checkpoint", "summarize"]
            rationale = "Fallback plan (LLM call failed)"

    console.print(f"[dim]Plan: {' -> '.join(plan)}[/dim]")
    return {**state, "plan": plan, "plan_rationale": rationale}


def load_node(state: AgentState) -> AgentState:
    console.print(Panel("[bold cyan]Loading transactions...[/bold cyan]"))
    valid, malformed = load_csv(state["csv_path"])
    console.print(f"  Loaded {len(valid)} valid transactions, {len(malformed)} malformed rows")
    if malformed:
        m_table = Table(title="Malformed Rows (skipped)")
        m_table.add_column("Row", style="red")
        m_table.add_column("ID")
        m_table.add_column("Error")
        for m in malformed:
            m_table.add_row(str(m["row"]), m.get("transaction_id", "?"), m["error"])
        console.print(m_table)
    return {
        **state,
        "transactions": valid,
        "malformed_rows": malformed,
        "status": "loaded",
    }


def categorize_node(state: AgentState) -> AgentState:
    console.print(Panel("[bold cyan]Categorizing transactions...[/bold cyan]"))
    client = state.get("llm_client")
    ledger = []
    low_conf = []

    for txn in state["transactions"]:
        result = categorize(txn, llm_client=client)
        txn_with_cat = {**txn, "category": result["category"], "confidence": result["confidence"]}
        ledger.append(txn_with_cat)
        if result["confidence"] < 0.7:
            low_conf.append(result)

    cat_table = Table(title="Categorization Summary")
    cat_table.add_column("Category")
    cat_table.add_column("Count")
    cat_table.add_column("Total")
    counts: Dict[str, int] = {}
    totals: Dict[str, float] = {}
    for t in ledger:
        c = t["category"]
        counts[c] = counts.get(c, 0) + 1
        totals[c] = totals.get(c, 0) + abs(float(t["amount"]))
    for c in sorted(counts):
        cat_table.add_row(c, str(counts[c]), f"EUR{totals[c]:.2f}")
    console.print(cat_table)

    return {
        **state,
        "categorized_ledger": ledger,
        "low_confidence_items": low_conf,
        "status": "categorized",
    }


def anomalies_node(state: AgentState) -> AgentState:
    console.print(Panel("[bold cyan]Detecting anomalies...[/bold cyan]"))
    anomalies = detect_anomalies(state["categorized_ledger"])
    a_table = Table(title=f"Anomalies Found ({len(anomalies)})")
    a_table.add_column("ID")
    a_table.add_column("Type")
    a_table.add_column("Reason")
    for a in anomalies:
        a_table.add_row(a["transaction_id"], a["type"], a["reason"])
    console.print(a_table)
    return {**state, "anomalies": anomalies, "status": "anomalies_detected"}


def human_checkpoint_node(state: AgentState) -> AgentState:
    low_conf = state.get("low_confidence_items", [])
    ledger = state.get("categorized_ledger", [])

    if not low_conf:
        console.print("[green]No low-confidence items to review.[/green]")
        return {**state, "status": "checkpoint_passed"}

    console.print(Panel("[bold yellow]Human-in-the-Loop Checkpoint[/bold yellow]"))
    console.print("[yellow]The following transactions were categorized with low confidence:[/yellow]")
    t = Table(title="Low-Confidence Items")
    t.add_column("ID")
    t.add_column("Merchant")
    t.add_column("Amount")
    t.add_column("Category")
    t.add_column("Confidence")
    for item in low_conf:
        t.add_row(
            item["transaction_id"],
            item.get("merchant", ""),
            _get_amount_for_tid(ledger, item["transaction_id"]),
            item["category"],
            str(item["confidence"]),
        )
    console.print(t)

    console.print("\n[bold]Enter corrections (format: <category>) or press Enter to accept all:[/bold]")
    corrections: Dict[str, str] = {}
    for item in low_conf:
        tid = item["transaction_id"]
        current_cat = item["category"]
        try:
            inp = input(f"  {tid} ({item.get('merchant', '')}) [{current_cat}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            inp = ""
        if inp:
            if inp in CATEGORIES_LIST:
                corrections[tid] = inp
            else:
                console.print(f"[red]  '{inp}' not valid. Valid: {', '.join(CATEGORIES_LIST)}[/red]")

    return {
        **state,
        "user_corrections": corrections,
        "status": "checkpoint_passed",
    }


def apply_corrections_node(state: AgentState) -> AgentState:
    corrections = state.get("user_corrections", {})
    if not corrections:
        return {**state, "status": "corrected"}

    ledger = state["categorized_ledger"]
    log = []
    for txn in ledger:
        tid = txn["transaction_id"]
        if tid in corrections:
            old_cat = txn["category"]
            new_cat = corrections[tid]
            txn["category"] = new_cat
            txn["confidence"] = 0.95
            log.append(f"{tid}: {old_cat} -> {new_cat}")

    console.print("[green]Applied corrections:[/green]")
    for entry in log:
        console.print(f"  [dim]{entry}[/dim]")
    return {**state, "categorized_ledger": ledger, "correction_log": log, "status": "corrected"}


def summarize_node(state: AgentState) -> AgentState:
    console.print(Panel("[bold cyan]Generating summary...[/bold cyan]"))
    client = state.get("llm_client")
    result = summarize(state["categorized_ledger"], state["anomalies"], llm_client=client)

    console.print("[bold underline]Monthly Summary[/bold underline]")
    t = Table(title="Totals by Category")
    t.add_column("Category")
    t.add_column("Total")
    for cat, total in result["totals_by_category"].items():
        style = "green" if cat == "income" else "white"
        t.add_row(cat, f"EUR{total:.2f}", style=style)
    t.add_row("", "")
    t.add_row("Total Expenses", f"EUR{result['total_expenses']:.2f}", style="red")
    t.add_row("Total Income", f"EUR{result['total_income']:.2f}", style="green")
    console.print(t)

    a_t = Table(title=f"Anomaly Report ({result['anomaly_count']} items)")
    a_t.add_column("ID")
    a_t.add_column("Type")
    a_t.add_column("Reason")
    for a in result["anomalies"]:
        a_t.add_row(a["transaction_id"], a["type"], a["reason"])
    console.print(a_t)

    console.print(Panel(result["narrative"], title="Month Narrative"))
    return {**state, "summary": result, "status": "completed"}


def build_graph() -> StateGraph:
    builder = StateGraph(AgentState)

    builder.add_node("planner", planner_node)
    builder.add_node("load", load_node)
    builder.add_node("categorize", categorize_node)
    builder.add_node("detect_anomalies", anomalies_node)
    builder.add_node("human_checkpoint", human_checkpoint_node)
    builder.add_node("apply_corrections", apply_corrections_node)
    builder.add_node("summarize", summarize_node)

    builder.set_entry_point("planner")
    builder.add_edge("planner", "load")
    builder.add_edge("load", "categorize")
    builder.add_edge("categorize", "detect_anomalies")
    builder.add_edge("detect_anomalies", "human_checkpoint")
    builder.add_edge("human_checkpoint", "apply_corrections")
    builder.add_edge("apply_corrections", "summarize")
    builder.add_edge("summarize", END)

    return builder.compile()


def run_agent(csv_path: str, instruction: str, llm_client: Optional[Groq] = None) -> Dict:
    graph = build_graph()
    initial_state: AgentState = {
        "instruction": instruction,
        "csv_path": csv_path,
        "llm_client": llm_client,
        "transactions": [],
        "malformed_rows": [],
        "plan": [],
        "plan_rationale": "",
        "categorized_ledger": [],
        "low_confidence_items": [],
        "anomalies": [],
        "user_corrections": {},
        "correction_log": [],
        "summary": {},
        "status": "",
    }
    return graph.invoke(initial_state)
