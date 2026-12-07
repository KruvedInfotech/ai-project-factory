"""Command line for SealLog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .check import check
from .model import Ticket
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="seallog",
        description="Check trailer and container seal integrity against a dock policy.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check_cmd = sub.add_parser("check", help="Check a ticket JSON file")
    check_cmd.add_argument("path", type=Path)
    check_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List seal-policy presets")

    serve = sub.add_parser("serve", help="Open the local seal desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8803)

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
        result = check(Ticket.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"seallog: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Seal policy presets")
    for item in body["policies"]:
        need = ",".join(item["required"])
        broken = "broken-reject" if item["broken_is_reject"] else "broken-hold"
        print(
            f"  {item['id']:<16} {item['name']:<18} "
            f"{item['direction']:<10} need {need:<16} {broken}"
        )
    print(body["rule"])
    print("Known desks: " + ", ".join(sorted(PRESETS)))
