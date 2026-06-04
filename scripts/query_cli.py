"""
Interactive query CLI for the Albanian Legal RAG system.

Connects to the API at localhost:8100 and renders answers with rich formatting.

Run from project root:
    python scripts/query_cli.py
"""

import os
import sys

import httpx
from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich.text import Text

load_dotenv()

API_URL = os.getenv("RAG_API_URL", "http://localhost:8100")
console = Console()

DEMO_QUESTIONS = [
    "What are the grounds for employment termination in Albania?",
    "How long does copyright protection last after the author's death?",
    "What are the requirements to register a trademark in Albania?",
    "What rights does an employee have regarding minimum wage?",
    "What are the penalties for criminal copyright infringement?",
    "What does Albanian data protection law say about consent?",
    "Can an employer terminate a pregnant employee?",
    "What is the statute of limitations for civil claims in Albania?",
]


def check_health() -> bool:
    try:
        with httpx.Client(timeout=5.0) as client:
            r = client.get(f"{API_URL}/health")
            data = r.json()
            overall = data.get("status", "unknown")
            services = data.get("services", {})

        color = "green" if overall == "healthy" else "yellow"
        console.print(f"\n[{color}]API status: {overall}[/{color}]")
        for svc, status in services.items():
            icon = "✓" if status == "ok" else "✗"
            clr = "green" if status == "ok" else "red"
            console.print(f"  [{clr}]{icon} {svc}: {status}[/{clr}]")
        return overall in ("healthy", "degraded")
    except Exception as exc:
        console.print(f"[red]Cannot reach API at {API_URL}: {exc}[/red]")
        return False


def query(question: str, top_k: int = 5) -> dict:
    with httpx.Client(timeout=180.0) as client:
        r = client.post(
            f"{API_URL}/query",
            json={"question": question, "top_k": top_k},
        )
        r.raise_for_status()
    return r.json()


def render_response(data: dict) -> None:
    answer = data.get("answer", "")
    sources = data.get("sources", [])
    model = data.get("model", "?")
    retrieval_ms = data.get("retrieval_ms", 0)
    generation_ms = data.get("generation_ms", 0)

    console.print()
    console.print(
        Panel(
            Markdown(answer),
            title="[bold cyan]Answer[/bold cyan]",
            border_style="cyan",
            padding=(1, 2),
        )
    )

    if sources:
        table = Table(
            title="Sources",
            show_header=True,
            header_style="bold magenta",
            border_style="dim",
            expand=True,
        )
        table.add_column("Law", style="bold", max_width=30)
        table.add_column("Article", style="cyan", max_width=15)
        table.add_column("Score", justify="right", max_width=7)
        table.add_column("Excerpt", max_width=60)

        for s in sources:
            score_color = "green" if s.get("relevance_score", 0) >= 0.7 else "yellow"
            table.add_row(
                s.get("law_name") or "—",
                s.get("article_number") or "—",
                f"[{score_color}]{s.get('relevance_score', 0):.2f}[/{score_color}]",
                (s.get("excerpt") or "")[:120] + "…",
            )
        console.print(table)

    timing = Text(
        f"  retrieval {retrieval_ms}ms  ·  generation {generation_ms}ms  ·  model {model}",
        style="dim",
    )
    console.print(timing)
    console.print()


def show_demo_menu() -> str | None:
    console.print("\n[bold]Demo questions:[/bold]")
    for i, q in enumerate(DEMO_QUESTIONS, 1):
        console.print(f"  [dim]{i}.[/dim] {q}")
    console.print()
    choice = Prompt.ask(
        "[bold]Enter your question (or a number 1-8 for a demo, or [cyan]q[/cyan] to quit)[/bold]",
        default="",
    ).strip()
    if choice.lower() in ("q", "quit", "exit"):
        return None
    if choice.isdigit() and 1 <= int(choice) <= len(DEMO_QUESTIONS):
        return DEMO_QUESTIONS[int(choice) - 1]
    return choice if choice else None


def main() -> None:
    console.print(
        Panel(
            "[bold cyan]Albanian Legal RAG — Interactive Query CLI[/bold cyan]\n"
            "[dim]Answers legal questions using Albanian legislation as the knowledge base.[/dim]",
            border_style="cyan",
        )
    )

    if not check_health():
        console.print("[red]API is not reachable. Make sure `make up` was run.[/red]")
        sys.exit(1)

    while True:
        question = show_demo_menu()
        if question is None:
            console.print("[dim]Goodbye.[/dim]")
            break
        if not question.strip():
            continue

        console.print(f"\n[bold]Query:[/bold] {question}")
        with console.status("[cyan]Querying RAG pipeline…[/cyan]", spinner="dots"):
            try:
                data = query(question)
            except httpx.HTTPStatusError as exc:
                console.print(f"[red]API error {exc.response.status_code}: {exc.response.text}[/red]")
                continue
            except Exception as exc:
                console.print(f"[red]Error: {exc}[/red]")
                continue

        render_response(data)


if __name__ == "__main__":
    main()
