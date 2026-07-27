"""Problem schema: authored data describing a problem's canonical solution chain."""

from dataclasses import dataclass, field
from typing import Optional
import json


@dataclass
class KnownError:
    expr: str                       # the wrong line students commonly write
    message: str                    # authored feedback (do not generate this)


@dataclass
class ExpectedStep:
    id: str
    expr: str                       # canonical form of the state after this step
    alternates: list = field(default_factory=list)      # list[str]
    known_errors: list = field(default_factory=list)    # list[KnownError]
    description: str = ""


@dataclass
class Problem:
    id: str
    statement: str
    variables: list                 # list[str]
    assumptions: dict = field(default_factory=dict)   # e.g. {"x": {"real": True}}
    chain: list = field(default_factory=list)          # list[ExpectedStep]
    final_form: Optional[str] = None  # "factored" | "solved_for:x" | "simplified" | None


def load_problem(path: str) -> Problem:
    with open(path, "r") as f:
        data = json.load(f)

    chain = []
    for step in data.get("chain", []):
        known_errors = [KnownError(**ke) for ke in step.get("known_errors", [])]
        chain.append(ExpectedStep(
            id=step["id"],
            expr=step["expr"],
            alternates=step.get("alternates", []),
            known_errors=known_errors,
            description=step.get("description", ""),
        ))

    return Problem(
        id=data["id"],
        statement=data["statement"],
        variables=data["variables"],
        assumptions=data.get("assumptions", {}),
        chain=chain,
        final_form=data.get("final_form"),
    )
