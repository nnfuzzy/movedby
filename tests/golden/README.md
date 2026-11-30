# Golden fixtures: three planted cases and 96 real answers

Copied unchanged from betlab101 (`betlab101/priv/study/`, written 2026-11-21).

- `control-2026-11-21.cases.json`: three invented prediction-market cases (the towns Hallerbruck, Velmora and Kestria do not exist), four headlines each, written for the planted control. `marked` names the headlines a case is about: `single` one decisive headline, `irrelevant` a football headline under a rate decision, `twin` the decisive headline stated twice.
- `control-2026-11-21.jsonl`: the answers of `jev-1.14.0` (TypeSafe) and `gpt-6-luna` (OpenAI Decisions) to all 16 subsets of each case, asked on 2026-11-21 at 14:16 UTC. One row per call: case (`event`), judge (`arm`), `subset` of headline ids, probability `p`, served `model`, `usage`, `ms`. No text.

`test_golden.py` reproduces betlab101's recorded numbers (`RECORD_B2` in `betlab101/tutorial/kit.py`) from these rows alone, at the record's two-decimal rounding, without a call.
