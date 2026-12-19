"""Command line for AsnGap."""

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
        prog="asngap",
        description="Plan inbound ASN vs physical counts, OS&D stamps, and the receive board.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    plan_cmd = sub.add_parser("plan", help="Run a ticket JSON file")
    plan_cmd.add_argument("path", type=Path)
    plan_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List inbound dock presets")

    serve = sub.add_parser("serve", help="Open the local ASN vs count desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8809)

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
        sys.stderr.write(f"asngap: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Inbound ASN vs count dock presets")
    for item in body["docks"]:
        sla_h = item["receive_sla_min"] / 60
        sla = f"{sla_h:g}h" if item["receive_sla_min"] >= 60 else f"{item['receive_sla_min']}m"
        print(
            f"  {item['id']:<12} {item['name']:<24} sla {sla:<5}  "
            f"watch {item['watch_min']:>3}m  slots {item['slots']:<2}  "
            f"short {item['short_tol_pct']:<4}  over {item['over_tol_pct']:<4}  "
            f"dmg {item['damage_tol_pct']:<4}  "
            f"{'blind-ok' if item['allow_blind'] else 'no-blind':<8}  {item['mode']}"
        )
    print("Families: " + ", ".join(item["id"] for item in body["families"]))
    print("UOM: " + ", ".join(body["uoms"]))
    print(body["rule"])
    print("Known docks: " + ", ".join(sorted(PRESETS)))
