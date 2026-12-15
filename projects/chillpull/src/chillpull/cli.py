"""Command line for ChillPull."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .clock import run_plan
from .model import Ticket
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chillpull",
        description="Plan blast-freezer pull times, cook-chill windows, and the pull board.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_cmd = sub.add_parser("plan", help="Run a ticket JSON file")
    plan_cmd.add_argument("path", type=Path)
    plan_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List blast-cell presets")

    serve = sub.add_parser("serve", help="Open the local blast-freezer desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8807)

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
        sys.stderr.write(f"chillpull: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Blast-freezer pull presets")
    for item in body["cells"]:
        print(
            f"  {item['id']:<12} {item['name']:<28} air {item['air_c']:>5}°C  "
            f"slots {item['slots']:<2}  watch {item['watch_min']:>3}m  "
            f"{item['mode']:<6}  door {item['door']}"
        )
    print("Families: " + ", ".join(item["id"] for item in body["families"]))
    print("Forms: " + ", ".join(item["id"] for item in body["forms"]))
    print("Holds: " + ", ".join(body["holds"]))
    print(body["rule"])
    print("Known cells: " + ", ".join(sorted(PRESETS)))
