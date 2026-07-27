"""Match a parsed student line against a problem's authored chain.

Cheapest-and-most-certain-first: this runs before any general numeric/
symbolic check against "the" expected state.

Deliberately uses *structural* equality (the parsed sympy objects, after
sympy's own automatic canonicalization -- Add/Mul argument sorting, like-term
combination -- but nothing beyond that: no expand, no solveset) rather than
the deep equivalence helpers used elsewhere. This is not a shortcut, it's
required for correctness here: for a single-variable equation, *every* valid
step of a solve chain shares the same solution set as the final answer --
that's what makes it valid. Solveset-equivalence therefore can't tell "wrote
exactly the expected line" apart from "wrote a wildly different-looking but
equally valid rearrangement" -- everything would match the nearest step.
Structural equality only fires on the literal authored form (or a sympy-
canonical variant of it, e.g. reordered factors); anything else -- including
a mathematically valid rearrangement the author didn't anticipate -- falls
through to the verifier's numeric/symbolic fallback layer instead, which is
exactly what should decide it (at NUMERIC/SYMBOLIC confidence, not
STRUCTURAL, since it wasn't a match against authored data).

Returns None (not a verdict) when nothing in the chain matches, so the
caller's cascade can fall through to numeric_check / symbolic_check against
the immediate next step.
"""

from typing import Optional

from .models import Verdict, Status, Confidence, ParseResult
from .parser import parse

DEFAULT_WINDOW = 3


def _parse_candidate(candidate_str: str, problem) -> ParseResult:
    return parse(candidate_str, problem.variables, problem.assumptions)


def _structurally_equal(parsed: ParseResult, candidate_str: str, problem) -> bool:
    cand = _parse_candidate(candidate_str, problem)
    if not cand.ok:
        return False
    if parsed.is_equation != cand.is_equation:
        return False
    try:
        return parsed.expr == cand.expr
    except Exception:
        return False


def match_authored(parsed: ParseResult, problem, current_index: int,
                    window: int = DEFAULT_WINDOW) -> Optional[Verdict]:
    if not parsed.ok:
        return None

    next_idx = current_index + 1
    if next_idx >= len(problem.chain):
        return None

    last_idx = min(next_idx + window - 1, len(problem.chain) - 1)

    # 1. matches an expected next step (possibly several ahead -- skip-ahead)
    for step_idx in range(next_idx, last_idx + 1):
        step = problem.chain[step_idx]
        if _structurally_equal(parsed, step.expr, problem):
            return Verdict(
                status=Status.CORRECT_EXPECTED,
                confidence=Confidence.STRUCTURAL,
                method="matcher:expected_step",
                parse_echo=parsed.echo,
                matched_index=step_idx,
                detail=(
                    f"matches expected step '{step.id}'"
                    + (" (skip-ahead)" if step_idx != next_idx else "")
                ),
            )

    # 2. matches an alternate form of some step in the window
    for step_idx in range(next_idx, last_idx + 1):
        step = problem.chain[step_idx]
        for alt in step.alternates:
            if _structurally_equal(parsed, alt, problem):
                return Verdict(
                    status=Status.CORRECT_ALTERNATE,
                    confidence=Confidence.STRUCTURAL,
                    method="matcher:alternate",
                    parse_echo=parsed.echo,
                    matched_index=step_idx,
                    detail=(
                        f"matches an alternate form of step '{step.id}'"
                        + (" (skip-ahead)" if step_idx != next_idx else "")
                    ),
                )

    # 3. matches a known wrong-turn authored against the immediate next step
    next_step = problem.chain[next_idx]
    for ke in next_step.known_errors:
        if _structurally_equal(parsed, ke.expr, problem):
            return Verdict(
                status=Status.KNOWN_ERROR,
                confidence=Confidence.STRUCTURAL,
                method="matcher:known_error",
                parse_echo=parsed.echo,
                matched_index=next_idx,
                rubric_message=ke.message,
                detail=f"matches known error for step '{next_step.id}'",
            )

    return None
