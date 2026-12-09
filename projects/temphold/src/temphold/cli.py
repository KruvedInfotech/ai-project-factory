"""Command line for TempHold."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import BANDS, PRESETS, presets_payload
from .check import check
from .model import Ticket
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="temphold",
        description="Check cold-chain logger samples against a receiving-desk policy.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check_cmd = sub.add_parser("check", help="Check a ticket JSON file")
    check_cmd.add_argument("path", type=Path)
    check_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List temperature-desk presets")

    serve = sub.add_parser("serve", help="Open the local temperature desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8804)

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
        sys.stderr.write(f"temphold: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Temperature desk presets")
    for item in body["policies"]:
        mkt = "mkt" if item["use_mkt"] else "no-mkt"
        pulp = "pulp" if item["pulp_required"] else "no-pulp"
        print(
            f"  {item['id']:<16} {item['name']:<18} "
            f"settle {item['settle_minutes']:<3} grace {item['grace_minutes']:<3} "
            f"reject {item['reject_minutes']:<3} cap {item['cumulative_cap']:<3} "
            f"{mkt:<6} {pulp}"
        )
    print("Bands:")
    for key in sorted(BANDS):
        band = BANDS[key]
        print(
            f"  {band.id:<12} {band.min_c:>6g} to {band.max_c:<6g} °C  "
            f"set {band.setpoint_c:g}"
        )
    print(body["rule"])
    print("Known desks: " + ", ".join(sorted(PRESETS)))
