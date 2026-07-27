"""Tests for the extended content Problem schema (Stage 1, task 1.1).

Written before app/content/schema.py exists, per ground rule 8.
"""
from verifier.problem import ExpectedStep, KnownError
from verifier.verifier import verify


def _build_fixture_quad():
    from app.content.schema import Problem

    chain = [
        ExpectedStep(
            id="factor",
            expr="(x-2)(x-3)=0",
            alternates=["(x-3)(x-2)=0"],
            known_errors=[
                KnownError(
                    expr="(x+2)(x+3)=0",
                    message="Check your signs.",
                )
            ],
            description="Factor the quadratic into two binomials.",
        ),
        ExpectedStep(
            id="solve",
            expr="x=2 or x=3",
            alternates=[],
            known_errors=[],
            description="Apply the zero product property to each factor.",
        ),
    ]
    return Problem(
        id="fixture_quad_01",
        topic_id="quadratics",
        statement="Solve x^2 - 5x + 6 = 0 by factoring.",
        variables=["x"],
        difficulty=1,
        assumptions={"x": {"real": True}},
        chain=chain,
        estimated_minutes=10,
        final_form="solved_for:x",
    )


def test_reuses_verifier_expected_step_and_known_error_types():
    from app.content import schema

    assert schema.ExpectedStep is ExpectedStep
    assert schema.KnownError is KnownError


def test_problem_stores_all_fields():
    problem = _build_fixture_quad()

    assert problem.id == "fixture_quad_01"
    assert problem.topic_id == "quadratics"
    assert problem.difficulty == 1
    assert problem.estimated_minutes == 10
    assert problem.final_form == "solved_for:x"
    # Fields with no authored value yet default to None, never a fabricated value.
    assert problem.statement_latex is None
    assert problem.diagram_id is None
    assert problem.regents_ref is None


def test_to_verifier_problem_is_faithful():
    problem = _build_fixture_quad()
    verifier_problem = problem.to_verifier_problem()

    verdict = verify(
        "(x-2)(x-3)=0", verifier_problem, current_index=-1, previous_line="x^2-5x+6=0"
    )

    assert verdict.status.value == "correct_expected"
    assert verdict.confidence.value == "structural"


def test_content_error_names_file_and_field():
    from app.content.schema import ContentError

    err = ContentError("problems/bad.json", "topic_id", "missing required field")

    assert "problems/bad.json" in str(err)
    assert "topic_id" in str(err)
