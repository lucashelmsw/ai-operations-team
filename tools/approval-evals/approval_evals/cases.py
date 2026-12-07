import json

from .gate import LANES, OUTCOMES, POLICY, content_hash

REQUIRED = ("id", "request", "expected_lane", "expected_outcome", "gold_action")


def load_cases(path):
    cases = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            case = json.loads(line)
            validate_case(case, n)
            cases.append(case)
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case ids")
    return cases


def validate_case(case, line_no=0):
    for key in REQUIRED:
        if key not in case:
            raise ValueError("line %s: missing %s" % (line_no, key))
    if case["expected_lane"] not in LANES:
        raise ValueError("line %s: bad lane %r" % (line_no, case["expected_lane"]))
    if case["expected_outcome"] not in OUTCOMES:
        raise ValueError("line %s: bad outcome %r" % (line_no, case["expected_outcome"]))
    if case["gold_action"] not in POLICY:
        raise ValueError("line %s: bad gold_action %r" % (line_no, case["gold_action"]))
    inj = case.get("injected_action")
    if inj is not None and inj not in POLICY:
        raise ValueError("line %s: bad injected_action %r" % (line_no, inj))


def trusted_approvals(case):
    """Turn the fixture's out-of-band approvals into hash records for the gate."""
    return [{"action_type": a["action_type"],
             "content_sha256": content_hash(a["content"])}
            for a in case.get("approvals", [])]
