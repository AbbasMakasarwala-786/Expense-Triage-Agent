# project context
AI Engineer — Take-Home Test
Expense Triage Agent
48-hour assignment

Scenario
Build an agent that processes a month of personal or small-business transactions supplied as a CSV, plus a natural-language instruction such as “categorize everything and flag anything unusual this month.” The agent plans, routes work to the right tool, and returns a categorized ledger plus a short anomaly report.
What the Agent Must Do
•	The planner interprets the instruction and decides which tools are needed and in what order.
•	Categorize each transaction (groceries, transport, utilities, etc.) using a categorizer tool. The agent should decide when a rule or lookup is enough and when LLM judgement is needed.
•	Run an anomaly / statistics tool to surface unusual items: duplicates, outliers vs. the category’s normal range, new merchants, or spend spikes.
•	Produce a summary: total by category, the flagged anomalies with a one-line reason each, and an overall month narrative.
Tools (build at least three)
Each tool should be a separate, well-defined function the agent chooses to call. At a minimum, implement:
•	categorize(transaction) → category label and confidence score.
•	detect_anomalies(ledger) → list of flagged rows with reasons. Required failure mode: the input may contain a malformed or empty row that the agent must skip without crashing.
•	summarize(ledger, anomalies) → structured monthly summary.
Human-in-the-Loop Checkpoint
Before finalizing, the agent shows any transactions it categorized with low confidence and asks the user to confirm or correct them. Corrections must influence the final output — i.e. they should flow back into the categorized ledger and the summary.
Mandatory Requirements
•	Planner step. The agent must explicitly decompose the request into sub-tasks. A single mega-prompt that does everything in one LLM call is not acceptable.
•	Two to three distinct tools. Each tool is a separate, well-defined function the agent chooses to call. At least one tool must have a realistic failure mode that the agent handles gracefully (timeout, empty result, malformed data, rate limit).
•	Human-in-the-loop checkpoint. At least one point where the agent pauses for user confirmation before a consequential or irreversible action.
•	Evaluation harness. Five to ten scripted test scenarios with expected outcomes, runnable with a single command and reporting pass / fail per scenario.
•	README. Setup instructions, an architecture diagram or description, key design tradeoffs, and a “what I would do with more time” section.
•	Runnable in one command. For example docker compose up or a documented make run. Deployment to a cloud provider is optional and credited as a bonus, not required.
Provided Materials
•	transactions.csv — approximately 150 rows including deliberate edge cases: duplicates, an outlier, an ambiguous merchant, and one malformed row.
•	A short data dictionary describing the columns.
•	An expected anomalies list, intended for use in your evaluation harness.
Deliverables
•	A Git repository (public link or zip) with clean commit history.
•	Source code for the agent, tools, planner, and evaluation harness.
•	README.md as described in the mandatory requirements above.
•	A short demo: a 2–3 minute screen recording, or a transcript of 2–3 example runs showing the agent’s reasoning, its tool calls, and the human-in-the-loop checkpoint.
Logistics & Rules
Time budget	48 hours from receipt. We value working software over polish; scope accordingly.
Allowed	Any language or framework (Python preferred), any LLM provider, AI coding assistants. We expect you to use them — just understand and own every line you submit.
LLM access	Use your own API key, or request a temporary key from us. A local or open model is fine.
Not allowed	Submitting code you cannot explain in a follow-up call. Copying a full existing repo without substantial original work.
Questions	Email [HIRING CONTACT]. We reply within a few hours during business time.

We look forward to seeing how you approach this. Working software, honest tradeoffs, and a clean explanation matter more than feature breadth.
