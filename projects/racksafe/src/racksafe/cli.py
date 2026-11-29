"""Command line for RackSafe."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import BEAMS, FRAMES, presets_payload
from .check import check
from .model import Bay
from .report import text_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="racksafe",
        description="Check pallet loads against selective-rack beam and frame ratings.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check_cmd = sub.add_parser("check", help="Check a bay JSON file")
    check_cmd.add_argument("path", type=Path)
    check_cmd.add_argument("--json", action="store_true", help="Print machine-readable result")

    sub.add_parser("presets", help="List beam-pair and upright-frame presets")

    serve = sub.add_parser("serve", help="Open the local rack desk")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8799)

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
        result = check(Bay.from_dict(payload))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError) as exc:
        sys.stderr.write(f"racksafe: {exc}\n")
        return 1
    if args.json:
        json.dump(result.as_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(text_report(result))
    return 0 if result.all_ok else 2


def _print_presets() -> None:
    body = presets_payload()
    print("Beam pairs (capacity per pair, uniformly distributed)")
    for item in body["beams"]:
        print(
            f"  {item['id']:<14} {item['name']:<28} "
            f"{item['length_mm']:>4} mm  face {item['face_height_mm']:>3} mm  "
            f"{item['capacity_kg']:>6g} kg  ~{item['typical_pallets']} pal"
        )
    print("Upright frames (all beam levels combined; floor load excluded)")
    for item in body["frames"]:
        print(
            f"  {item['id']:<14} {item['name']:<28} "
            f"{item['height_mm']:>4} x {item['depth_mm']:<4} mm  "
            f"{item['capacity_kg']:>6g} kg"
        )
    print(body["rule"])
    print("Known beams: " + ", ".join(sorted(BEAMS)))
    print("Known frames: " + ", ".join(sorted(FRAMES)))
