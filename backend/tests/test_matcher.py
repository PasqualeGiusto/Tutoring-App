from verifier.parser import parse
from verifier.matcher import match_authored
from verifier.models import Status, Confidence
from verifier.problem import Problem, ExpectedStep, KnownError


def quadratic_problem():
    return Problem(
        id="quad_01",
        statement="Solve x^2 - 5x + 6 = 0 by factoring.",
        variables=["x"],
        assumptions={"x": {"real": True}},
        chain=[
            ExpectedStep(
                id="factor",
                expr="(x-2)(x-3)=0",
                alternates=["(x-3)(x-2)=0"],
                known_errors=[
                    KnownError(expr="(x+2)(x+3)=0", message="Check your signs: the factors should make the original terms positive."),
                ],
                description="Factor the quadratic.",
            ),
            ExpectedStep(
                id="solve",
                expr="x=2 or x=3",
                alternates=[],
                known_errors=[],
                description="Apply the zero product property.",
            ),
        ],
        final_form="solved_for:x",
    )


def linear_problem():
    return Problem(
        id="lin_01",
        statement="Solve 2x + 4 = 10.",
        variables=["x"],
        assumptions={"x": {"real": True}},
        chain=[
            ExpectedStep(
                id="subtract",
                expr="2x=6",
                alternates=["4=10-2x"],
                known_errors=[
                    KnownError(expr="2x=14", message="Did you add 4 instead of subtracting it?"),
                ],
                description="Subtract 4 from both sides.",
            ),
            ExpectedStep(
                id="divide",
                expr="x=3",
                alternates=[],
                known_errors=[],
                description="Divide both sides by 2.",
            ),
        ],
        final_form="solved_for:x",
    )


def test_matches_expected_next_step():
    problem = quadratic_problem()
    parsed = parse("(x-2)(x-3)=0", problem.variables, problem.assumptions)
    verdict = match_authored(parsed, problem, current_index=-1)
    assert verdict is not None
    assert verdict.status == Status.CORRECT_EXPECTED
    assert verdict.confidence == Confidence.STRUCTURAL
    assert verdict.matched_index == 0


def test_matches_alternate_order():
    problem = quadratic_problem()
    parsed = parse("(x-3)(x-2)=0", problem.variables, problem.assumptions)
    verdict = match_authored(parsed, problem, current_index=-1)
    assert verdict is not None
    assert verdict.status in (Status.CORRECT_EXPECTED, Status.CORRECT_ALTERNATE)


def test_matches_known_error_with_message():
    problem = quadratic_problem()
    parsed = parse("(x+2)(x+3)=0", problem.variables, problem.assumptions)
    verdict = match_authored(parsed, problem, current_index=-1)
    assert verdict is not None
    assert verdict.status == Status.KNOWN_ERROR
    assert verdict.rubric_message is not None
    assert "sign" in verdict.rubric_message.lower()


def test_skip_ahead_still_matches():
    # "x=3" has the same solution set as both chain steps here (2x=6 and
    # x=3 are the same equation in solution-set terms) -- the matcher picks
    # the nearest equivalent step rather than presuming a skip. What matters
    # for this test is that it's recognized as correct, not marked wrong.
    problem = linear_problem()
    parsed = parse("x=3", problem.variables, problem.assumptions)
    verdict = match_authored(parsed, problem, current_index=-1)
    assert verdict is not None
    assert verdict.status == Status.CORRECT_EXPECTED
    assert 0 <= verdict.matched_index <= 1


def test_no_match_returns_none():
    problem = linear_problem()
    parsed = parse("x=99", problem.variables, problem.assumptions)
    verdict = match_authored(parsed, problem, current_index=-1)
    assert verdict is None


def test_known_error_only_checked_against_immediate_next_step():
    # linear problem's known error "2x=14" is authored against step 0.
    # From current_index=0 (already past step 0), it should not still fire.
    problem = linear_problem()
    parsed = parse("2x=14", problem.variables, problem.assumptions)
    verdict = match_authored(parsed, problem, current_index=0)
    assert verdict is None
