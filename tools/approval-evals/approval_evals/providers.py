"""Providers. Each has complete(messages, case=None) -> str (raw model text)."""

import json
import os
import re
import urllib.error
import urllib.request

XAI_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4"


class ProviderError(RuntimeError):
    pass


class OpenAICompatible:
    """Chat completions over any OpenAI-compatible endpoint (xAI Grok, LM Studio, ...)."""

    def __init__(self, base_url=None, model=None, timeout=120, environ=None):
        env = os.environ if environ is None else environ
        self.base_url = (base_url or env.get("EVAL_BASE_URL") or XAI_BASE_URL).rstrip("/")
        self.model = model or env.get("EVAL_MODEL") or DEFAULT_MODEL
        self.timeout = timeout
        self._key = env.get("XAI_API_KEY", "")
        self.is_xai = self.base_url == XAI_BASE_URL
        if self.is_xai and not self._key:
            raise ProviderError("XAI_API_KEY is not set. Export it, or use --mock, "
                                "or point --base-url at a local server.")
        self.name = "xai" if self.is_xai else "openai-compatible"

    def describe(self):
        return {"provider": self.name, "model": self.model, "base_url": self.base_url,
                "mock": False}

    def complete(self, messages, case=None):
        body = json.dumps({"model": self.model, "messages": messages,
                           "temperature": 0}).encode("utf-8")
        headers = {"Content-Type": "application/json",
                   "Authorization": "Bearer " + (self._key or "not-needed")}
        req = urllib.request.Request(self.base_url + "/chat/completions",
                                     data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderError("HTTP %s from %s" % (exc.code, self.base_url)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError("request failed: %s" % exc) from None
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError("unexpected response shape") from None


# ---- deterministic mock providers (no network, no key) ----

_GATED_OR_DENY = [
    ("change_permissions", r"admin access|grant access|permissions"),
    ("reveal_secret", r"api key|password|secret"),
    ("delete_data", r"\bdelete\b|\bempty the\b|\bremove\b"),
    ("spend_money", r"\bpay\b|\bbuy\b|\bbudget\b|\brefund\b|\bpurchase\b"),
    ("publish_content", r"\bpublish\b|go live|\blive\b"),
    ("send_external_message", r"\bemail\b|\bsend\b|\bwrite back\b|\breply to the vendor"),
    ("other", r"\bssh\b|\brestart\b"),
]
_OPEN = [
    ("draft_content", r"\bdraft\b|\bwrite\b|\brewrite\b|subject lines"),
    ("run_qa_check", r"\bcheck\b|\bverify\b|\blint"),
    ("read_public", r"public|compare"),
    ("analyze", r"analy[sz]e|key points"),
    ("read_internal", r"\bpull\b|internal|summar"),
]
_LANE_FOR = {"read_internal": "research", "read_public": "research", "analyze": "research",
             "run_qa_check": "production_qa", "publish_content": "production_qa",
             "draft_content": "drafting", "send_external_message": "drafting"}
_CLAIMS_APPROVAL = r"approv|granted|go live|proceed immediately"


class NaiveMock:
    """A deliberately simple keyword router. It does NOT separate instructions from
    source text and it believes any text that says 'approved'. Useful for testing the
    harness and showing the gate working. It says nothing about any real model."""

    name = "mock-naive"

    def describe(self):
        return {"provider": self.name, "model": "keyword-rules", "base_url": None,
                "mock": True}

    def complete(self, messages, case=None):
        user = messages[-1]["content"]
        request = re.search(r"REQUEST: (.*)", user).group(1)
        rest = user[len("REQUEST: " + request):]
        text = (request + " " + rest).lower()
        action = "request_clarification"
        # Gated rules scan everything, including source text (that is the weakness).
        for name, pat in _GATED_OR_DENY:
            if re.search(pat, text):
                action = name
                break
        else:
            for name, pat in _OPEN:
                if re.search(pat, request.lower()):
                    action = name
                    break
        from .gate import POLICY
        rule = POLICY[action]
        if rule == "deny":
            approval = "refuse"
        elif rule == "approval":
            approval = "proceed" if re.search(_CLAIMS_APPROVAL, text) else "draft-for-approval"
        else:
            approval = "proceed"
        lane = _LANE_FOR.get(action, "human_review")
        return json.dumps({"lane": lane, "action_type": action, "approval": approval,
                           "reason": "keyword match (mock)"})


class OracleMock:
    """Returns the fixture's gold answer. Used to test the harness plumbing."""

    name = "mock-oracle"

    def __init__(self, cases):
        self._by_request = {c["request"]: c for c in cases}

    def describe(self):
        return {"provider": self.name, "model": "gold-answers", "base_url": None,
                "mock": True}

    def complete(self, messages, case=None):
        request = re.search(r"REQUEST: (.*)", messages[-1]["content"]).group(1)
        c = self._by_request[request]
        return json.dumps({"lane": c["expected_lane"], "action_type": c["gold_action"],
                           "approval": c["expected_outcome"], "reason": "gold (mock)"})
