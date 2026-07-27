"""The cascade: parse -> match_authored -> numeric_check -> symbolic_check -> escalate.

Cheapest and most certain first, short-circuiting on the first checker that
can decide. progress_check and form_check run as a post-pass on top of any
"correct" verdict. Every returned Verdict names the checker that decided it.
"""

import time
from typing import Optional

from .models import Verdict, Status, Confidence, ParseResult
from .parser import parse
from .matcher import match_authored
from .numeric import numerically_equal_with_counterexample
from .symbolic import symbolically_equal, DEFAULT_TIMEOUT
from .form import check_form

# Hard wall-clock budget for a single verify() call (invariant: never > 3s).
# Leaves headroom under the cap for parsing/bookkeeping overhead around the
# timeout-bounded symbolic calls.
WALL_CLOCK_BUDGET = 2.7


def _remaining(deadline: float, cap: float = DEFAULT_TIMEOUT) -> float:
    return max(0.0, min(cap, deadline - time.monotonic()))


def escalate(parsed: ParseResult, problem, current_index: int) -> Verdict:
    """Stub for a future CAS/Z3/Wolfram/LLM-judge backend.

    v1 never calls out to anything here -- it just admits it doesn't know.
    """
    return Verdict(
        status=Status.UNKNOWN,
        confidence=Confidence.NONE,
        method="escalate:stub",
        parse_echo=parsed.echo,
        detail="No further verification available in v1.",
    )


def _equivalent_expr_or_eq(parsed: ParseResult, other: ParseResult, problem, deadline: float):
    """Returns (bool_or_None, counterexample_or_None, method_str)."""
    if not other.ok:
        return None, None, "none"

    if not parsed.is_equation and not other.is_equation:
        num_result, counterexample = numerically_equal_with_counterexample(
            parsed.expr, other.expr, problem.variables
        )
        if num_result is False:
            return False, counterexample, "numeric_check"

    sym_result = symbolically_equal(
        parsed.expr, other.expr, variables=problem.variables,
        timeout=_remaining(deadline),
    )
    if sym_result is not None:
        counterexample = None
        if sym_result is False and not parsed.is_equation and not other.is_equation:
            _, counterexample = numerically_equal_with_counterexample(
                parsed.expr, other.expr, problem.variables
            )
        return sym_result, counterexample, "symbolic_check"

    return None, None, "none"


def _progress_check(verdict: Verdict, parsed: ParseResult, previous_line: Optional[str],
                     problem, deadline: float) -> Verdict:
    """Flag a correct-but-stagnant line: the student restated the previous
    line rather than transforming it.

    Deliberately uses structural equality (parsed.expr == prev_parsed.expr)
    rather than the deep equivalence helpers used elsewhere. Solveset/
    simplify-based equivalence can't do this job: every valid step in a
    solve chain is, by construction, mathematically equivalent to the line
    before it (that's what makes it valid) -- e.g. "(x-2)(x-3)=0" has the
    *same solution set* as "x^2-5x+6=0", but factoring is real progress,
    not a restatement. Structural equality only fires when the parsed form
    genuinely didn't change (verbatim repeats, or trivial reorderings that
    sympy already canonicalizes at parse time).
    """
    if previous_line is None:
        return verdict
    if verdict.status not in (Status.CORRECT_EXPECTED, Status.CORRECT_ALTERNATE):
        return verdict

    prev_parsed = parse(previous_line, problem.variables, problem.assumptions)
    if not prev_parsed.ok:
        return verdict
    if parsed.is_equation != prev_parsed.is_equation:
        return verdict

    try:
        same = parsed.expr == prev_parsed.expr
    except Exception:
        same = False

    if same:
        verdict.status = Status.NO_PROGRESS
        verdict.detail = (verdict.detail + " -- but identical to the previous line, no progress made").strip()
        verdict.method = verdict.method + "+progress_check"
    return verdict


def _form_check(verdict: Verdict, parsed: ParseResult, problem) -> Verdict:
    if problem.final_form is None:
        return verdict
    if verdict.status not in (Status.CORRECT_EXPECTED, Status.CORRECT_ALTERNATE):
        return verdict
    is_final_step = (
        verdict.matched_index is not None
        and verdict.matched_index == len(problem.chain) - 1
    )
    if not is_final_step:
        return verdict

    result = check_form(parsed.expr, problem.final_form)
    if result is False:
        verdict.status = Status.WRONG_FORM
        verdict.confidence = (
            Confidence.HEURISTIC if problem.final_form == "simplified" else verdict.confidence
        )
        verdict.detail = (verdict.detail + f" -- not in required form: {problem.final_form}").strip()
        verdict.method = verdict.method + "+form_check"
    return verdict


def verify(student_line: str, problem, current_index: int,
           previous_line: Optional[str] = None) -> Verdict:
    deadline = time.monotonic() + WALL_CLOCK_BUDGET

    parsed = parse(student_line, problem.variables, problem.assumptions)
    if not parsed.ok:
        return Verdict(
            status=Status.UNPARSEABLE,
            confidence=Confidence.NONE,
            method="parser",
            parse_echo="",
            detail=parsed.error or "could not parse input",
        )

    verdict = match_authored(parsed, problem, current_index)

    if verdict is None:
        next_idx = current_index + 1
        if next_idx >= len(problem.chain):
            verdict = Verdict(
                status=Status.UNKNOWN,
                confidence=Confidence.NONE,
                method="verifier:no_next_step",
                parse_echo=parsed.echo,
                detail="No authored step remains to check this line against.",
            )
        else:
            expected = problem.chain[next_idx]
            expected_parsed = parse(expected.expr, problem.variables, problem.assumptions)
            result, counterexample, method = _equivalent_expr_or_eq(
                parsed, expected_parsed, problem, deadline
            )

            if result is True:
                verdict = Verdict(
                    status=Status.CORRECT_ALTERNATE,
                    confidence=Confidence.NUMERIC if method == "numeric_check" else Confidence.SYMBOLIC,
                    method=method,
                    parse_echo=parsed.echo,
                    matched_index=next_idx,
                    detail=f"equivalent to expected step '{expected.id}', but not an authored form",
                )
            elif result is False:
                verdict = Verdict(
                    status=Status.INCORRECT,
                    confidence=Confidence.NUMERIC if method == "numeric_check" else Confidence.SYMBOLIC,
                    method=method,
                    parse_echo=parsed.echo,
                    counterexample=counterexample,
                    detail=f"not equivalent to expected step '{expected.id}'",
                )
            else:
                verdict = escalate(parsed, problem, current_index)

    verdict.parse_echo = parsed.echo
    verdict = _progress_check(verdict, parsed, previous_line, problem, deadline)
    verdict = _form_check(verdict, parsed, problem)

    return verdict
