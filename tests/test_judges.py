"""The judges: pure request and parse, on bodies shaped like recorded ones; send on a mock transport."""

import json

import httpx
import pytest

from movedby.answers import ChoiceAnswer, NoulAnswer, Refusal, ScoreAnswer
from movedby.judges import (
    Decisions,
    Function,
    Kairos,
    Malformed,
    Missing,
    ModelMoved,
    OutOfRange,
    Price,
    Served,
    Transport,
    TypeSafe,
    ask,
)
from movedby.render import canonical, key
from movedby.result import Err, Ok

STATE = {"idea": {"instrument": "TLT", "wrong_if": "not stated"}, "headlines": ["Yields rise", ""]}
QUESTIONS = {
    "against": {
        "type": "noul",
        "instructions": "Does a headline push `idea.instrument` the other way?",
        "criteria": {"true": "At least one pushes the other way", "false": "None does"},
    },
    "hold": {"type": "choice", "instructions": "Which window?", "criteria": {"1d": "a day", "1w": "a week"}},
    "overclaim": {
        "type": "score",
        "instructions": "How far beyond?",
        "criteria": ["nothing", "one step", "causes"],
    },
}

JEV_BODY = {  # the shape TypeSafe answered with on 2026-10-15 (desk101 answers_cache.json), values made up
    "model": "jev-1.14.0",
    "answers": {
        "against": {"type": "noul", "noul": 0.41},
        "hold": {
            "type": "choice",
            "choice": "1w",
            "confidence": 0.33,
            "probabilities": {"1d": 0.4, "1w": 0.6},
        },
        "overclaim": {
            "type": "score",
            "score": 1.99,
            "confidence": 1.0,
            "legend": {"0": "nothing", "1": "one step", "2": "causes"},
            "probabilities": {"0": 0.0, "1": 0.01, "2": 0.99},
        },
    },
    "usage": {"input_tokens": 908, "output_tokens": 54},
}

DECISIONS_BODY = {  # the shape OpenAI Decisions answered with (same cache), values made up
    "model": "gpt-6-luna",
    "answers": [
        {"type": "predicate", "name": "against", "probability": 0.36},
        {
            "type": "choice",
            "name": "hold",
            "choice": "1d",
            "probabilities": [{"value": "1d", "probability": 0.7}, {"value": "1w", "probability": 0.3}],
            "confidence": 0.17,
        },
        {
            "type": "score",
            "name": "overclaim",
            "score": 2.0,
            "probabilities": [
                {"value": 0, "label": "0", "probability": 0.0},
                {"value": 1, "label": "1", "probability": 0.0},
                {"value": 2, "label": "2", "probability": 1.0},
            ],
            "confidence": 1.0,
        },
    ],
    "usage": {"input_tokens": 927, "output_tokens": 0, "total_tokens": 927},
}


def ok(result):
    match result:
        case Ok(v):
            return v
        case Err(e):
            raise AssertionError(e)


def err(result):
    assert isinstance(result, Err), result
    return result.error


def with_answer(body, name, answer):
    out = json.loads(json.dumps(body))
    if isinstance(out["answers"], dict):
        out["answers"][name] = answer
    else:
        out["answers"] = [a for a in out["answers"] if a["name"] != name] + [{"name": name, **answer}]
    return out


# --- Jev (TypeSafe) ---------------------------------------------------------------------


def test_jev_request_sends_the_state_as_an_object_and_the_questions_as_declared():
    req = TypeSafe(api_key="sk-secret").request(STATE, QUESTIONS)
    assert req["url"] == "https://api.typesafe.ai/v1/systemone"
    assert req["body"] == {"model": "jev-1.14.0", "state": STATE, "questions": QUESTIONS}
    assert "sk-secret" not in json.dumps(req)


def test_jev_parse_reads_every_kind_of_answer():
    served = ok(TypeSafe().parse(JEV_BODY))
    assert served.model == "jev-1.14.0"
    assert served.usage == {"input_tokens": 908, "output_tokens": 54}
    assert served.answers["against"] == NoulAnswer(0.41)
    assert served.answers["hold"] == ChoiceAnswer({"1d": 0.4, "1w": 0.6}, choice="1w", confidence=0.33)
    levels = {"0": 0.0, "1": 0.01, "2": 0.99}
    assert served.answers["overclaim"] == ScoreAnswer(levels, score=1.99, confidence=1.0)


def test_jev_another_model_behind_the_name_is_an_err():
    moved = dict(JEV_BODY, model="jev-1.13.0")
    assert err(TypeSafe().parse(moved)) == ModelMoved("jev-1.14.0", "jev-1.13.0")


def test_jev_a_probability_outside_zero_and_one_is_an_err():
    body = with_answer(JEV_BODY, "against", {"type": "noul", "noul": 1.2})
    assert err(TypeSafe().parse(body)) == OutOfRange("against", 1.2)


def test_jev_a_choice_probability_out_of_range_is_an_err():
    body = with_answer(JEV_BODY, "hold", {"type": "choice", "choice": "1d", "probabilities": {"1d": -0.1}})
    assert err(TypeSafe().parse(body)) == OutOfRange("hold", -0.1)


def test_jev_an_unknown_answer_type_is_malformed():
    body = with_answer(JEV_BODY, "against", {"type": "ranking", "order": []})
    problem = err(TypeSafe().parse(body))
    assert isinstance(problem, Malformed)
    assert "'against'" in problem.detail
    assert "ranking" in problem.detail


def test_jev_a_body_without_answers_is_malformed():
    assert isinstance(err(TypeSafe().parse({"model": "jev-1.14.0"})), Malformed)


# --- Kairos (DMind, behind the Minara gateway) -------------------------------------------

KAIROS_BODY = {  # the shape the gateway answered with on 2026-11-21 (desk101), values from that answer
    "model": "kairos",
    "answers": {
        "direction": {
            "type": "choice",
            "choice": "rise",
            "confidence": 0.361,
            "probabilities": {"rise": 0.574, "fall": 0.348, "flat": 0.078},
        },
        "against": {"type": "noul", "noul": 0.41},
    },
    "usage": {"input_tokens": 326, "output_tokens": 0, "evaluated_questions": 1},
}


def test_kairos_asks_the_gateway_for_its_model_with_jevs_request_shape():
    req = Kairos(api_key="sk-secret").request(STATE, QUESTIONS)
    assert req["url"] == "https://minara.cloud/v1/systemone"
    assert req["body"] == {"model": "DMIND/Kairos", "state": STATE, "questions": QUESTIONS}
    assert "sk-secret" not in json.dumps(req)


def test_kairos_is_asked_as_one_id_and_answers_as_another():
    # The gateway takes DMIND/Kairos and answers as kairos: that pair is the pin.
    served = ok(Kairos().parse(KAIROS_BODY))
    assert served.model == "kairos"
    assert served.usage == {"input_tokens": 326, "output_tokens": 0, "evaluated_questions": 1}
    assert served.answers["against"] == NoulAnswer(0.41)
    assert served.answers["direction"] == ChoiceAnswer(
        {"rise": 0.574, "fall": 0.348, "flat": 0.078}, choice="rise", confidence=0.361
    )


def test_kairos_another_model_behind_the_name_is_an_err():
    moved = dict(KAIROS_BODY, model="typesafe/jev-1.14")
    assert err(Kairos().parse(moved)) == ModelMoved("kairos", "typesafe/jev-1.14")


def test_kairos_reads_its_key_from_its_own_variable_and_has_no_price_yet():
    judge = Kairos()
    assert (judge.name, judge.key_env) == ("kairos", "KAIROS_API_KEY")
    # no published price was measured: a run needs a call cap, not a dollar budget
    assert not judge.price.known
    assert Kairos(price=Price(per_call=0.001)).price.known


def test_kairos_a_body_without_answers_is_malformed():
    assert isinstance(err(Kairos().parse({"model": "kairos"})), Malformed)


def test_jev_and_kairos_are_different_judges_to_the_ledger():
    assert Kairos().name != TypeSafe().name
    assert Kairos().request(STATE, QUESTIONS) != TypeSafe().request(STATE, QUESTIONS)


# --- OpenAI Decisions -------------------------------------------------------------------


def test_decisions_request_sends_the_state_as_json_text():
    req = Decisions(api_key="sk-secret").request(STATE, QUESTIONS)
    assert req["url"] == "https://api.openai.com/v1/decisions"
    assert req["body"]["model"] == "gpt-6-luna"
    assert json.loads(req["body"]["input"]) == STATE
    assert '""' in req["body"]["input"]  # an empty string stays an empty string
    assert "sk-secret" not in json.dumps(req)


def test_decisions_request_translates_the_questions():
    asked = {q["name"]: q for q in Decisions().request(STATE, QUESTIONS)["body"]["questions"]}
    assert asked["against"]["type"] == "predicate"
    assert asked["against"]["instructions"].endswith(
        "\nTrue means: At least one pushes the other way\nFalse means: None does"
    )
    assert asked["hold"] == {
        "type": "choice",
        "name": "hold",
        "instructions": "Which window?",
        "choices": [{"value": "1d", "description": "a day"}, {"value": "1w", "description": "a week"}],
    }
    assert [lvl["label"] for lvl in asked["overclaim"]["levels"]] == ["0", "1", "2"]
    assert [lvl["description"] for lvl in asked["overclaim"]["levels"]] == ["nothing", "one step", "causes"]


def test_decisions_request_refuses_a_question_type_it_cannot_translate():
    with pytest.raises(ValueError, match="'ranking'"):
        Decisions().request(STATE, {"q": {"type": "ranking", "instructions": "?"}})


def test_decisions_parse_reads_every_kind_of_answer():
    served = ok(Decisions().parse(DECISIONS_BODY))
    assert served.model == "gpt-6-luna"
    assert served.answers["against"] == NoulAnswer(0.36)
    assert served.answers["hold"] == ChoiceAnswer({"1d": 0.7, "1w": 0.3}, choice="1d", confidence=0.17)
    levels = {"0": 0.0, "1": 0.0, "2": 1.0}
    assert served.answers["overclaim"] == ScoreAnswer(levels, score=2.0, confidence=1.0)


def test_decisions_a_refused_question_is_a_refusal_not_a_number():
    body = with_answer(DECISIONS_BODY, "against", {"type": "refusal"})
    served = ok(Decisions().parse(body))
    assert isinstance(served.answers["against"], Refusal)
    assert served.answers["hold"].choice == "1d"


def test_decisions_another_model_out_of_range_and_unknown_are_errs():
    moved = dict(DECISIONS_BODY, model="gpt-6-sol")
    assert err(Decisions().parse(moved)) == ModelMoved("gpt-6-luna", "gpt-6-sol")
    body = with_answer(DECISIONS_BODY, "against", {"type": "predicate", "probability": 1.5})
    assert err(Decisions().parse(body)) == OutOfRange("against", 1.5)
    body = with_answer(DECISIONS_BODY, "against", {"type": "essay", "text": "because"})
    assert isinstance(err(Decisions().parse(body)), Malformed)


# --- send, on a mock transport -----------------------------------------------------------


def transport(status=200, body=None, text=None, raises=None, seen=None):
    def handle(request):
        if seen is not None:
            seen.append(request)
        if raises:
            raise raises
        if text is not None:
            return httpx.Response(status, text=text)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_send_posts_the_body_with_the_key_and_returns_the_answer():
    seen = []
    judge = TypeSafe(api_key="sk-secret", client=transport(body=JEV_BODY, seen=seen))
    req = judge.request(STATE, QUESTIONS)
    assert ok(judge.send(req)) == JEV_BODY
    assert seen[0].headers["authorization"] == "Bearer sk-secret"
    assert json.loads(seen[0].content) == req["body"]
    assert str(seen[0].url) == req["url"]


def test_send_posts_exactly_the_canonical_bytes_the_key_is_made_of():
    seen = []
    judge = TypeSafe(api_key="k", client=transport(body=JEV_BODY, seen=seen))
    req = judge.request(STATE, QUESTIONS)
    ok(judge.send(req))
    assert seen[0].content == canonical(req["body"]).encode()
    assert seen[0].headers["content-type"] == "application/json"


def test_a_state_in_another_key_order_is_the_same_request_byte_for_byte():
    reordered = {"headlines": STATE["headlines"], "idea": {"wrong_if": "not stated", "instrument": "TLT"}}
    for judge in (TypeSafe(), Decisions()):
        one, two = judge.request(STATE, QUESTIONS), judge.request(reordered, QUESTIONS)
        assert canonical(one["body"]) == canonical(two["body"])
        assert key(one) == key(two)


def test_decisions_input_is_the_state_with_sorted_keys_and_no_spaces():
    body = Decisions().request(STATE, QUESTIONS)["body"]
    assert body["input"] == canonical(STATE)


def test_send_without_a_key_asks_nothing(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    seen = []
    judge = Decisions(client=transport(body=DECISIONS_BODY, seen=seen))
    assert err(judge.send(judge.request(STATE, QUESTIONS))) == Missing("OPENAI_API_KEY")
    assert seen == []


def test_send_reads_the_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "sk-from-env")
    seen = []
    judge = TypeSafe(client=transport(body=JEV_BODY, seen=seen))
    ok(judge.send(judge.request(STATE, QUESTIONS)))
    assert seen[0].headers["authorization"] == "Bearer sk-from-env"


def test_send_a_failed_status_is_a_transport_err():
    judge = TypeSafe(api_key="k", client=transport(status=429, text="rate limited"))
    assert err(judge.send(judge.request(STATE, QUESTIONS))) == Transport(429, "rate limited")


def test_send_a_timeout_is_a_transport_err_without_a_status():
    judge = TypeSafe(api_key="k", client=transport(raises=httpx.ReadTimeout("too slow")))
    problem = err(judge.send(judge.request(STATE, QUESTIONS)))
    assert isinstance(problem, Transport)
    assert problem.status is None
    assert "ReadTimeout" in problem.detail


def test_send_a_body_that_is_not_json_is_malformed():
    judge = Decisions(api_key="k", client=transport(text="<html>gateway</html>"))
    assert isinstance(err(judge.send(judge.request(STATE, QUESTIONS))), Malformed)


def test_ask_is_request_send_parse():
    judge = TypeSafe(api_key="k", client=transport(body=JEV_BODY))
    assert ok(ask(judge, STATE, QUESTIONS)).answers["against"] == NoulAnswer(0.41)
    moved = TypeSafe(api_key="k", client=transport(body=dict(JEV_BODY, model="jev-1.15.0")))
    assert isinstance(err(ask(moved, STATE, QUESTIONS)), ModelMoved)


# --- any Python function --------------------------------------------------------------


def test_a_function_is_a_judge():
    def judge(state, questions):
        return {"against": NoulAnswer(0.9 if "Yields rise" in state["headlines"] else 0.1)}

    served = ok(ask(Function(judge, name="rule"), STATE, QUESTIONS))
    assert served == Served({"against": NoulAnswer(0.9)}, "rule", {})


def test_a_function_that_raises_is_a_failed_call_not_a_crash():
    def broken(state, questions):
        raise KeyError("headlines")

    problem = err(ask(Function(broken, name="broken"), STATE, QUESTIONS))
    assert isinstance(problem, Transport)
    assert "KeyError" in problem.detail


def test_requests_of_different_judges_have_different_keys():
    keys = {key(j.request(STATE, QUESTIONS)) for j in (TypeSafe(), Decisions(), Function(lambda s, q: {}))}
    assert len(keys) == 3


def test_jev_is_priced_per_input_token_as_typesafe_bills_it():
    # TypeSafe's models page, read 2026-12-06: USD 0.042 per million input tokens, output free.
    price = TypeSafe().price
    assert price.per_call is None
    assert price.per_input_token == pytest.approx(0.042 / 1_000_000)


def test_the_shipped_nvidia_answers_of_jev_cost_what_their_tokens_cost():
    import json
    from pathlib import Path

    from movedby.run import cost

    ledger = Path(__file__).parent.parent / "tutorial" / "nvidia.ledger.jsonl"
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    mine = [r for r in rows if r["judge"] == "jev"]
    tokens, usd = cost(TypeSafe(), mine)
    assert (len(mine), tokens) == (177, 137_754)
    assert usd == pytest.approx(137_754 * 0.042 / 1_000_000)  # about 0.6 US cents, not 2.1


# --- what one request may hold: on the judge, and nowhere else --------------------------------------


def test_each_judge_carries_what_one_request_may_hold():
    from movedby.judges import Decisions, Function, Kairos, Limits, TypeSafe

    assert Kairos().limits == Limits(questions=8, options=(2, 26), levels=(2, 10))
    assert TypeSafe().limits == Limits(questions=None, options=(1, 255), levels=(1, 10))
    assert Decisions().limits == Limits(questions=400, options=None, levels=(2, 10))
    assert Function(lambda s, q: {}, name="mine").limits is None  # a function states none until it is given one
    assert Function(lambda s, q: {}, name="mine", limits=Limits(questions=3)).limits.questions == 3


def test_the_limits_are_held_once():
    import movedby.play.model as model
    from movedby import play
    from movedby.judges import Kairos, Limits, cannot

    assert not hasattr(model, "LIMITS")  # the comparison keeps no table of its own
    assert play.Limits is Limits
    assert not hasattr(Kairos(), "max_questions")  # the count of questions is one of the limits
    nine = {f"q{i}": {"type": "noul", "instructions": "?"} for i in range(9)}
    assert cannot(Kairos(), nine) == "kairos takes at most 8 questions in one request; this case asks 9"
    assert play.cannot(Kairos(), nine) == "Kairos takes at most 8 questions in one request; this case asks 9"


def test_a_limit_is_not_part_of_the_request_so_no_stored_answer_is_lost():
    from movedby.judges import Function, Limits

    def fn(state, questions):
        return {}

    questions = {"yes": {"type": "noul", "instructions": "?"}}
    plain = Function(fn, name="f", version="1")
    limited = Function(fn, name="f", version="1", limits=Limits(questions=3))
    assert plain.request({"x": 1}, questions) == limited.request({"x": 1}, questions)
