"""Core data model: enums and dataclasses shared across the verifier."""

from enum import Enum
from dataclasses import dataclass, field
from typing import Optional
import sympy as sp


class Confidence(Enum):
    SYMBOLIC = "symbolic"      # CAS-proved. State as fact.
    NUMERIC = "numeric"        # random-point testing. Very high but not proof.
    STRUCTURAL = "structural"  # matched an authored chain entry.
    HEURISTIC = "heuristic"    # partial/uncertain. Hedge the phrasing.
    NONE = "none"              # could not verify.


class Status(Enum):
    CORRECT_EXPECTED = "correct_expected"    # matches the canonical next step
    CORRECT_ALTERNATE = "correct_alternate"  # valid, different route
    NO_PROGRESS = "no_progress"              # equivalent to prior line, no advance
    KNOWN_ERROR = "known_error"              # matches an authored wrong-turn
    INCORRECT = "incorrect"                  # not equivalent to expected state
    WRONG_FORM = "wrong_form"                # right value, wrong shape
    UNPARSEABLE = "unparseable"
    UNKNOWN = "unknown"                      # verifier could not decide


@dataclass
class ParseResult:
    ok: bool
    expr: Optional[sp.Basic]        # Expr or Eq
    is_equation: bool
    echo: str                       # human-readable render of what we parsed
    ambiguities: list = field(default_factory=list)   # list[str]
    error: Optional[str] = None


@dataclass
class Verdict:
    status: Status
    confidence: Confidence
    method: str                     # which checker decided, for debugging
    parse_echo: str                 # always populated when parse succeeded
    counterexample: Optional[dict] = None
    rubric_message: Optional[str] = None
    detail: str = ""
    matched_index: Optional[int] = None  # index in problem.chain matched, if any
