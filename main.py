import argparse
import os
import sys

from dotenv import load_dotenv
from groq import Groq
from rich.console import Console

from agent.graph import run_agent

console = Console()


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Expense Triage Agent")
    parser.add_argument(
        "--csv",
        default="transactions.csv",
        help="Path to transactions CSV (default: transactions.csv)",
    )
    parser.add_argument(
        "--instruction",
        default="categorize everything and flag anything unusual this month",
        help="Natural-language instruction (default: categorize everything and flag anything unusual this month)",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run without LLM (rule-based only)",
    )
    args = parser.parse_args()

    csv_path = args.csv
    if not os.path.exists(csv_path):
        console.print(f"[red]Error:[/red] CSV file not found: {csv_path}")
        sys.exit(1)

    llm_client = None
    if not args.no_llm:
        api_key = os.getenv("GROQ_API_KEY")
        if api_key:
            llm_client = Groq(api_key=api_key)
            console.print("[dim]LLM client initialized (Groq, llama-3.3-70b-versatile)[/dim]")
        else:
            console.print("[yellow]Warning: GROQ_API_KEY not set. Running in rule-only mode.[/yellow]")

    console.print("[bold]=== Expense Triage Agent ===[/bold]\n")
    result = run_agent(csv_path, args.instruction, llm_client=llm_client)
    console.print("\n[bold green]Agent run complete.[/bold green]")
    return result


if __name__ == "__main__":
    main()
