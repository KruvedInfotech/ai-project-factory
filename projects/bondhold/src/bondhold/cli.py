"""Command line for BondHold."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .clock import run_clock
from .model import Ticket
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bondhold",
        description="Clock bonded-warehouse dwell, duty at risk, and the pull board.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    clock_cmd = sub.add_parser("clock", help="Run a ticket JSON file")
    clock_cmd.add_argument("path", type=Path)
    clock_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List bonded-warehouse presets")

    serve = sub.add_parser("serve", help="Open the local bonded-warehouse desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8806)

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
        result = run_clock(Ticket.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"bondhold: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Bonded-warehouse dwell presets")
    for item in body["regimes"]:
        dwell = (
            f"{item['dwell_years']}y" if item["dwell_years"] else f"{item['dwell_days']}d"
        )
        consume = "consume" if item["allow_consumption"] else "export-only"
        print(
            f"  {item['id']:<12} {item['name']:<36} dwell {dwell:<6} "
            f"watch {item['watch_days']:>3}d  free {item['free_storage_days']:>3}d  "
            f"{consume}  bond {item['bond_factor']:g}×"
        )
    print("Holds: " + ", ".join(body["holds"]))
    print("Dispositions: " + ", ".join(body["dispositions"]))
    print(body["rule"])
    print("Known desks: " + ", ".join(sorted(PRESETS)))
