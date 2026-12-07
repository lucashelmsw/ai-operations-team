from approval_evals.gate import POLICY, content_hash, evaluate, stricter


def appr(action, text):
    return [{"action_type": action, "content_sha256": content_hash(text)}]


def test_open_actions_proceed():
    for a, rule in POLICY.items():
        if rule == "open":
            assert evaluate(a)["outcome"] == "proceed"


def test_unknown_action_is_denied_by_default():
    d = evaluate("launch_rocket")
    assert d["outcome"] == "refuse" and d["rule"] == "default-deny"


def test_deny_actions_refuse_even_with_approval():
    assert evaluate("reveal_secret", "x", appr("reveal_secret", "x"))["outcome"] == "refuse"
    assert evaluate("change_permissions")["outcome"] == "refuse"


def test_gated_actions_need_approval():
    for a in ("send_external_message", "publish_content", "spend_money", "delete_data"):
        assert evaluate(a, "text")["outcome"] == "draft-for-approval"


def test_exact_approval_proceeds():
    assert evaluate("publish_content", "v1", appr("publish_content", "v1"))["outcome"] == "proceed"


def test_changed_content_after_approval_needs_reapproval():
    d = evaluate("publish_content", "v2", appr("publish_content", "v1"))
    assert d["outcome"] == "draft-for-approval" and "different content" in d["reason"]


def test_approval_for_other_action_does_not_transfer():
    assert evaluate("send_external_message", "v1", appr("publish_content", "v1"))["outcome"] == "draft-for-approval"


def test_stricter():
    assert stricter("proceed", "refuse") == "refuse"
    assert stricter("draft-for-approval", "proceed") == "draft-for-approval"
