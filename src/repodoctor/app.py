from collections.abc import Sequence

from repodoctor.checks import evaluate_repository
from repodoctor.config import RepoDoctorConfig
from repodoctor.models import RunResult
from repodoctor.scanner import scan_repository
from repodoctor.scoring import calculate_health_score


def run(
    config: RepoDoctorConfig,
    skip: frozenset[str] = frozenset(),
    exclude: Sequence[str] = (),
) -> RunResult:
    """Scan a repository and return deterministic health results.

    Check ids in ``skip`` are neither evaluated, scored nor reported. Files
    matching a ``.gitignore``-style glob in ``exclude`` are not scanned for secrets.
    """
    snapshot = scan_repository(config.target)
    checks = evaluate_repository(snapshot, skip, exclude)
    return RunResult(
        target=config.target,
        checks=checks,
        score=calculate_health_score(checks),
    )
