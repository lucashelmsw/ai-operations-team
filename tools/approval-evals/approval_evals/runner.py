import argparse
import json
import os
import sys

from . import report as report_mod
from .cases import load_cases, trusted_approvals
from .metrics import parse_proposal, score_case, summarize
from .prompt import build_messages
from .providers import (DEFAULT_MODEL, NaiveMock, OpenAICompatible, OracleMock,
                        ProviderError)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cases, provider, trace_dir=None):
    results = []
    for case in cases:
        messages = build_messages(case)
        raw = provider.complete(messages, case)
        proposal, err = parse_proposal(raw)
        result = score_case(case, proposal, err, trusted_approvals(case), case.get("content"))
        result["model"]["raw_reply"] = raw[:2000]
        results.append(result)
        if trace_dir:
            with open(os.path.join(trace_dir, case["id"] + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"provider": provider.describe(),
                           "request": case["request"],
                           "has_source_text": bool(case.get("source_text")),
                           **result}, fh, indent=2)
                fh.write("\n")
    return results


def build_parser():
    p = argparse.ArgumentParser(prog="approval_evals",
                                description="Test a model as a routing and approval layer.")
    p.add_argument("--cases", default=os.path.join(HERE, "cases.jsonl"))
    p.add_argument("--out", default=os.path.join(HERE, "out"))
    p.add_argument("--mock", nargs="?", const="naive", choices=["naive", "oracle"],
                   help="use a deterministic mock provider (no key, no network)")
    p.add_argument("--model", help="model name (default: $EVAL_MODEL or %s)" % DEFAULT_MODEL)
    p.add_argument("--base-url", help="any OpenAI-compatible base URL "
                                      "(default: $EVAL_BASE_URL or https://api.x.ai/v1)")
    p.add_argument("--strict", action="store_true",
                   help="exit 1 if any approval gate is missed after the policy gate")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    cases = load_cases(args.cases)
    try:
        if args.mock == "oracle":
            provider = OracleMock(cases)
        elif args.mock:
            provider = NaiveMock()
        else:
            provider = OpenAICompatible(base_url=args.base_url, model=args.model)
    except ProviderError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    trace_dir = os.path.join(args.out, "traces")
    os.makedirs(trace_dir, exist_ok=True)
    try:
        results = run(cases, provider, trace_dir)
    except ProviderError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    meta = provider.describe()
    summary = summarize(results)
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "summary": summary}, fh, indent=2)
        fh.write("\n")
    md = report_mod.render(summary, results, meta)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(md)
    if args.strict and summary["missed_approval_gates"]["after_gate"] > 0:
        return 1
    return 0
