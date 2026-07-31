"""Content validator: python -m app.content.validate

For every authored problem, checks:
- every chain step is symbolically reachable from the previous one
- every alternate is equivalent to its parent step
- every known_errors entry is NOT equivalent to the correct step
  (catches authoring mistakes where a "wrong" answer is actually right)
- final_form is satisfied by the last chain entry
- topic_id and diagram_id resolve
- no step takes the verifier longer than 2s

Design note: this deliberately does NOT call verify() to check reachability.
verify(chain[i].expr, problem, current_index=i-1, ...) always reports
CORRECT_EXPECTED, tautologically -- match_authored() checks the submitted
line against problem.chain[current_index + 1], which IS chain[i] itself, so
feeding it chain[i].expr necessarily "matches itself" regardless of whether
chain[i] actually follows from chain[i-1] mathematically. verify() is built
to check "does this line match the authored answer", trusting the chain as
ground truth; it has no way to independently judge whether the chain itself
is internally consistent. So this validator instead checks equivalence
between consecutive chain entries directly, using the same public numeric/
symbolic primitives verify() itself is built on (verifier.parser.parse,
verifier.symbolic.symbolically_equal, verifier.numeric.numerically_equal_
with_counterexample, verifier.form.check_form) -- none of which are
verify()'s public interface, so ground rule 3 isn't in play here.
"""
import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from verifier.parser import parse
from verifier.symbolic import symbolically_equal
from verifier.numeric import numerically_equal_with_counterexample
from verifier.form import check_form
from app.content.loader import DEFAULT_PROBLEMS_ROOT, load_problem_file
from app.content.schema import ContentError, Problem

DEFAULT_TOPICS_FILE = Path(__file__).resolve().parents[2] / "content" / "topics.json"
DEFAULT_DIAGRAMS_ROOT = Path(__file__).resolve().parents[2] / "content" / "diagrams"

STEP_TIME_BUDGET_SECONDS = 2.0


@dataclass
class CheckFailure:
    check: str
    detail: str


@dataclass
class ValidationResult:
    problem_id: str
    failures: list = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def _load_topic_ids(topics_file: Path) -> set:
    if not topics_file.exists():
        return set()
    with open(topics_file) as f:
        return set(json.load(f))


def _equivalent(parsed_a, parsed_b, problem, timeout: float):
    """(bool_or_None, counterexample_or_None).

    Mirrors verify()'s own numeric-then-symbolic dispatch (see the module
    docstring) but is implemented independently against the verifier's
    public primitives, rather than importing verify()'s private helper.
    """
    if not parsed_a.ok or not parsed_b.ok:
        return None, None

    counterexample = None
    if not parsed_a.is_equation and not parsed_b.is_equation:
        num_result, counterexample = numerically_equal_with_counterexample(
            parsed_a.expr, parsed_b.expr, problem.variables
        )
        if num_result is False:
            return False, counterexample

    sym_result = symbolically_equal(
        parsed_a.expr, parsed_b.expr, problem.variables, timeout=timeout
    )
    if sym_result is True:
        return True, None
    if sym_result is False:
        return False, counterexample
    return None, None


def validate_problem(
    problem: Problem,
    topic_ids: set,
    diagrams_root: Path = DEFAULT_DIAGRAMS_ROOT,
) -> ValidationResult:
    result = ValidationResult(problem_id=problem.id)

    if problem.topic_id not in topic_ids:
        result.failures.append(CheckFailure(
            "topic_id_resolves",
            f"topic_id '{problem.topic_id}' not found in {DEFAULT_TOPICS_FILE.name}",
        ))

    if problem.diagram_id is not None:
        diagram_path = Path(diagrams_root) / f"{problem.diagram_id}.svg"
        if not diagram_path.exists():
            result.failures.append(CheckFailure(
                "diagram_id_resolves",
                f"diagram_id '{problem.diagram_id}' has no file at {diagram_path}",
            ))

    previous_expr_str = None
    final_parsed = None

    for i, step in enumerate(problem.chain):
        parsed_step = parse(step.expr, problem.variables, problem.assumptions)

        if not parsed_step.ok:
            result.failures.append(CheckFailure(
                "chain_reachable", f"chain[{i}] '{step.id}' does not parse: {parsed_step.error}",
            ))
        else:
            if i > 0:
                parsed_prev = parse(previous_expr_str, problem.variables, problem.assumptions)
                start = time.perf_counter()
                equivalent, counterexample = _equivalent(
                    parsed_prev, parsed_step, problem, timeout=STEP_TIME_BUDGET_SECONDS
                )
                elapsed = time.perf_counter() - start

                if equivalent is not True:
                    detail = f"chain[{i}] '{step.id}' not confirmed reachable from the previous step"
                    if counterexample:
                        detail += f" (counterexample: {counterexample})"
                    result.failures.append(CheckFailure("chain_reachable", detail))
                if elapsed > STEP_TIME_BUDGET_SECONDS:
                    result.failures.append(CheckFailure(
                        "timing", f"chain[{i}] '{step.id}' took {elapsed:.2f}s (budget {STEP_TIME_BUDGET_SECONDS}s)",
                    ))

            for alt in step.alternates:
                parsed_alt = parse(alt, problem.variables, problem.assumptions)
                equivalent, _ = _equivalent(parsed_alt, parsed_step, problem, timeout=STEP_TIME_BUDGET_SECONDS)
                if equivalent is not True:
                    result.failures.append(CheckFailure(
                        "alternates_equivalent",
                        f"chain[{i}] '{step.id}' alternate '{alt}' not confirmed equivalent to the parent step",
                    ))

            for ke in step.known_errors:
                parsed_ke = parse(ke.expr, problem.variables, problem.assumptions)
                equivalent, _ = _equivalent(parsed_ke, parsed_step, problem, timeout=STEP_TIME_BUDGET_SECONDS)
                if equivalent is True:
                    result.failures.append(CheckFailure(
                        "known_errors_not_correct",
                        f"chain[{i}] '{step.id}' known_error '{ke.expr}' verifies as equivalent to the correct step",
                    ))

            final_parsed = parsed_step

        previous_expr_str = step.expr

    if final_parsed is not None and problem.final_form:
        form_ok = check_form(final_parsed.expr, problem.final_form)
        if form_ok is False:
            result.failures.append(CheckFailure(
                "final_form_satisfied",
                f"final step does not satisfy required final_form '{problem.final_form}'",
            ))

    return result


def validate_all(
    root: Path = DEFAULT_PROBLEMS_ROOT,
    topics_file: Path = DEFAULT_TOPICS_FILE,
    diagrams_root: Path = DEFAULT_DIAGRAMS_ROOT,
) -> list:
    topic_ids = _load_topic_ids(Path(topics_file))
    root = Path(root)
    results = []
    for path in sorted(root.rglob("*.json")):
        # See loader.py's load_all_problems for why this checks the path
        # relative to root, not path.parts directly.
        if "_drafts" in path.relative_to(root).parts[:-1]:
            continue
        try:
            problem = load_problem_file(path)
        except ContentError as exc:
            # A file that doesn't even load is still a result row, not a
            # crash -- e.g. the legacy pre-Stage-1 corpus predates this
            # schema's required fields and is expected to show up here.
            results.append(ValidationResult(
                problem_id=path.stem,
                failures=[CheckFailure("loadable", str(exc))],
            ))
            continue
        results.append(validate_problem(problem, topic_ids, diagrams_root))
    return results


_COLUMNS = [("problem_id", 28), ("status", 6), ("failed_checks", 60)]


def print_table(results: list) -> None:
    header = " | ".join(name.ljust(width) for name, width in _COLUMNS)
    print(header)
    print("-" * len(header))
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        checks = "; ".join(sorted({f.check for f in r.failures}))
        row = [
            r.problem_id[:_COLUMNS[0][1]].ljust(_COLUMNS[0][1]),
            status.ljust(_COLUMNS[1][1]),
            checks,
        ]
        print(" | ".join(row))
    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} passed")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate authored problem content")
    parser.add_argument("--root", default=str(DEFAULT_PROBLEMS_ROOT))
    parser.add_argument("--topics-file", default=str(DEFAULT_TOPICS_FILE))
    parser.add_argument("--diagrams-root", default=str(DEFAULT_DIAGRAMS_ROOT))
    args = parser.parse_args(argv)

    results = validate_all(
        root=Path(args.root),
        topics_file=Path(args.topics_file),
        diagrams_root=Path(args.diagrams_root),
    )
    print_table(results)
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
