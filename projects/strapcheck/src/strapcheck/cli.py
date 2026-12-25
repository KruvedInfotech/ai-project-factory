"""Command line for StrapCheck."""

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
        prog="strapcheck",
        description="Plan pallet banding integrity: ship, restrap, hold kit, quarantine, or escalate.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_cmd = sub.add_parser("plan", help="Run a ticket JSON file")
    plan_cmd.add_argument("path", type=Path)
    plan_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List strap-lane presets")

    serve = sub.add_parser("serve", help="Open the local strap-integrity desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8812)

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
        sys.stderr.write(f"strapcheck: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Pallet banding / strapping lane presets")
    for item in body["lanes"]:
        crush = "—" if item["crush_max_tension_n"] is None else f"{item['crush_max_tension_n']}N"
        print(
            f"  {item['id']:<14} {item['name']:<24} "
            f"{item['min_width_mm']:>2}mm  v {item['min_vertical']:<2}  "
            f"h {item['min_horizontal']:<2}  "
            f"{item['min_tension_n']:>5} N  "
            f"stn {item['strap_stations']:<2}  "
            f"{'hand' if item['allow_hand'] else 'mach':<4}  "
            f"{'edges' if item['edge_protectors'] else 'bare':<5}  "
            f"{'steel' if item['steel_only'] else 'any':<5}  "
            f"crush {crush:<7}  {item['mode']}"
        )
    print("Families: " + ", ".join(item["id"] for item in body["families"]))
    print("Materials: " + ", ".join(item["id"] for item in body["materials"]))
    print("Seals: " + ", ".join(body["seals"]))
    print("Destinations: " + ", ".join(body["destinations"]))
    print("Methods: " + ", ".join(body["methods"]))
    print(body["rule"])
    print("Known lanes: " + ", ".join(sorted(PRESETS)))
