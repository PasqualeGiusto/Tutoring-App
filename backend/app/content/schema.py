"""Extended Problem schema: the authoring/runtime superset of verifier.problem.Problem.

Reuses ExpectedStep and KnownError from verifier/ unchanged -- those are
exactly the "step" shape the build plan's `chain: list[ExpectedStep]` refers
to, and redefining them here would create two same-named but different
"step" types. Problem adds the fields runtime and authoring need
(topic_id, difficulty, diagram_id, regents_ref, estimated_minutes,
statement_latex) that verify() itself never looks at.

verifier/ must not be restructured and its public interface --
verify(student_line, problem, current_index, previous_line) -- must not
change without stopping to ask. to_verifier_problem() is the one explicit
seam between this schema and that interface, so if the verifier's Problem
ever needs a new field, this is the only place that has to change.
"""
from dataclasses import dataclass
from typing import Optional

from verifier.problem import ExpectedStep, KnownError, Problem as VerifierProblem

__all__ = ["ExpectedStep", "KnownError", "Problem", "ContentError"]


class ContentError(Exception):
    """Raised by the loader/validator with enough context to fix the file."""

    def __init__(self, path: str, field: Optional[str], message: str):
        self.path = path
        self.field = field
        detail = f"{path}: {message}"
        if field:
            detail += f" [field: {field}]"
        super().__init__(detail)


@dataclass
class Problem:
    id: str
    topic_id: str
    statement: str
    variables: list
    difficulty: int
    assumptions: dict
    chain: list
    estimated_minutes: int
    statement_latex: Optional[str] = None
    final_form: Optional[str] = None
    diagram_id: Optional[str] = None
    regents_ref: Optional[str] = None

    def to_verifier_problem(self) -> VerifierProblem:
        return VerifierProblem(
            id=self.id,
            statement=self.statement,
            variables=self.variables,
            assumptions=self.assumptions,
            chain=self.chain,
            final_form=self.final_form,
        )
