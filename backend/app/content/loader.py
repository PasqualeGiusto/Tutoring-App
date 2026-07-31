"""Content loader: loads and validates every problem JSON file at startup.

Fails loudly with the offending file and field -- no silent defaults for
anything the schema requires. This is distinct from verifier/problem.py's
own load_problem(): that loader builds the verifier's minimal Problem and
is deliberately lenient (it predates this schema); this loader builds the
Stage 1 authoring/runtime superset (app.content.schema.Problem) and is
strict, including rejecting unrecognized keys, so a typo in an authored
field is caught here rather than silently ignored.
"""
from pathlib import Path
from typing import Union

import json

from verifier.problem import ExpectedStep, KnownError
from app.content.schema import ContentError, Problem

DEFAULT_PROBLEMS_ROOT = Path(__file__).resolve().parents[2] / "content" / "problems"

_REQUIRED_TOP_LEVEL = {
    "id", "topic_id", "statement", "difficulty", "variables",
    "assumptions", "chain", "estimated_minutes",
}
_OPTIONAL_TOP_LEVEL = {"statement_latex", "final_form", "diagram_id", "regents_ref"}
_ALL_TOP_LEVEL = _REQUIRED_TOP_LEVEL | _OPTIONAL_TOP_LEVEL

_REQUIRED_STEP = {"id", "expr"}
_OPTIONAL_STEP = {"alternates", "known_errors", "description"}
_ALL_STEP = _REQUIRED_STEP | _OPTIONAL_STEP

_REQUIRED_KNOWN_ERROR = {"expr", "message"}


def _check_keys(data: dict, required: set, allowed: set, path: str, where: str) -> None:
    # Checked before "missing": a typo'd rename (e.g. "topi_cid" for
    # "topic_id") is both an unrecognized key and a missing one -- naming
    # the actual typo is more actionable than reporting its symptom.
    unknown = data.keys() - allowed
    if unknown:
        field = sorted(unknown)[0]
        raise ContentError(path, f"{where}.{field}" if where else field, "unrecognized field")
    missing = required - data.keys()
    if missing:
        field = sorted(missing)[0]
        raise ContentError(path, f"{where}.{field}" if where else field, "missing required field")


def _parse_known_error(ke: dict, path: str, where: str) -> KnownError:
    if not isinstance(ke, dict):
        raise ContentError(path, where, "known_errors entry must be an object")
    _check_keys(ke, _REQUIRED_KNOWN_ERROR, _REQUIRED_KNOWN_ERROR, path, where)
    return KnownError(expr=ke["expr"], message=ke["message"])


def _parse_step(step: dict, index: int, path: str) -> ExpectedStep:
    where = f"chain[{index}]"
    if not isinstance(step, dict):
        raise ContentError(path, where, "chain entry must be an object")
    _check_keys(step, _REQUIRED_STEP, _ALL_STEP, path, where)

    known_errors = [
        _parse_known_error(ke, path, f"{where}.known_errors[{i}]")
        for i, ke in enumerate(step.get("known_errors", []))
    ]
    return ExpectedStep(
        id=step["id"],
        expr=step["expr"],
        alternates=list(step.get("alternates", [])),
        known_errors=known_errors,
        description=step.get("description", ""),
    )


def load_problem_file(path: Union[str, Path]) -> Problem:
    path = Path(path)
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        raise ContentError(str(path), None, f"could not read/parse JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ContentError(str(path), None, "top-level JSON must be an object")

    _check_keys(data, _REQUIRED_TOP_LEVEL, _ALL_TOP_LEVEL, str(path), "")

    if not isinstance(data["difficulty"], int):
        raise ContentError(str(path), "difficulty", "must be an integer")
    if not isinstance(data["estimated_minutes"], int):
        raise ContentError(str(path), "estimated_minutes", "must be an integer")
    if not isinstance(data["variables"], list) or not all(isinstance(v, str) for v in data["variables"]):
        raise ContentError(str(path), "variables", "must be a list of strings")
    if not isinstance(data["assumptions"], dict):
        raise ContentError(str(path), "assumptions", "must be an object")

    chain_raw = data["chain"]
    if not isinstance(chain_raw, list) or not chain_raw:
        raise ContentError(str(path), "chain", "must be a non-empty list")

    chain = [_parse_step(step, i, str(path)) for i, step in enumerate(chain_raw)]

    return Problem(
        id=data["id"],
        topic_id=data["topic_id"],
        statement=data["statement"],
        statement_latex=data.get("statement_latex"),
        difficulty=data["difficulty"],
        variables=list(data["variables"]),
        assumptions=data["assumptions"],
        chain=chain,
        final_form=data.get("final_form"),
        diagram_id=data.get("diagram_id"),
        regents_ref=data.get("regents_ref"),
        estimated_minutes=data["estimated_minutes"],
    )


def load_all_problems(root: Union[str, Path] = DEFAULT_PROBLEMS_ROOT) -> dict:
    problems: dict = {}
    sources: dict = {}
    root = Path(root)
    for path in sorted(root.rglob("*.json")):
        # Skip a _drafts/ subdirectory found while scanning a broader root
        # (e.g. the default content/problems/) -- but not when root itself
        # points directly at _drafts/, which is exactly how drafts get
        # reviewed before promotion.
        if "_drafts" in path.relative_to(root).parts[:-1]:
            continue
        problem = load_problem_file(path)
        if problem.id in problems:
            raise ContentError(
                str(path), "id",
                f"duplicate problem id '{problem.id}' also defined in {sources[problem.id]}",
            )
        problems[problem.id] = problem
        sources[problem.id] = path
    return problems
