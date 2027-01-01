"""Command line for DunnageFill."""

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
        prog="dunnagefill",
        description="Plan void fill: pillows, kraft, honeycomb, bags, or blocking.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_cmd = sub.add_parser("plan", help="Run a ticket JSON file")
    plan_cmd.add_argument("path", type=Path)
    plan_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List pack-bench / trailer presets")

    serve = sub.add_parser("serve", help="Open the local void-fill desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8813)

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
        sys.stderr.write(f"dunnagefill: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Void-fill / dunnage lane presets")
    for item in body["lanes"]:
        print(
            f"  {item['id']:<14} {item['name']:<24} "
            f"{item['default_fill']:<12}  "
            f"skip {item['skip_void']*100:>4.0f}%  "
            f"max {item['max_void']*100:>4.0f}%  "
            f"cover {item['cover']*100:>2.0f}%  "
            f"stn {item['fill_stations']:<2}  "
            f"{'food' if item['food_grade'] else 'any':<4}  "
            f"{'foam' if item['allow_foam'] else 'no-foam':<7}  "
            f"bag {item['min_bag_gap_mm']}-{item['max_bag_gap_mm']} mm  "
            f"{item['mode']}"
        )
    print("Families: " + ", ".join(item["id"] for item in body["families"]))
    print("Materials: " + ", ".join(item["id"] for item in body["materials"]))
    print("Destinations: " + ", ".join(body["destinations"]))
    print("Moisture: " + ", ".join(body["moisture"]))
    print(body["rule"])
    print("Known lanes: " + ", ".join(sorted(PRESETS)))
