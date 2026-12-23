# WrapAudit

Pallet stretch-wrap integrity desk for a warehouse wrap lane.

WrapAudit is a dock-side “is this pallet wrapped well enough to ship?” planner. You describe the lane and the pallets that just came off the wrapper; it returns a containment score, exception stamps, and a station-first board.

It is a planner, not a WMS, a stretch-wrapper PLC, or a lab containment tester.

## How it works

1. **Pick a lane.** A preset sets film micron, wrap count, overlap, pretension, top and bottom anchors, whether the load must lock to the pallet, whether a top sheet or corner boards are required, wrap-station heads, whether hand wrap is allowed, a display crush cap, max height, and the base containment score. Override those fields on the desk when the lane is not the typical SOP.
2. **Score the wrap.** Containment is `film micron × effective wraps × (overlap / 50) × (pretension / 50) × method × 10`. Hand wrap is 0.75. Tears subtract a wrap; holes subtract two. Required containment is the lane base × family factor, plus height over 1200 mm and weight over 400 kg.
3. **Stamp the pallet.** Holes over the lane max, height over the wrapper max, or film under 70% of the lane micron (any under-spec film on export) → **REJECT** `quarantine`. Display wraps over the crush cap → **HOLD** `unwind`. Hand wrap on a machine-only lane → **HOLD** `send_machine`. Tears over max, short wraps / overlap / pretension / anchors, or a score under required → **REWRAP**. Missing lock, top sheet, or corner boards → **HOLD** (`rewrap` / `add_sheet` / `add_boards`). Film a little under spec on a dry lane can still **PASS** when the score covers. Otherwise **PASS** `ship`. VIP / SLA / hot SKUs / export turn a reject into **ESCALATE**. FIFO wrap stations fill the desk; a pallet that does not fit is **WAIT** (queued) and later pallets do not jump it.
4. **Stations first.** Open jobs with a wrap-station action sort export / VIP first, then earliest wrap time. PASS ships. HOLD kits. REWRAP goes back on the wrapper. REJECT quarantines. ESCALATE goes to a supervisor.

Export, yard, and cold destinations need a top sheet even on a dry lane. Export bottles need corner boards even when the lane itself does not.

### Lane presets

| Id | What | µm | Wraps | Ov | Hand | Sheet | Boards | Stn | Crush | Max H |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dry_dc` | Dry grocery outbound | 20 | 4 | 40% | yes +2 | no | no | 3 | — | 1800 |
| `export_box` | Export / container | 23 | 6 | 50% | no | yes | yes | 2 | — | 1600 |
| `cold_dc` | Frozen / cold wrap | 23 | 5 | 50% | yes +2 | yes | no | 2 | — | 1700 |
| `display_store` | Retail display wrap | 17 | 3 | 30% | yes +1 | no | no | 2 | 5 | 1400 |
| `bag_mill` | Bags / sacks wrap | 25 | 8 | 55% | yes +3 | no | no | 3 | — | 1500 |

Override `wrap_stations`, micron / wrap floors, `allow_hand`, `top_sheet`, `corner_boards`, `crush_max_wraps`, or `base_containment` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "WRAP-A",
    "preset": "dry_dc",
    "as_of": "2026-12-23T10:00"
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
      "film_micron": 20,
      "wraps": 4,
      "overlap_pct": 40,
      "pretension_pct": 40,
      "top_wraps": 2,
      "bottom_wraps": 2,
      "lock_to_pallet": true,
      "method": "machine",
      "wrapped_at": "2026-12-23T09:20"
    }
  ]
}
```

Pallet ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `cases`, `bottles`, `bags`, `mixed`, `display`. Destinations: `store`, `dc`, `export`, `yard`, `cold`. Methods: `machine`, `hand`. Customer class defaults to `standard` (`priority`, `sla`). Closed pallets need `closed_at`. Optional: `top_sheet`, `corner_boards`, `tears`, `holes`, `stations`, `hot_sku`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/wrapaudit`):

```bash
# List wrap-lane presets
PYTHONPATH=src python3 -m wrapaudit presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m wrapaudit plan examples/dry-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m wrapaudit plan examples/mixed-lane.json --json

# Local wrap-integrity desk
PYTHONPATH=src python3 -m wrapaudit serve --host 127.0.0.1 --port 8811
```

Then open [http://127.0.0.1:8811](http://127.0.0.1:8811).

On the page:

1. Pick a lane (default is dry grocery outbound) and the as-of time.
2. Edit the pallet table, or load `dry-ok`, `export-ok`, `cold-ok`, `display-ok`, `bag-ok`, `hand-ok`, `compensate-thin`, `thin-film`, `export-thin`, `puncture`, `overheight`, `tears-rewrap`, `short-wraps`, `missing-lock`, `missing-sheet`, `missing-boards`, `hand-export`, `display-crush`, `vip-escalate`, `hot-sku`, `slot-block`, or `mixed-lane`.
3. Click **Run plan**. Pass/rewrap totals, station slots, the containment map, and the wrap-first order update together.

CLI exit codes: `0` every open pallet can ship (PASS, or the lane is already wrapped), `2` at least one hold, rewrap, wait, reject, or escalate, `1` usage or parse error.

### Optional install

```bash
pip install -e .
wrapaudit plan examples/dry-ok.json
wrapaudit serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-spec dry / export / cold / display / bag lanes, hand wrap with extra revolutions, thin film that still scores, dangerously thin film, export that will not compensate, puncture, over-height, tears, short wraps, missing lock / sheet / boards, hand wrap sent to the machine, display crush unwind, VIP and hot-SKU escalate, FIFO stations that do not skip a wide job, overflow that does not hide a reject, closed wrapped lanes, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/dry-ok.json` | 20 µm, 4 wraps, 40/40, locked to pallet → **PASS**, ship (exit 0) |
| `examples/export-ok.json` | 23 µm, 6 wraps, sheet + boards → **PASS** (exit 0) |
| `examples/cold-ok.json` | Frozen lane, top sheet on → **PASS** (exit 0) |
| `examples/display-ok.json` | Light retail wrap under crush cap → **PASS** (exit 0) |
| `examples/bag-ok.json` | 25 µm, 8 wraps on sacks → **PASS** (exit 0) |
| `examples/hand-ok.json` | Hand wrap with +2 revolutions → **PASS** (exit 0) |
| `examples/compensate-thin.json` | 17 µm on dry, extra wraps cover the score → **PASS** (exit 0) |
| `examples/thin-film.json` | 12 µm under the 70% floor → **REJECT** (exit 2) |
| `examples/export-thin.json` | 20 µm on export, no compensate → **ESCALATE** (exit 2) |
| `examples/puncture.json` | 2 holes → **REJECT** (exit 2) |
| `examples/overheight.json` | 2000 mm over 1800 mm wrapper → **REJECT** (exit 2) |
| `examples/tears-rewrap.json` | 2 tears → **REWRAP** (exit 2) |
| `examples/short-wraps.json` | 2 of 4 wraps → **REWRAP** (exit 2) |
| `examples/missing-lock.json` | Skirt not locked to pallet → **HOLD** rewrap (exit 2) |
| `examples/missing-sheet.json` | Export dest on a dry lane, no sheet → **HOLD** add sheet (exit 2) |
| `examples/missing-boards.json` | Export bottles, no corner boards → **HOLD** add boards (exit 2) |
| `examples/hand-export.json` | Hand wrap on export lane → **HOLD** send machine (exit 2) |
| `examples/display-crush.json` | 8 wraps over display cap 5 → **HOLD** unwind (exit 2) |
| `examples/vip-escalate.json` | SLA customer, 1 hole → **ESCALATE** (exit 2) |
| `examples/hot-sku.json` | Hot banana case, 1 hole → **ESCALATE** (exit 2) |
| `examples/slot-block.json` | 2 stations, early job takes both, late REWRAP queues → **WAIT** (exit 2) |
| `examples/mixed-lane.json` | Pass / hold / rewrap / queued / reject / already wrapped (exit 2) |

## Limits

- Planning desk: good for a fast wrap-integrity screen, not a wrapper PLC, a lab containment test, or a carrier claim file.
- Containment is a film × wrap × overlap × pretension score, not a measured force (no load-cell ring, no ASTM D4649).
- One lane, one board. Film grade, pre-stretch percentage beyond the pretension field, and live wrapper recipes are out of scope.
