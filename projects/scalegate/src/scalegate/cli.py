"""Command line for ScaleGate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import PRESETS, presets_payload
from .model import Ticket
from .report import text_report
from .weigh import weigh


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scalegate",
        description="Check catch-weight cases against labeled net, MAV, and lot average.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    weigh_cmd = sub.add_parser("weigh", help="Weigh a ticket JSON file")
    weigh_cmd.add_argument("path", type=Path)
    weigh_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List scale-station presets")

    serve = sub.add_parser("serve", help="Open the local scale desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8801)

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
        result = weigh(Ticket.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"scalegate: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Scale-station presets")
    for item in body["stations"]:
        lot = "lot-avg" if item["lot_average_must_meet_label"] else "no lot-avg"
        print(
            f"  {item['id']:<14} {item['name']:<24} "
            f"accept -{item['accept_under_pct']:g}/+{item['accept_over_pct']:g}%  "
            f"hold -{item['hold_under_pct']:g}/+{item['hold_over_pct']:g}%  "
            f"MAV -{item['mav_under_pct']:g}%  "
            f"tare {item['default_tare_kg']:g} kg  glaze {item['default_glaze_pct']:g}%  "
            f"{item['weighs_per_hour']:>2} cph  {lot}"
        )
    print(body["rule"])
    print("Known stations: " + ", ".join(sorted(PRESETS)))
