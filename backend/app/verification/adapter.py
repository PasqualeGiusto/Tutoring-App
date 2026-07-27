"""Thin adapter over verifier/: load a Problem from JSON and call verify().

Intentionally minimal. Stage 1's content loader will replace this raw
file-path lookup with a validated, id-indexed registry -- nothing here
should grow verifier-specific logic. If a downstream stage needs something
verify() doesn't expose, that's a stop-and-ask, not a workaround here.
"""

from pathlib import Path
from typing import Optional, Union

from verifier.problem import load_problem
from verifier.verifier import verify
from verifier.models import Verdict


def verify_step(
    student_line: str,
    problem_path: Union[str, Path],
    current_index: int,
    previous_line: Optional[str] = None,
) -> Verdict:
    problem = load_problem(str(problem_path))
    return verify(student_line, problem, current_index, previous_line)
