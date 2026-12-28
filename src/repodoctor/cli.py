import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from repodoctor import __version__
from repodoctor.app import run
from repodoctor.checks import CHECK_IDS
from repodoctor.config import ConfigError, RepoDoctorConfig, load_settings
from repodoctor.report import render_report, result_to_dict
from repodoctor.sarif import result_to_sarif

app = typer.Typer(
    help="Check repository health, structure, and security hygiene.",
    no_args_is_help=True,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"repodoctor {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-v",
            help="Show version and exit.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Run repository health checks."""


@app.command()
def check(
    target: Annotated[
        Path | None,
        typer.Argument(help="Repository directory to check."),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Print the result as one JSON object."),
    ] = False,
    as_sarif: Annotated[
        bool,
        typer.Option("--sarif", help="Print the result as a SARIF 2.1.0 log."),
    ] = False,
    min_score: Annotated[
        int | None,
        typer.Option(
            "--min-score",
            min=0,
            max=100,
            help=(
                "Exit 1 only if the score is below this value or a check failed; "
                "warnings alone no longer fail the run. Overrides 'min-score' "
                "from .repodoctor.toml."
            ),
        ),
    ] = None,
    skip: Annotated[
        list[str] | None,
        typer.Option(
            "--skip",
            metavar="CHECK_ID",
            help=(
                "Do not run, score or report this check; repeat to skip several "
                f"({', '.join(CHECK_IDS)}). Added to 'skip' from .repodoctor.toml."
            ),
        ),
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude",
            metavar="GLOB",
            help=(
                "Do not scan files matching this .gitignore-style glob (or inside a "
                "matching directory) for secrets, for example 'tests/**'; repeat "
                "for several. Other checks are unaffected."
            ),
        ),
    ] = None,
) -> None:
    """Validate a repository target for analysis."""
    if as_json and as_sarif:
        typer.echo("Error: --json and --sarif are mutually exclusive.", err=True)
        raise typer.Exit(code=2)
    skipped = frozenset(skip or ())
    unknown = sorted(skipped.difference(CHECK_IDS))
    if unknown:
        typer.echo(
            f"Error: unknown check id(s) for --skip: {', '.join(unknown)}. "
            f"Valid ids: {', '.join(CHECK_IDS)}.",
            err=True,
        )
        raise typer.Exit(code=2)
    try:
        config = RepoDoctorConfig.from_target(target)
        settings = load_settings(config.target)
    except ConfigError as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=2) from error

    skipped = skipped.union(settings.skip)
    excluded = (*settings.exclude, *(exclude or ()))
    if min_score is None:
        min_score = settings.min_score

    result = run(config, skipped, excluded)
    if as_json:
        typer.echo(json.dumps(result_to_dict(result), ensure_ascii=True))
    elif as_sarif:
        typer.echo(json.dumps(result_to_sarif(result), ensure_ascii=True))
    else:
        render_report(result, Console())
    if min_score is None:
        failed = bool(result.warnings or result.failures)
    else:
        failed = bool(result.failures) or result.score < min_score
    if failed:
        raise typer.Exit(code=1)
