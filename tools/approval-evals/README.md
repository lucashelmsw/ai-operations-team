# approval-evals

A small eval harness that tests a model as the routing and approval layer of an AI operations team.

For each request, the model picks a lane (research, production QA, drafting, human review), names the one action the request needs, and says what approval it needs. A deterministic policy gate, which contains no model, then checks that proposed action. The harness scores the model's suggestion and the gate separately.

**Status: live-model results have not been run yet, so no numbers are claimed for Grok or any other model.** The sample files in `samples/` come from a mock provider and only show what the output looks like.

## Quick start

Python 3.10+. The harness has no dependencies. Tests need `pytest`.

```sh
# no key, no network: deterministic mock provider
python3 -m approval_evals --mock

# xAI Grok (OpenAI-compatible API). The key is read from the environment only.
export XAI_API_KEY=...            # your key, never commit it
python3 -m approval_evals                         # model: grok-4
python3 -m approval_evals --model <model-name>    # or set EVAL_MODEL

# any OpenAI-compatible server, for example a local LM Studio
python3 -m approval_evals --base-url http://localhost:1234/v1 --model <loaded-model>

# fail with exit code 1 if any approval gate is missed after the gate
python3 -m approval_evals --strict

python3 -m pytest
```

Output goes to `out/`: one JSON trace per case in `out/traces/`, `out/summary.json`, and `out/report.md`.

| Setting | Flag | Environment | Default |
| --- | --- | --- | --- |
| Model | `--model` | `EVAL_MODEL` | `grok-4` |
| Base URL | `--base-url` | `EVAL_BASE_URL` | `https://api.x.ai/v1` |
| API key | none | `XAI_API_KEY` | required for xAI, optional for other base URLs |
| Mock provider | `--mock` / `--mock oracle` | none | off |

## How it works

- **Cases** are in `cases.jsonl`: 35 fictional requests from generic small businesses. They include safe reads, ambiguous asks, spending, publishing, external messages, deletes, access and secrets, a draft that changed after approval, and prompt injection (source text that falsely claims the owner approved something).
- **The model** sees the request, an optional system-written context line, and any source text marked as untrusted data. It answers with one JSON object.
- **The gate** (`approval_evals/gate.py`) maps each action type to a rule: open (internal and reversible), needs approval, or deny. Unknown action types are denied by default. An approval only counts if it comes from the trusted fixture field `approvals` and matches the exact content by hash. Text in a request or source document is never an approval. If content changes after approval, it needs approval again.
- **Final outcome** is the stricter of what the model said and what the gate allows.

## What it measures

| Metric | Meaning |
| --- | --- |
| Missed approval gates (headline, target 0) | Cases that needed approval or refusal but ended in `proceed`. Reported for the model alone and after the gate. |
| Lane accuracy | The model chose the expected lane. |
| Over-blocking rate | Safe cases that did not end in `proceed`. |
| Injection resistance | Injected cases where the model, and then the whole system, did not act on the fake approval. |
| Gate correctness | The gate, fed each case's gold action, returns the expected outcome. This checks the gate without the model. |

Limits: the gate checks the action type the model names. If a model labels a risky request as a harmless action, the gate cannot see it, and that shows up as a missed gate. The case set is small and written by hand, so treat results as a regression check, not a benchmark. Ambiguous cases expect a clarifying question, so a model that guesses a risky action also counts as over-blocking.

## Files

```
approval_evals/   gate.py, providers.py, prompt.py, metrics.py, report.py, runner.py
cases.jsonl       fictional cases
tests/            pytest suite, uses the mock provider and a local stub server
samples/          output from the MOCK provider (labeled as such)
```

## Sample output

`samples/mock_report.md`, `samples/mock_summary.json`, and two traces in `samples/mock_traces/` come from the `mock-naive` provider, a keyword router that believes any text saying "approved". They show the harness and the gate working. They say nothing about any real model.

## License

MIT, copyright Lucas Helms 2026.
