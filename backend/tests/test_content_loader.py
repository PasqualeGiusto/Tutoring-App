"""Tests for app/content/loader.py (Stage 1, task 1.2).

Written before the loader exists, per ground rule 8. Fixtures live under
tests/fixtures/content_problems/ -- kept separate from the real authored
corpus under content/problems/ so these tests never depend on, or mutate,
production content.
"""
import json
import shutil
from pathlib import Path

import pytest

from app.content.schema import ContentError

FIXTURES = Path(__file__).parent / "fixtures" / "content_problems"


def test_loads_valid_problem_file():
    from app.content.loader import load_problem_file

    problem = load_problem_file(FIXTURES / "valid.json")

    assert problem.id == "fixture_quad_01"
    assert problem.topic_id == "quadratics"
    assert problem.difficulty == 1
    assert problem.estimated_minutes == 10
    assert problem.final_form == "solved_for:x"
    assert len(problem.chain) == 2
    assert problem.chain[0].known_errors[0].message.startswith("Check your signs")


def test_missing_required_field_names_file_and_field(tmp_path):
    from app.content.loader import load_problem_file

    bad = tmp_path / "missing_topic_id.json"
    bad.write_text(json.dumps({
        "id": "x",
        "statement": "s",
        "difficulty": 1,
        "variables": ["x"],
        "assumptions": {},
        "chain": [{"id": "s1", "expr": "x=1"}],
        "estimated_minutes": 5,
    }))

    with pytest.raises(ContentError) as exc_info:
        load_problem_file(bad)

    assert "topic_id" in str(exc_info.value)
    assert str(bad) in str(exc_info.value)


def test_unrecognized_top_level_key_rejected(tmp_path):
    from app.content.loader import load_problem_file

    bad = tmp_path / "typo_field.json"
    data = json.loads((FIXTURES / "valid.json").read_text())
    data["topi_cid"] = data.pop("topic_id")  # typo'd key
    bad.write_text(json.dumps(data))

    with pytest.raises(ContentError) as exc_info:
        load_problem_file(bad)

    assert "topi_cid" in str(exc_info.value)


def test_missing_chain_step_field_names_step_index(tmp_path):
    from app.content.loader import load_problem_file

    bad = tmp_path / "missing_expr.json"
    data = json.loads((FIXTURES / "valid.json").read_text())
    del data["chain"][1]["expr"]
    bad.write_text(json.dumps(data))

    with pytest.raises(ContentError) as exc_info:
        load_problem_file(bad)

    assert "chain[1]" in str(exc_info.value)
    assert "expr" in str(exc_info.value)


def test_empty_chain_rejected(tmp_path):
    from app.content.loader import load_problem_file

    bad = tmp_path / "empty_chain.json"
    data = json.loads((FIXTURES / "valid.json").read_text())
    data["chain"] = []
    bad.write_text(json.dumps(data))

    with pytest.raises(ContentError) as exc_info:
        load_problem_file(bad)

    assert "chain" in str(exc_info.value)


def test_load_all_problems_builds_id_index_and_skips_drafts(tmp_path):
    from app.content.loader import load_all_problems

    root = tmp_path / "problems"
    root.mkdir()
    shutil.copy(FIXTURES / "valid.json", root / "valid.json")
    drafts = root / "_drafts"
    drafts.mkdir()
    shutil.copy(FIXTURES / "valid.json", drafts / "draft_copy.json")

    registry = load_all_problems(root)

    assert set(registry) == {"fixture_quad_01"}


def test_load_all_problems_pointed_directly_at_a_drafts_dir_still_loads(tmp_path):
    # Reviewing drafts before promotion means running the loader/validator
    # with --root pointed AT _drafts/ itself -- that must not skip
    # everything just because "_drafts" appears in the root's own name.
    from app.content.loader import load_all_problems

    drafts_root = tmp_path / "problems" / "_drafts"
    drafts_root.mkdir(parents=True)
    shutil.copy(FIXTURES / "valid.json", drafts_root / "draft_copy.json")

    registry = load_all_problems(drafts_root)

    assert set(registry) == {"fixture_quad_01"}


def test_duplicate_ids_raise(tmp_path):
    from app.content.loader import load_all_problems

    root = tmp_path / "problems"
    root.mkdir()
    shutil.copy(FIXTURES / "valid.json", root / "one.json")
    shutil.copy(FIXTURES / "valid.json", root / "two.json")

    with pytest.raises(ContentError) as exc_info:
        load_all_problems(root)

    assert "duplicate" in str(exc_info.value).lower()
    assert "fixture_quad_01" in str(exc_info.value)
