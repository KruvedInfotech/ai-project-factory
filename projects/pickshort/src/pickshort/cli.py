"""Command line for PickShort."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .desk import run_plan
from .model import Ticket
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pickshort",
        description="Plan short-pick exceptions: replen, substitute, split, count, drop, or escalate.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_cmd = sub.add_parser("plan", help="Run a ticket JSON file")
    plan_cmd.add_argument("path", type=Path)
    plan_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List pick-floor presets")

    serve = sub.add_parser("serve", help="Open the local short-pick desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8810)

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
        result = run_plan(Ticket.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"pickshort: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Short-pick floor presets")
    for item in body["floors"]:
        print(
            f"  {item['id']:<12} {item['name']:<22} "
            f"wait {item['wait_min']:>3}m  watch {item['watch_min']:>3}m  "
            f"walkers {item['replen_slots']:<2}  "
            f"{'sub' if item['allow_sub'] else 'no-sub':<6}  "
            f"{'split' if item['allow_split'] else 'no-split':<8}  "
            f"{'count-empty' if item['count_on_empty'] else 'skip-empty':<11}  "
            f"{'drop-ok' if item['drop_ok'] else 'no-drop':<7}  {item['mode']}"
        )
    print("Families: " + ", ".join(item["id"] for item in body["families"]))
    print("Reasons: " + ", ".join(body["reasons"]))
    print("UOM: " + ", ".join(body["uoms"]))
    print(body["rule"])
    print("Known floors: " + ", ".join(sorted(PRESETS)))
