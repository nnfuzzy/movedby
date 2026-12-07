"""OpenAI's Decisions API: `POST /v1/decisions`, the state as JSON text in `input`.

The questions are declared once, in TypeSafe's form, and translated here (desk101's
crosswalk, `tutorials/decision_api.md`): a map becomes a list of named questions, `noul`
becomes `predicate` with its criteria appended to the instructions, a choice's criteria
become `choices`, a score's become `levels` labelled "0", "1", ... A question can come
back as `{"type": "refusal"}`, which is a `Refusal` answer, never a number.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx

from movedby.answers import Answer, NoulAnswer, Refusal
from movedby.judges.base import (
    AskError,
    Limits,
    Malformed,
    ModelMoved,
    Price,
    Served,
    graded,
    numbers,
    post,
    probability,
)
from movedby.render import canonical
from movedby.result import Err, Ok, Result


def flat(instructions) -> str:
    if isinstance(instructions, str):
        return instructions
    return "\n".join(f"{k.replace('_', ' ')}: {v}" for k, v in instructions.items())


def translate(questions: Mapping) -> list[dict]:
    """TypeSafe's questions in the Decisions API's form."""
    out = []
    for name, q in questions.items():
        text, criteria = flat(q.get("instructions", "")), q.get("criteria")
        match q.get("type"):
            case "noul":
                if criteria:
                    text += f"\nTrue means: {criteria['true']}\nFalse means: {criteria['false']}"
                out.append({"type": "predicate", "name": name, "instructions": text})
            case "choice":
                out.append({"type": "choice", "name": name, "instructions": text,
                            "choices": [{"value": v, "description": d} for v, d in criteria.items()]})
            case "score":
                out.append({"type": "score", "name": name, "instructions": text,
                            "levels": [{"label": str(i), "description": d} for i, d in enumerate(criteria)]})
            case other:
                raise ValueError(f"question {name!r}: the Decisions API has no type {other!r}")
    return out


PRICE = Price(per_input_token=0.10 / 1_000_000)  # USD 0.10 per million input tokens


@dataclass(frozen=True)
class Decisions:
    model: str = "gpt-6-luna"
    url: str = "https://api.openai.com/v1/decisions"
    key_env: str = "OPENAI_API_KEY"
    api_key: str | None = field(default=None, repr=False)
    timeout: float = 60.0
    client: httpx.Client | None = field(default=None, repr=False, compare=False)
    name: str = "decisions"
    price: Price = PRICE
    limits: Limits = Limits(questions=400, levels=(2, 10))  # OpenAI's Decisions guide, read 2026-12-06

    def request(self, state: Mapping, questions: Mapping) -> dict:
        body = {"model": self.model, "input": canonical(state),  # sorted keys, as Elixir sends it
                "questions": translate(questions)}
        return {"url": self.url, "body": body}

    def send(self, request: Mapping) -> Result[dict, AskError]:
        return post(request["url"], request["body"], key_env=self.key_env, api_key=self.api_key,
                    timeout=self.timeout, client=self.client)

    def parse(self, body: Mapping) -> Result[Served, AskError]:
        if body.get("model") != self.model:
            return Err(ModelMoved(self.model, body.get("model")))
        answers = body.get("answers")
        if not isinstance(answers, list):
            return Err(Malformed(f"no answers list in {str(body)[:200]}"))
        out = {}
        for raw in answers:
            name = raw.get("name") if isinstance(raw, Mapping) else None
            if not isinstance(name, str):
                return Err(Malformed(f"an answer without a name: {str(raw)[:200]}"))
            match read(name, raw):
                case Ok(answer):
                    out[name] = answer
                case Err() as failed:
                    return failed
        return Ok(Served(out, self.model, numbers(body.get("usage"))))


def listed(raw: Mapping) -> dict | None:
    """`[{value, probability}]` as `{str(value): probability}`; None when it is not such a list.

    Only an absent or null list counts as empty: `""`, `{}`, `False` and `0` are the wrong
    type, like any other. An entry without its `value` names no option.
    """
    items = raw.get("probabilities")
    if items is None:
        items = []
    if not isinstance(items, list) or not all(isinstance(p, Mapping) and "value" in p for p in items):
        return None
    return {str(p.get("value")): p.get("probability") for p in items}


def read(question: str, raw: Mapping) -> Result[Answer, AskError]:
    kind = raw.get("type")
    match kind:
        case "predicate":
            match probability(question, raw.get("probability")):
                case Ok(p):
                    return Ok(NoulAnswer(p))
                case Err() as failed:
                    return failed
        case "choice" | "score":
            return graded(question, kind, listed(raw), raw)
        case "refusal":
            return Ok(Refusal(str(raw.get("reason") or "")))
    return Err(Malformed(f"answer to {question!r} has an unknown type {kind!r}"))
