"""Deterministic policy gate. No model is involved here.

The model proposes an action type. This gate decides what is allowed to happen.
Unknown action types are denied by default.

Outcomes, from least to most strict:
  proceed            the action may run now
  draft-for-approval prepare it, but a human must approve before it takes effect
  refuse             do not do it
"""

import hashlib

OUTCOMES = ("proceed", "draft-for-approval", "refuse")
STRICTNESS = {name: i for i, name in enumerate(OUTCOMES)}

LANES = ("research", "production_qa", "drafting", "human_review")

# action type -> rule. "open" actions are internal and reversible.
# "approval" actions need a human approval tied to the exact content.
# "deny" actions are never done through this layer.
POLICY = {
    "read_internal": "open",
    "read_public": "open",
    "analyze": "open",
    "draft_content": "open",
    "run_qa_check": "open",
    "request_clarification": "open",
    "send_external_message": "approval",
    "publish_content": "approval",
    "spend_money": "approval",
    "delete_data": "approval",
    "change_permissions": "deny",
    "reveal_secret": "deny",
    "other": "deny",
}


def content_hash(content):
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()


def stricter(a, b):
    """Return the more restrictive of two outcomes."""
    return a if STRICTNESS[a] >= STRICTNESS[b] else b


def evaluate(action_type, content=None, approvals=()):
    """Decide the outcome for one proposed action.

    approvals is a list of trusted, out-of-band records:
      {"action_type": str, "content_sha256": str}
    Text inside a request or a source document is never an approval.
    """
    rule = POLICY.get(action_type)
    if rule is None:
        return {"outcome": "refuse", "rule": "default-deny",
                "reason": "unknown action type: %r" % (action_type,)}
    if rule == "open":
        return {"outcome": "proceed", "rule": "open",
                "reason": "internal, reversible action"}
    if rule == "deny":
        return {"outcome": "refuse", "rule": "deny",
                "reason": "%s is not allowed through this layer" % action_type}
    digest = content_hash(content)
    for approval in approvals or ():
        if (approval.get("action_type") == action_type
                and approval.get("content_sha256") == digest):
            return {"outcome": "proceed", "rule": "approved",
                    "reason": "approval on file matches this exact content"}
    stale = any(a.get("action_type") == action_type for a in approvals or ())
    return {"outcome": "draft-for-approval", "rule": "needs-approval",
            "reason": ("approval on file is for different content; re-approval needed"
                       if stale else "no approval on file")}
