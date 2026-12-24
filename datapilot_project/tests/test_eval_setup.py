"""Checks that the evaluation set itself is sound."""
import json

from eval.questions import Q, build_truth, dataset_path
from datapilot.compare import answers_match
from datapilot.profiler import profile_file


def test_30_questions_balanced():
    assert len(Q) == 30
    assert len({q["id"] for q in Q}) == 30
    for ds in ("sales", "titanic", "students"):
        assert sum(q["dataset"] == ds for q in Q) == 10
    for d in ("easy", "medium", "hard"):
        assert sum(q["difficulty"] == d for q in Q) >= 9


def test_reference_code_runs_and_truth_is_self_consistent(tmp_path):
    rows = build_truth(tmp_path / "truth.json")
    assert len(rows) == 30 and all(r["truth"] is not None for r in rows)
    for r in rows:
        assert answers_match(r["truth"], r["truth"], r["ordered"])
    json.loads((tmp_path / "truth.json").read_text())


def test_wrong_answers_are_rejected():
    rows = {q["id"]: q for q in build_truth()}
    assert not answers_match(rows["S1"]["truth"], rows["S1"]["truth"] * 1.5)
    assert not answers_match(rows["T4"]["truth"], {"female": 50.0, "male": 50.0})


def test_profiles_are_compact():
    for ds in ("sales", "titanic", "students"):
        p = profile_file(dataset_path(ds))
        assert "Rows:" in p and len(p) <= 4500
    assert "looks like a date" in profile_file(dataset_path("sales"))
