"""Tests for the content validator (Stage 1, task 1.3):
    python -m app.content.validate

Written before app/content/validate.py exists, per ground rule 8. Every
check re-uses the real verify() cascade rather than reimplementing chain
logic, so these tests exercise the same code path runtime will.
"""
import shutil
from pathlib import Path

from app.content.loader import load_problem_file

FIXTURES = Path(__file__).parent / "fixtures" / "content_problems"
TOPICS_FILE = Path(__file__).parent / "fixtures" / "topics.json"
TOPIC_IDS = {"quadratics"}


def test_valid_problem_passes_every_check():
    from app.content.validate import validate_problem

    problem = load_problem_file(FIXTURES / "valid.json")
    result = validate_problem(problem, TOPIC_IDS)

    assert result.passed, result.failures


def test_broken_chain_step_fails_chain_reachable():
    from app.content.validate import validate_problem

    problem = load_problem_file(FIXTURES / "broken_chain.json")
    result = validate_problem(problem, TOPIC_IDS)

    assert not result.passed
    assert any(f.check == "chain_reachable" for f in result.failures)


def test_known_error_that_is_actually_correct_fails():
    from app.content.validate import validate_problem

    problem = load_problem_file(FIXTURES / "bad_known_error.json")
    result = validate_problem(problem, TOPIC_IDS)

    assert not result.passed
    assert any(f.check == "known_errors_not_correct" for f in result.failures)


def test_bad_alternate_fails():
    from app.content.validate import validate_problem

    problem = load_problem_file(FIXTURES / "bad_alternate.json")
    result = validate_problem(problem, TOPIC_IDS)

    assert not result.passed
    assert any(f.check == "alternates_equivalent" for f in result.failures)


def test_unresolved_topic_and_diagram_both_fail():
    from app.content.validate import validate_problem

    problem = load_problem_file(FIXTURES / "unresolved_refs.json")
    result = validate_problem(problem, TOPIC_IDS)

    checks = {f.check for f in result.failures}
    assert "topic_id_resolves" in checks
    assert "diagram_id_resolves" in checks


def test_validate_all_reports_unloadable_file_as_a_failing_row_not_a_crash(tmp_path):
    from app.content.validate import validate_all

    root = tmp_path / "problems"
    root.mkdir()
    (root / "missing_fields.json").write_text('{"id": "bad", "statement": "s"}')

    results = validate_all(root=root, topics_file=TOPICS_FILE)

    assert len(results) == 1
    assert not results[0].passed
    assert any(f.check == "loadable" for f in results[0].failures)


def test_validate_all_skips_drafts(tmp_path):
    from app.content.validate import validate_all

    root = tmp_path / "problems"
    root.mkdir()
    shutil.copy(FIXTURES / "valid.json", root / "valid.json")
    drafts = root / "_drafts"
    drafts.mkdir()
    shutil.copy(FIXTURES / "broken_chain.json", drafts / "draft.json")

    results = validate_all(root=root, topics_file=TOPICS_FILE)

    assert len(results) == 1
    assert results[0].problem_id == "fixture_quad_01"


def test_validate_all_pointed_directly_at_a_drafts_dir_still_validates(tmp_path):
    # Same fix as the loader's: pointing --root AT _drafts/ (the pre-
    # promotion review workflow) must not skip everything.
    from app.content.validate import validate_all

    drafts_root = tmp_path / "problems" / "_drafts"
    drafts_root.mkdir(parents=True)
    shutil.copy(FIXTURES / "valid.json", drafts_root / "draft_copy.json")

    results = validate_all(root=drafts_root, topics_file=TOPICS_FILE)

    assert len(results) == 1
    assert results[0].problem_id == "fixture_quad_01"


def test_main_exits_nonzero_on_any_failure(tmp_path, capsys):
    from app.content.validate import main

    root = tmp_path / "problems"
    root.mkdir()
    shutil.copy(FIXTURES / "broken_chain.json", root / "broken_chain.json")

    exit_code = main(["--root", str(root), "--topics-file", str(TOPICS_FILE)])

    assert exit_code == 1
    out = capsys.readouterr().out
    assert "fixture_broken_chain" in out
    assert "FAIL" in out


def test_main_exits_zero_when_all_pass(tmp_path, capsys):
    from app.content.validate import main

    root = tmp_path / "problems"
    root.mkdir()
    shutil.copy(FIXTURES / "valid.json", root / "valid.json")

    exit_code = main(["--root", str(root), "--topics-file", str(TOPICS_FILE)])

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "PASS" in out
