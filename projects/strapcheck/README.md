# StrapCheck

Pallet banding / strapping integrity desk for a warehouse strap lane.

StrapCheck is a dock-side “is this pallet banded well enough to ship?” planner. You describe the lane and the pallets that just came off the strapper; it returns a banding score, exception stamps, and a station-first board.

It is a planner, not a WMS, a strap-head PLC, or a lab tensile tester.

## How it works

1. **Pick a lane.** A preset sets strap width, vertical and girth counts, tension, whether edge protectors are required, whether the lane is steel-only, whether hand strap is allowed, strap-station heads, a brick crush cap, max height, and the base banding score. Override those fields on the desk when the lane is not the typical SOP.
2. **Score the band.** Banding is `width mm × effective straps × (tension N / 1000) × material × method × 10`. Steel is 1.4, PET is 1.0, PP is 0.7. Hand strap is 0.75. Effective straps are vertical plus half the girth straps, minus broken, minus two per cut. Required containment is the lane base × family factor, plus height over 1200 mm and weight over 400 kg.
3. **Stamp the pallet.** Cut straps over the lane max, height over the strap-head max, PP/PET on a steel-only lane, or width under 70% of the lane millimetres (any under-spec width on export / lumber / coil) → **REJECT** `quarantine`. Brick tension over the crush cap → **HOLD** `retension`. Hand strap on a machine-only lane → **HOLD** `send_machine`. Broken straps, short vertical / girth / tension, or a score under required → **RESTRAP**. Missing edge protectors, missing girth, or a buckle on export / steel → **HOLD** (`add_edges` / `add_girth` / `reseal`). Width a little under spec on a dry lane can still **PASS** when the score covers. Otherwise **PASS** `ship`. VIP / SLA / hot SKUs / export turn a reject into **ESCALATE**. FIFO strap stations fill the desk; a pallet that does not fit is **WAIT** (queued) and later pallets do not jump it.
4. **Stations first.** Open jobs with a strap-station action sort export / VIP first, then earliest strap time. PASS ships. HOLD kits. RESTRAP goes back on the head. REJECT quarantines. ESCALATE goes to a supervisor.

Export dest needs edge protectors and a girth strap even on a dry lane. Lumber and coil families need both even when the lane itself does not. Steel band needs a metal or notch seal.

### Lane presets

| Id | What | Mat | mm | V | H | N | Hand | Edges | Stn | Crush | Max H |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dry_dc` | Dry grocery outbound | any | 16 | 2 | 0 | 2000 | yes +1 | no | 3 | — | 1800 |
| `export_box` | Export / container | any | 19 | 4 | 2 | 2800 | no | yes | 2 | — | 1600 |
| `lumber_yard` | Lumber / timber | steel | 19 | 4 | 2 | 4500 | yes +1 | yes | 2 | — | 1400 |
| `brick_mill` | Brick / block mill | any | 16 | 3 | 1 | 2500 | yes +1 | yes | 2 | 4000 N | 1500 |
| `coil_pad` | Coil / drum banding | steel | 32 | 2 | 2 | 6000 | no | yes | 2 | — | 1300 |

Override `strap_stations`, width / strap / tension floors, `allow_hand`, `edge_protectors`, `steel_only`, `crush_max_tension_n`, or `base_containment` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "STRAP-A",
    "preset": "dry_dc",
    "as_of": "2026-12-25T10:00"
  },
  "pallets": [
    {
      "pallet_id": "PAL-01",
      "sku": "RICE-10KG",
      "family": "cases",
      "customer": "Metro Grocers",
      "dest": "dc",
      "height_mm": 1440,
      "weight_kg": 500,
      "material": "pet",
      "width_mm": 16,
      "vertical": 2,
      "horizontal": 0,
      "tension_n": 2000,
      "seal": "friction",
      "edge_protectors": false,
      "method": "machine",
      "strapped_at": "2026-12-25T09:20"
    }
  ]
}
```

Pallet ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `cases`, `lumber`, `brick`, `coil`, `bags`, `mixed`. Destinations: `store`, `dc`, `export`, `yard`, `mill`. Materials: `pet`, `pp`, `steel`. Seals: `friction`, `metal`, `buckle`, `notch`. Methods: `machine`, `hand`. Customer class defaults to `standard` (`priority`, `sla`). Closed pallets need `closed_at`. Optional: `broken`, `cut`, `stations`, `hot_sku`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/strapcheck`):

```bash
# List strap-lane presets
PYTHONPATH=src python3 -m strapcheck presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m strapcheck plan examples/dry-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m strapcheck plan examples/mixed-lane.json --json

# Local strap-integrity desk
PYTHONPATH=src python3 -m strapcheck serve --host 127.0.0.1 --port 8812
```

Then open [http://127.0.0.1:8812](http://127.0.0.1:8812).

On the page:

1. Pick a lane (default is dry grocery outbound) and the as-of time.
2. Edit the pallet table, or load `dry-ok`, `export-ok`, `lumber-ok`, `brick-ok`, `coil-ok`, `hand-ok`, `compensate-narrow`, `pp-ok`, `narrow-strap`, `export-narrow`, `pp-on-steel`, `cut-straps`, `overheight`, `broken-restrap`, `short-vertical`, `missing-edges`, `missing-girth`, `buckle-export`, `hand-export`, `brick-crush`, `vip-escalate`, `hot-sku`, `slot-block`, or `mixed-lane`.
3. Click **Run plan**. Pass/restrap totals, station slots, the banding map, and the strap-first order update together.

CLI exit codes: `0` every open pallet can ship (PASS, or the lane is already strapped), `2` at least one hold, restrap, wait, reject, or escalate, `1` usage or parse error.

### Optional install

```bash
pip install -e .
strapcheck plan examples/dry-ok.json
strapcheck serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-spec dry / export / lumber / brick / coil lanes, hand strap with extra verticals, narrow PET that still scores, PP that covers with extra straps, dangerously narrow strap, export that will not compensate, PP on a steel-only lane, cut straps, over-height, broken straps, short vertical, missing edges / girth, buckle on export, hand strap sent to the machine, brick crush retension, VIP and hot-SKU escalate, FIFO stations that do not skip a wide job, overflow that does not hide a reject, closed strapped lanes, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/dry-ok.json` | 16 mm PET, 2 vertical, 2000 N, friction → **PASS**, ship (exit 0) |
| `examples/export-ok.json` | 19 mm, 4+2, edges + girth → **PASS** (exit 0) |
| `examples/lumber-ok.json` | 19 mm steel, metal seal, edges → **PASS** (exit 0) |
| `examples/brick-ok.json` | 16 mm PET under crush cap → **PASS** (exit 0) |
| `examples/coil-ok.json` | 32 mm steel, 6000 N → **PASS** (exit 0) |
| `examples/hand-ok.json` | Hand strap with +1 vertical → **PASS** (exit 0) |
| `examples/compensate-narrow.json` | 12 mm on dry, extra straps cover the score → **PASS** (exit 0) |
| `examples/pp-ok.json` | PP on dry with extra straps → **PASS** (exit 0) |
| `examples/narrow-strap.json` | 9 mm under the 70% floor → **REJECT** (exit 2) |
| `examples/export-narrow.json` | 16 mm on export, no compensate → **ESCALATE** (exit 2) |
| `examples/pp-on-steel.json` | PP on lumber steel-only lane → **REJECT** (exit 2) |
| `examples/cut-straps.json` | 2 cuts → **REJECT** (exit 2) |
| `examples/overheight.json` | 2000 mm over 1800 mm head → **REJECT** (exit 2) |
| `examples/broken-restrap.json` | 2 broken → **RESTRAP** (exit 2) |
| `examples/short-vertical.json` | 1 of 2 vertical → **RESTRAP** (exit 2) |
| `examples/missing-edges.json` | Export dest on a dry lane, no edges → **HOLD** add edges (exit 2) |
| `examples/missing-girth.json` | Export dest, no girth → **HOLD** add girth (exit 2) |
| `examples/buckle-export.json` | Buckle on export dest → **HOLD** reseal (exit 2) |
| `examples/hand-export.json` | Hand strap on export lane → **HOLD** send machine (exit 2) |
| `examples/brick-crush.json` | 5000 N over brick cap 4000 → **HOLD** retension (exit 2) |
| `examples/vip-escalate.json` | SLA customer, 1 cut → **ESCALATE** (exit 2) |
| `examples/hot-sku.json` | Hot banana case, 1 cut → **ESCALATE** (exit 2) |
| `examples/slot-block.json` | 2 stations, early job takes both, late RESTRAP queues → **WAIT** (exit 2) |
| `examples/mixed-lane.json` | Pass / hold / restrap / queued / reject / already strapped (exit 2) |

## Limits

- Planning desk: good for a fast banding-integrity screen, not a strap-head PLC, a lab tensile test, or a carrier claim file.
- Banding is a width × strap × tension score, not a measured force (no load-cell, no ASTM D3953).
- One lane, one board. Strap grade beyond PET / PP / steel, pre-stretch beyond the tension field, and live head recipes are out of scope.
