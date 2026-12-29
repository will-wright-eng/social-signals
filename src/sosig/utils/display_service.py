import time
from typing import Any, Dict, List, Callable, Optional, NamedTuple

import rich.box
from rich.table import Table
from rich.console import Console, JustifyMethod
from rich.progress import Progress, TextColumn, SpinnerColumn

from ..core.config import Config
from ..core.interfaces import RepoMetrics


class FieldSpec(NamedTuple):
    label: str
    width: int
    justify: JustifyMethod
    format: Callable[[Any], str] = str


class DisplayService:
    FIELD_LABELS: Dict[str, FieldSpec] = {
        "group": FieldSpec("Group", 10, "left"),
        "name": FieldSpec("Repository", 30, "left"),
        "username": FieldSpec("Username", 20, "left"),
        "age_days": FieldSpec("Age (days)", 10, "right", lambda x: f"{x:.1f}"),
        "update_frequency_days": FieldSpec("Update Freq", 10, "right", lambda x: f"{x:.1f}"),
        "contributor_count": FieldSpec("Contributors", 12, "right"),
        "stars": FieldSpec("Stars", 8, "right"),
        "commit_count": FieldSpec("Commits", 8, "right"),
        "social_signal": FieldSpec("Social Signal", 12, "right", lambda x: f"{x:.1f}"),
        "last_analyzed": FieldSpec("Last Analyzed", 12, "left", lambda x: time.strftime("%Y-%m-%d", time.localtime(x))),
        "date_created": FieldSpec("Date Created", 12, "left", lambda x: time.strftime("%Y-%m-%d", time.localtime(x))),
        "lines_of_code": FieldSpec("Lines of Code", 12, "right"),
        "open_issues": FieldSpec("Open Issues", 10, "right"),
        "path": FieldSpec("Path", 40, "left"),
    }

    def __init__(self):
        self.console = Console()

    def error(self, message: str) -> None:
        """Display an error message"""
        self.console.print(f"[red]{message}[/red]")

    def warn(self, message: str) -> None:
        """Display a warning message"""
        self.console.print(f"[yellow]{message}[/yellow]")

    def _show_repositories(self, title: str, repos: List[RepoMetrics], fields: List[str]) -> None:
        """Print a table with one row per repository"""
        table = Table(
            title=title,
            show_header=True,
            header_style="bold blue",
            show_lines=True,
            min_width=80,
            box=rich.box.ROUNDED,
            padding=(0, 1),
            collapse_padding=True,
        )
        specs = {field: self.FIELD_LABELS[field] for field in fields}
        for spec in specs.values():
            table.add_column(spec.label, width=spec.width, justify=spec.justify, no_wrap=True)
        for repo in repos:
            table.add_row(*(spec.format(getattr(repo, field)) for field, spec in specs.items()))

        self.console.print(table)

    def show_analysis_results(self, results: List[RepoMetrics]) -> None:
        """Display analysis results in a table"""
        if not results:
            self.warn("No results to display")
            return

        fields_to_show = [
            "name",
            "username",
            "age_days",
            "update_frequency_days",
            "contributor_count",
            "stars",
            "commit_count",
            "social_signal",
        ]

        self._show_repositories("Repository Analysis Results", results, fields_to_show)

    def show_repository_list(self, repos: List[RepoMetrics], fields: Optional[List[str]] = None) -> None:
        """Display repository list in a table"""
        if not repos:
            self.warn("No repositories found in database")
            return

        fields_to_show = fields or [
            "name",
            "username",
            "last_analyzed",
            "social_signal",
            "stars",
            "commit_count",
            "lines_of_code",
            "open_issues",
            "age_days",
            "update_frequency_days",
        ]

        self._show_repositories("Analyzed Repositories", repos, fields_to_show)

    def create_progress(self) -> Progress:
        """Create and return a progress bar"""
        return Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=self.console,
        )

    def status(self, message: str):
        """Create and return a status context"""
        return self.console.status(message)

    def success(self, message: str) -> None:
        """Display a success message"""
        self.console.print(f"[green]{message}[/green]")

    def show_config(self, settings: Config, paths: dict) -> None:
        """Display configuration and paths"""
        # Use model_dump_json() to get a JSON string directly from the Pydantic model
        self.console.print_json(settings.model_dump_json())
        self.console.print("[bold]Application Paths:[/bold]")
        for key, value in paths.items():
            self.console.print(f"{key}: {value}")

    def show_db_stats(self, stats: dict) -> None:
        """Display database statistics"""
        table = Table(title="Database Statistics")
        table.add_column("Metric")
        table.add_column("Value")

        table.add_row("Total Repositories", str(stats["total_repos"]))
        table.add_row("Average Social Signal", f"{stats['avg_signal']:.2f}")
        table.add_row("Average Stars", f"{stats['avg_stars']:.1f}")

        self.console.print(table)

    def info(self, message: str) -> None:
        """Display an info message"""
        self.console.print(message)

    def show_full_repository_details(self, repos: List[RepoMetrics]) -> None:
        """Display complete repository details in a table"""
        if not repos:
            self.warn("No repositories found in database")
            return

        fields_to_show = [
            "group",
            "name",
            "username",
            "age_days",
            "update_frequency_days",
            "contributor_count",
            "stars",
            "commit_count",
            "lines_of_code",
            "open_issues",
            "social_signal",
        ]

        self._show_repositories("Complete Repository Details", repos, fields_to_show)


display = DisplayService()
