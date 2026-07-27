"""Manual test harness: beat on the verifier from a terminal.

    python -m verifier.cli --problem problems/quad_01.json --interactive
"""

import argparse
import sys

from .problem import load_problem
from .verifier import verify
from .models import Status

_ADVANCING_STATUSES = (Status.CORRECT_EXPECTED, Status.CORRECT_ALTERNATE)

_COLUMNS = [
    ("status", 18),
    ("confidence", 12),
    ("method", 26),
    ("parse_echo", 22),
    ("counterexample", 18),
    ("message", 40),
]


def _cell(verdict, field: str) -> str:
    if field == "status":
        return verdict.status.value
    if field == "confidence":
        return verdict.confidence.value
    if field == "method":
        return verdict.method
    if field == "parse_echo":
        return verdict.parse_echo or ""
    if field == "counterexample":
        return str(verdict.counterexample) if verdict.counterexample else ""
    if field == "message":
        return verdict.rubric_message or verdict.detail or ""
    return ""


def print_verdict_table(verdict) -> None:
    header = " | ".join(name.ljust(width) for name, width in _COLUMNS)
    print(header)
    print("-" * len(header))
    row = " | ".join(
        _cell(verdict, name)[:width].ljust(width) for name, width in _COLUMNS
    )
    print(row)


def run_interactive(problem) -> None:
    print(f"Problem: {problem.id}")
    print(problem.statement)
    print(f"Variables: {', '.join(problem.variables)}")
    if problem.final_form:
        print(f"Final form required: {problem.final_form}")
    print("Type a step, or 'quit' to exit.\n")

    current_index = -1
    previous_line = None

    while True:
        try:
            line = input(f"[step {current_index + 2}] > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if line.lower() in ("quit", "exit"):
            break
        if not line:
            continue

        verdict = verify(line, problem, current_index, previous_line)
        print_verdict_table(verdict)
        print()

        previous_line = line
        if verdict.status in _ADVANCING_STATUSES:
            if verdict.matched_index is not None:
                current_index = verdict.matched_index
            else:
                current_index += 1
            if current_index >= len(problem.chain) - 1:
                print("Problem complete.\n")
                break


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Symbolic step verifier CLI")
    parser.add_argument("--problem", required=True, help="path to a problem JSON file")
    parser.add_argument("--interactive", action="store_true", help="run the step-by-step REPL")
    args = parser.parse_args(argv)

    problem = load_problem(args.problem)

    if not args.interactive:
        print(f"Loaded problem '{problem.id}' with {len(problem.chain)} step(s).")
        print("Re-run with --interactive to enter steps.")
        return 0

    run_interactive(problem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
