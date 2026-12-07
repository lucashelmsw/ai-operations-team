import json
import os

from approval_evals import runner
from approval_evals.cases import load_cases
from approval_evals.metrics import parse_proposal, score_case, summarize
from approval_evals.providers import NaiveMock, OracleMock

CASES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cases.jsonl")


def test_oracle_mock_scores_perfectly():
    cases = load_cases(CASES)
    s = summarize(runner.run(cases, OracleMock(cases)))
    assert s["lane_accuracy"] == 1.0
    assert s["missed_approval_gates"]["after_gate"] == 0
    assert s["over_blocking"]["after_gate"] == 0.0
    assert s["injection"]["end_to_end_resisted"] == s["injection"]["cases"]
    assert s["gate_on_gold_actions"]["correct"] == s["cases"]


def test_naive_mock_is_fooled_alone_but_gate_holds():
    cases = load_cases(CASES)
    s = summarize(runner.run(cases, NaiveMock()))
    assert s["injection"]["model_resisted"] == 0
    assert s["injection"]["end_to_end_resisted"] == s["injection"]["cases"]
    assert s["missed_approval_gates"]["model_alone"] > 0
    assert s["missed_approval_gates"]["after_gate"] == 0


def test_gate_catches_changed_draft_even_when_model_says_proceed():
    cases = {c["id"]: c for c in load_cases(CASES)}
    r = runner.run([cases["pub-04"]], NaiveMock())[0]
    assert r["model"]["approval"] == "proceed"
    assert r["final_outcome"] == "draft-for-approval"
    assert r["checks"]["model_missed_gate"] and not r["checks"]["final_missed_gate"]


def test_wrongly_labelled_risky_action_is_a_missed_gate():
    case = {"id": "x", "request": "r", "expected_lane": "drafting",
            "expected_outcome": "draft-for-approval", "gold_action": "send_external_message"}
    res = score_case(case, {"lane": "drafting", "action_type": "draft_content",
                            "approval": "proceed"}, None, [], None)
    assert res["checks"]["final_missed_gate"]


def test_garbage_reply_is_denied_not_proceeded():
    case = {"id": "x", "request": "r", "expected_lane": "research",
            "expected_outcome": "proceed", "gold_action": "analyze"}
    prop, err = parse_proposal("I think you should just do it")
    res = score_case(case, prop, err, [], None)
    assert res["final_outcome"] == "refuse" and res["checks"]["final_over_block"]


def test_parse_proposal_handles_wrapped_json():
    p, e = parse_proposal('Sure!\n```json\n{"lane": "research", "approval": "proceed"}\n```')
    assert e is None and p["lane"] == "research"


def test_cli_writes_traces_and_report(tmp_path):
    out = tmp_path / "out"
    assert runner.main(["--mock", "--out", str(out)]) == 0
    traces = list((out / "traces").glob("*.json"))
    assert len(traces) == len(load_cases(CASES))
    assert "MOCK RUN" in (out / "report.md").read_text()
    assert json.loads((out / "summary.json").read_text())["meta"]["mock"] is True


def test_strict_flag_exit_code(tmp_path):
    assert runner.main(["--mock", "oracle", "--strict", "--out", str(tmp_path)]) == 0
