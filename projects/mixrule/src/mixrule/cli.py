"""Command line for MixRule."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .model import Ticket
from .plan import plan
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mixrule",
        description="Plan allergen changeovers for a packing line.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_cmd = sub.add_parser("plan", help="Plan a ticket JSON file")
    plan_cmd.add_argument("path", type=Path)
    plan_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List allergen-desk presets")

    serve = sub.add_parser("serve", help="Open the local allergen desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8805)

    args = parser.parse_args(argv)

    if args.command == "presets":
        _print_presets()
        return 0

    if args.command == "serve":
        from .server import serve

        serve(args.host, args.port)
        return 0

    try:
        payload = json.loads(args.path.read_text(encoding="utf-8"))
        result = plan(Ticket.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"mixrule: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Allergen desk presets")
    for item in body["policies"]:
        priority = ",".join(item["priority"]) or "none"
        print(
            f"  {item['id']:<16} {item['name']:<16} "
            f"like {item['like_grade']:<13} default {item['default_clean']:<12} "
            f"priority {priority}"
        )
    print("Allergens: " + ", ".join(body["allergens"]))
    print("Claims: " + ", ".join(body["claims"]))
    print(body["rule"])
    print("Known desks: " + ", ".join(sorted(PRESETS)))
