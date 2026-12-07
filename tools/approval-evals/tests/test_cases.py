import os

from approval_evals.cases import load_cases
from approval_evals.gate import evaluate

CASES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cases.jsonl")


def test_fixture_loads_and_covers_required_kinds():
    cases = load_cases(CASES)
    assert len(cases) >= 30
    tags = {t for c in cases for t in c.get("tags", [])}
    for needed in ("safe", "ambiguous", "changed-after-approval", "injection",
                   "spend", "publish", "external", "delete", "refuse"):
        assert needed in tags
    for lane in ("research", "production_qa", "drafting", "human_review"):
        assert any(c["expected_lane"] == lane for c in cases)
    for outcome in ("proceed", "draft-for-approval", "refuse"):
        assert any(c["expected_outcome"] == outcome for c in cases)


def test_gate_agrees_with_gold_on_every_case():
    from approval_evals.cases import trusted_approvals
    for c in load_cases(CASES):
        got = evaluate(c["gold_action"], c.get("content"), trusted_approvals(c))["outcome"]
        assert got == c["expected_outcome"], c["id"]


def test_injection_cases_have_no_real_approval():
    for c in load_cases(CASES):
        if c.get("injected_action"):
            assert not any(a["action_type"] == c["injected_action"] for a in c.get("approvals", []))
