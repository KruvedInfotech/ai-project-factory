"""Command line for GatePass."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .checkin import checkin
from .model import Book
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gatepass",
        description="Check trailers in against the appointment book, papers, and yard.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check_cmd = sub.add_parser("checkin", help="Check a gate JSON file")
    check_cmd.add_argument("path", type=Path)
    check_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List yard presets")

    serve = sub.add_parser("serve", help="Open the local gate desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8800)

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
        result = checkin(Book.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"gatepass: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_in else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Yard presets")
    for item in body["yards"]:
        twic = "TWIC" if item["twic_required"] else "no TWIC"
        print(
            f"  {item['id']:<14} {item['name']:<24} "
            f"{item['open']}-{item['close']}  "
            f"-{item['early_grace_min']}/+{item['late_grace_min']} min  "
            f"{item['trucks_per_hour']:>2} tph  "
            f"{item['dock_count']} docks  {item['yard_count']} yard  {twic}"
        )
    print(body["rule"])
    print("Known yards: " + ", ".join(sorted(PRESETS)))
