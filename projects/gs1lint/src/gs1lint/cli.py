"""Command line for Gs1Lint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .lint import lint
from .model import Ticket
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gs1lint",
        description="Lint GS1-128 / GS1 element strings against a receiving label profile.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    lint_cmd = sub.add_parser("lint", help="Lint a ticket JSON file")
    lint_cmd.add_argument("path", type=Path)
    lint_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List label-profile presets")

    serve = sub.add_parser("serve", help="Open the local GS1 desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8802)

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
        result = lint(Ticket.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"gs1lint: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("GS1 label presets")
    for item in body["profiles"]:
        required = " ".join(
            "/".join(f"({ai})" for ai in group) for group in item["required"]
        )
        expire = "expire-reject" if item["expire_is_reject"] else "expire-hold"
        print(
            f"  {item['id']:<14} {item['name']:<22} "
            f"need {required:<28} {item['scans_per_hour']:>2} sph  {expire}"
        )
    print(body["rule"])
    print("Known desks: " + ", ".join(sorted(PRESETS)))
