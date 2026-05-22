# Expense Triage Agent

A LangGraph-based agent that processes a month of personal/small-business transactions, categorizes them, detects anomalies, and produces a structured summary with human-in-the-loop confirmation.

## Quick Start

```bash
# Install dependencies
uv sync

# Run the agent
uv run python main.py

# Or using the provided script
.\run.ps1

# Run with a custom instruction
.\run.ps1 -Instruction "categorize everything and flag any unusual spending"

# Run tests
.\run.ps1 -Test
```

## Architecture

```
┌──────────┐    ┌──────────┐    ┌──────────────┐    ┌──────────────────┐
│ Planner  │ →  │  Load    │ →  │  Categorize   │ →  │ Detect Anomalies │
│ (LLM)    │    │  CSV     │    │  (rules+LLM)  │    │  (stats/dupes)   │
└──────────┘    └──────────┘    └──────────────┘    └─────────┬────────┘
                                                               │
                                                               ▼
┌──────────┐    ┌──────────────────┐    ┌──────────────────────┘
│ End      │ ←  │   Summarize      │ ←  │ Human Checkpoint      │
│          │    │   (LLM narrative) │    │ (low-confidence items) │
└──────────┘    └──────────────────┘    └───────────────────────┘
```

The agent uses **LangGraph** to model the workflow as a directed state graph. Each node is a well-defined function. The state is passed between nodes, and the graph enforces the execution order.

### Components

| Component | File | Description |
|-----------|------|-------------|
| **State** | `agent/state.py` | LangGraph TypedDict defining the agent's state |
| **Graph** | `agent/graph.py` | LangGraph StateGraph with 7 nodes and edges |
| **Categorizer** | `tools/categorizer.py` | Rule-based + optional LLM fallback categorizer |
| **Anomaly Detector** | `tools/anomaly_detector.py` | Detects duplicates, outliers, new merchants, income |
| **Summarizer** | `tools/summarizer.py` | Aggregates by category, produces LLM narrative |
| **Entry Point** | `main.py` | CLI with argparse |
| **Test Harness** | `tests/test_harness.py` | 10 scripted scenarios with pass/fail |

### Tools (3 distinct)

1. **`categorize(transaction)`** → `{category, confidence}`
   - Looks up known merchants via dictionary (e.g., ALBERT HEIJN → groceries)
   - Falls back to LLM (Groq llama-3.3-70b-versatile) for unknown merchants
   - Returns low confidence for ambiguous ones (e.g., LYF\* payment-processor prefixes)
   - **Failure mode**: malformed/missing fields → returns error, doesn't crash

2. **`detect_anomalies(ledger)`** → `[{type, transaction_id, reason}]`
   - Statistical outliers via z-score (>2.5σ) within each category
   - Duplicate detection (same merchant + date + amount)
   - New/rare merchants (appear once in dataset)
   - Income identification
   - **Failure mode**: empty ledger → returns empty list

3. **`summarize(ledger, anomalies)`** → `{totals_by_category, anomalies, narrative}`
   - Aggregates totals by category
   - Formats anomaly report with one-line reasons
   - Generates month narrative via LLM
   - **Failure mode**: LLM unavailable → returns placeholder narrative

### Human-in-the-Loop

After categorization, the agent pauses and displays any transactions categorized with confidence < 0.7. The user can:
- Press Enter to accept all
- Enter a new category for each item
- Corrections flow back into the ledger and summary

### Planner

The planner node interprets the natural-language instruction and decomposes it into sub-tasks. When an LLM is available, it generates a custom plan. Otherwise, it falls back to the default pipeline.

## Configuration

Copy `.env` and set your Groq API key:

```
GROQ_API_KEY="your_key_here"
```

Run without LLM (rule-based only):
```
.\run.ps1 -NoLLM
uv run python main.py --no-llm
```

## Evaluation

Run the test harness:
```
.\run.ps1 -Test
uv run python tests/test_harness.py
```

The harness runs 10 scenarios:
1. Malformed row skipped gracefully
2. Duplicate detection
3. Outlier detection
4. New merchant detection
5. Empty ledger handling (no crash)
6. Summarize structured output
7. Categorize known merchant
8. Categorize income
9. Real data malformed row detection
10. Real data duplicate detection

## Key Design Tradeoffs

| Decision | Rationale |
|----------|-----------|
| **Rule-based first, LLM fallback** | Most merchants are predictable (Shell → transport). LLM only for ambiguity saves cost and latency. |
| **LangGraph over single prompt** | Required by spec. Provides explicit planning, tool routing, and checkpoint support. |
| **Groq + Llama 3.3-70B** | Fast inference, strong categorization, no rate-limit concerns at this scale. |
| **Simple z-score outlier detection** | Works well for per-category anomaly detection. IQR or MAD may perform better on skewed data. |
| **CLI-based human checkpoint** | Simplest implementation for a local tool. A web UI would be better for production. |

## What I Would Do With More Time

- **Web UI** — Streamlit or Gradio interface for the human-in-the-loop step
- **Persistent memory** — Store category mappings to learn from user corrections over time
- **More sophisticated outlier detection** — IQR, MAD, or isolation forest for non-normal distributions
- **Multi-currency support** — FX conversion layer for non-EUR transactions
- **Email/push notifications** — Alert when anomalies exceed a threshold
- **Dashboard** — Monthly trend visualization and budget tracking
- **Unit tests** — Proper pytest coverage with mocking for LLM calls
- **Docker** — Containerized deployment with docker-compose
- **Guardrails** — Input validation and PII detection for merchant strings
- **Agent memory** — Store past corrections to improve future categorization

## Data

- `transactions.csv`: ~128 rows of EUR transactions, October 2025
- Edge cases: duplicates (TX1118/TX1119), outlier (GUCCI -€420), ambiguous merchant (LYF\*), malformed row (TX9999 with amount "N/A")
