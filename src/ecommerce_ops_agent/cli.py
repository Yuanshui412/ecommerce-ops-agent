"""Minimal CLI entry for local smoke tests."""

from __future__ import annotations

import argparse
import json

from ecommerce_ops_agent.pipeline.ask import ask


def main() -> None:
    p = argparse.ArgumentParser(prog="ecom-ops")
    sub = p.add_subparsers(dest="cmd", required=True)

    ask_p = sub.add_parser("ask", help="Process-local ask (M1)")
    ask_p.add_argument("question")
    ask_p.add_argument("--role", choices=["merchant", "ops"], default="ops")
    ask_p.add_argument("--seller-id", default=None)
    ask_p.add_argument("--as-of", default=None)
    ask_p.add_argument(
        "--heuristic-only",
        action="store_true",
        help="Skip LLM; only unsupported/irrelevant heuristics + clarify fallback",
    )

    args = p.parse_args()
    if args.cmd == "ask":
        out = ask(
            args.question,
            role=args.role,
            seller_id=args.seller_id,
            as_of_date=args.as_of,
            allow_heuristic_only=args.heuristic_only,
        )
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
