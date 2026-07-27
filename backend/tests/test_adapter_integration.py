"""Stage 0 acceptance: the verification adapter round-trips a real problem
file end to end -- load from JSON, call verify(), get a real Verdict back.
"""

from app.verification.adapter import verify_step
from verifier.models import Status, Confidence


def test_adapter_round_trips_real_problem_file():
    verdict = verify_step(
        "(x-2)(x-3)=0",
        "content/problems/algebra1/quad_01.json",
        current_index=-1,
        previous_line="x^2-5x+6=0",
    )
    assert verdict.status == Status.CORRECT_EXPECTED
    assert verdict.confidence == Confidence.STRUCTURAL
    assert verdict.method
    assert verdict.parse_echo


def test_adapter_surfaces_known_error_with_rubric_message():
    verdict = verify_step(
        "(x+2)(x+3)=0",
        "content/problems/algebra1/quad_01.json",
        current_index=-1,
        previous_line="x^2-5x+6=0",
    )
    assert verdict.status == Status.KNOWN_ERROR
    assert verdict.rubric_message
