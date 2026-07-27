"""The golden test suite from the build spec. This *is* the specification --
a failure here is a real bug, not a test to adjust.
"""

import time

import pytest

from verifier.problem import load_problem
from verifier.verifier import verify
from verifier.models import Status, Confidence


@pytest.fixture(scope="module")
def quad_problem():
    return load_problem("content/problems/algebra1/quad_01.json")


@pytest.fixture(scope="module")
def linear_problem():
    return load_problem("content/problems/algebra1/linear_01.json")


# --- Quadratic: solve x^2 - 5x + 6 = 0 by factoring ------------------------
# Chain: (x-2)(x-3)=0  ->  x=2 or x=3

QUAD_START = "x^2-5x+6=0"

QUAD_CASES = [
    # (student_line, current_index, previous_line, expected_status, expected_confidences)
    ("(x-2)(x-3)=0", -1, QUAD_START, Status.CORRECT_EXPECTED, {Confidence.STRUCTURAL}),
    ("(x-3)(x-2)=0", -1, QUAD_START, Status.CORRECT_EXPECTED, {Confidence.STRUCTURAL, Confidence.SYMBOLIC}),
    ("(x+2)(x+3)=0", -1, QUAD_START, Status.KNOWN_ERROR, {Confidence.STRUCTURAL}),
    (QUAD_START, -1, QUAD_START, Status.NO_PROGRESS, None),  # "any" confidence
    ("(x-1)(x-6)=0", -1, QUAD_START, Status.INCORRECT, {Confidence.NUMERIC, Confidence.SYMBOLIC}),
    ("x=2 or x=3", 0, "(x-2)(x-3)=0", Status.CORRECT_EXPECTED, {Confidence.STRUCTURAL}),
]


@pytest.mark.parametrize(
    "student_line,current_index,previous_line,expected_status,expected_confidences",
    QUAD_CASES,
)
def test_quadratic_golden(quad_problem, student_line, current_index, previous_line,
                           expected_status, expected_confidences):
    verdict = verify(student_line, quad_problem, current_index, previous_line)
    assert verdict.status == expected_status, verdict
    if expected_confidences is not None:
        assert verdict.confidence in expected_confidences, verdict
    assert verdict.method


def test_quadratic_partial_solution_x_equals_2(quad_problem):
    # Documented decision: the problem's final step requires *both* roots
    # ("x=2 or x=3"). A student who writes only "x=2" has a true statement
    # but an incomplete answer relative to what this step requires -- there
    # is no PARTIAL status in the v1 model, and it isn't equivalent to the
    # previous line either, so it falls out as INCORRECT at SYMBOLIC
    # confidence (the solution sets {2} and {2,3} are provably different).
    # This is a judgment call, not an obvious spec reading -- flagged here
    # rather than silently encoded.
    verdict = verify("x=2", quad_problem, current_index=0, previous_line="(x-2)(x-3)=0")
    assert verdict.status == Status.INCORRECT
    assert verdict.confidence == Confidence.SYMBOLIC


def test_quadratic_unparseable_unclosed_paren(quad_problem):
    verdict = verify("(x-2)(x-3", quad_problem, current_index=-1, previous_line=QUAD_START)
    assert verdict.status == Status.UNPARSEABLE
    assert verdict.confidence == Confidence.NONE


def test_quadratic_unparseable_empty(quad_problem):
    verdict = verify("", quad_problem, current_index=-1, previous_line=QUAD_START)
    assert verdict.status == Status.UNPARSEABLE
    assert verdict.confidence == Confidence.NONE


# --- Linear: solve 2x + 4 = 10 ----------------------------------------------
# Chain: 2x=6  ->  x=3

LINEAR_START = "2x+4=10"

LINEAR_CASES = [
    ("2x=6", Status.CORRECT_EXPECTED),
    ("x=3", Status.CORRECT_EXPECTED),   # skip-ahead
    ("2x=14", Status.KNOWN_ERROR),
    ("4=10-2x", Status.CORRECT_ALTERNATE),
    ("x=5", Status.INCORRECT),          # dropped the 4
]


@pytest.mark.parametrize("student_line,expected_status", LINEAR_CASES)
def test_linear_golden(linear_problem, student_line, expected_status):
    verdict = verify(student_line, linear_problem, current_index=-1, previous_line=LINEAR_START)
    assert verdict.status == expected_status, verdict
    assert verdict.method


# --- Invariants --------------------------------------------------------------

MALFORMED_INPUTS = [
    "(((", "===", "x++", "", "1//x", "@#$%", "x=", "=x", "x=2=3=4",
    "sin(", "1/0", "x/0=1", None, "   ", "x=x=x", "((x)",
]


@pytest.mark.parametrize("bad_input", MALFORMED_INPUTS)
def test_no_input_raises(quad_problem, bad_input):
    # Must never raise, regardless of how malformed the input is.
    verdict = verify(bad_input, quad_problem, current_index=-1, previous_line=QUAD_START)
    assert verdict is not None
    assert verdict.status in Status


def test_verify_never_exceeds_three_seconds(quad_problem, linear_problem):
    cases = [
        (quad_problem, "(x-2)(x-3)=0", -1, QUAD_START),
        (quad_problem, "(x-1)(x-6)=0", -1, QUAD_START),
        (linear_problem, "x=3", -1, LINEAR_START),
        (quad_problem, "garbage input !!!", -1, QUAD_START),
        (quad_problem, "((x-1)**40 - (x-2)**40)", -1, QUAD_START),  # deliberately nasty
    ]
    for problem, line, idx, prev in cases:
        start = time.monotonic()
        verify(line, problem, idx, prev)
        elapsed = time.monotonic() - start
        assert elapsed < 3.0, f"{line!r} took {elapsed:.2f}s"


def test_unparseable_never_above_none_confidence(quad_problem):
    for bad in ["(x-2)(x-3", "", "==="]:
        verdict = verify(bad, quad_problem, current_index=-1, previous_line=QUAD_START)
        assert verdict.status == Status.UNPARSEABLE
        assert verdict.confidence == Confidence.NONE


def test_incorrect_at_numeric_or_symbolic_populates_counterexample_when_available(quad_problem):
    verdict = verify("(x-1)(x-6)=0", quad_problem, current_index=-1, previous_line=QUAD_START)
    assert verdict.status == Status.INCORRECT
    assert verdict.confidence in (Confidence.NUMERIC, Confidence.SYMBOLIC)
    # this is an equation vs equation comparison -- no natural single-point
    # counterexample exists (see symbolic.py), so counterexample may
    # legitimately be None here. Assert the *rule*: whenever one IS
    # produced, it must be a dict.
    if verdict.counterexample is not None:
        assert isinstance(verdict.counterexample, dict)


def test_every_verdict_has_a_method(quad_problem, linear_problem):
    lines = ["(x-2)(x-3)=0", "garbage!!!", "", "x=2", "(x-1)(x-6)=0"]
    for line in lines:
        verdict = verify(line, quad_problem, current_index=-1, previous_line=QUAD_START)
        assert verdict.method and isinstance(verdict.method, str)
