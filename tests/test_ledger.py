"""The ledger: one JSON row per call, appended as it returns, never rewritten."""

import json

from movedby.answers import ChoiceAnswer, NoulAnswer, Refusal, ScoreAnswer, decode, encode
from movedby.ledger import answered, append, load, spent, todo
from movedby.result import Err, Ok

ANSWERS = {
    "a": NoulAnswer(0.4),
    "b": ChoiceAnswer({"x": 0.3, "y": 0.7}, choice="y", confidence=0.5),
    "c": ScoreAnswer({"0": 0.2, "1": 0.8}, score=0.8, confidence=None),
    "d": Refusal("policy"),
}


def test_answers_survive_a_trip_through_json():
    assert decode(json.loads(json.dumps(encode(ANSWERS)))) == Ok(ANSWERS)


def test_decoding_an_unknown_kind_is_an_err():
    assert isinstance(decode({"a": {"kind": "essay"}}), Err)


def test_a_missing_ledger_is_an_empty_one(tmp_path):
    assert load(tmp_path / "none.jsonl") == Ok([])


def test_rows_are_appended_and_read_back(tmp_path):
    path = tmp_path / "ledger.jsonl"
    assert append(path, {"key": "k1", "error": None}) == Ok(None)
    assert append(path, {"key": "k2", "error": "jev: HTTP 500"}) == Ok(None)
    assert load(path) == Ok([{"key": "k1", "error": None}, {"key": "k2", "error": "jev: HTTP 500"}])


def test_a_broken_line_is_an_err_naming_it(tmp_path):
    path = tmp_path / "ledger.jsonl"
    path.write_text('{"key": "k1", "error": null}\nnot json\n')
    result = load(path)
    assert isinstance(result, Err)
    assert "line 2" in result.error


def test_todo_leaves_out_what_has_an_answer_and_by_default_what_failed():
    rows = [{"key": "ok", "error": None}, {"key": "bad", "error": "HTTP 500"}]
    assert todo(["ok", "bad", "new"], rows) == ["new"]
    assert todo(["ok", "bad", "new"], rows, retry_failed=True) == ["bad", "new"]


def test_a_later_answer_counts_and_every_row_is_spent():
    rows = [{"key": "k", "error": "timeout"}, {"key": "k", "error": None}, {"key": "j", "error": None}]
    assert set(answered(rows)) == {"k", "j"}
    assert spent(rows) == 3
