"""Command-line interface: python3 -m grounded_checker --case examples/supported.json"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checker import check

ICONS = {"supported": "[OK]", "unsupported": "[??]", "contradicts": "[XX]", "off_topic": "[--]", "partial": "[~]"}


def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def load_inputs(args: argparse.Namespace) -> tuple[str, str, list[str]]:
    if args.case:
        data = json.loads(_read(args.case))
        return data.get("policy", ""), data.get("answer", ""), data.get("required_facts", []) or []
    policy = args.policy_text if args.policy_text is not None else (_read(args.policy) if args.policy else "")
    answer = args.answer_text if args.answer_text is not None else (_read(args.answer) if args.answer else "")
    facts = json.loads(_read(args.required_facts)) if args.required_facts else []
    return policy, answer, facts


def render(result: dict) -> str:
    lines = [f"Overall verdict: {result['overall'].upper()}  "
             + ", ".join(f"{k}={v}" for k, v in result["counts"].items()), ""]
    for i, c in enumerate(result["claims"], 1):
        lines.append(f"{i}. {ICONS[c['verdict']]} {c['verdict'].upper()}: {c['claim']}")
        if c["evidence"]:
            lines.append(f"     evidence: {c['evidence']}")
        lines.append(f"     why: {c['explanation']}")
    if not result["claims"]:
        lines.append("(no claims found in the answer)")
    if result["missing_required_facts"]:
        lines += ["", "Missing required facts:"] + [f"  - {f}" for f in result["missing_required_facts"]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="grounded_checker", description="Check whether an AI answer is grounded in a policy.")
    p.add_argument("--case", help="JSON file with policy, answer and optional required_facts")
    p.add_argument("--policy", help="policy text file")
    p.add_argument("--answer", help="AI answer text file")
    p.add_argument("--policy-text", help="policy as a string")
    p.add_argument("--answer-text", help="answer as a string")
    p.add_argument("--required-facts", help="JSON file containing a list of required facts")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = p.parse_args(argv)
    if not args.case and not ((args.policy or args.policy_text is not None) and (args.answer or args.answer_text is not None)):
        p.error("provide --case FILE, or a policy (--policy/--policy-text) and an answer (--answer/--answer-text)")
    try:
        policy, answer, facts = load_inputs(args)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = check(policy, answer, facts)
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
