# AsnGap

Inbound ASN vs physical count desk for a receiving dock.

AsnGap is a clerk-side “does the trailer match the ASN?” planner. You describe the dock and the lines that arrived; it returns remaining receive-SLA minutes, OS&D stamps, and a receive-first board.

It is a planner, not a WMS, a TMS, or a claims system.

## How it works

1. **Pick a dock.** A preset sets pallet slots, receive SLA, the watch window, and short / over / damage percents. Override `slots` or the percents on the desk when the door is not the typical dock.
2. **Count against the ASN.** Each line has expected qty and, once counted, physical qty plus damaged. Good units are counted minus damaged. Case UOM multiplies by `pack` so the desk always compares eaches.
3. **Stamp the line.** Good qty inside short and over tolerance, and damage at or under the damage percent → **MATCH** (receive). Short beyond tolerance, or expected with a zero count → **SHORT** / **MISSING** (claim). Over beyond tolerance → **OVER** (hold extra). Damage over the damage percent, or any damage on a zero-tolerance dock → **DAMAGE**. Counted with no ASN qty → **BLIND** (quarantine), even on a parcel hub. A missing count holds the line. A broken seal on an otherwise matching line is **HOLD**. Inside the watch window is **WATCH**. Past the receive SLA, still uncounted, is **LATE**. FIFO slots fill the dock; overflow is **WAIT**. Vendor-watch halves the short tolerance.
4. **Receive first.** Open lines with action `receive` sort oldest arrival first, then line id. WATCH and LATE are chased. SHORT and MISSING are claimed. OVER is held. DAMAGE is OS&D. BLIND is quarantined.

### Dock presets

| Id | What | SLA | Watch | Slots | Short | Over | Damage | Blind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `grocery_dc` | Grocery DC receiving | 4 h | 45 min | 12 | 0% | 0% | 0% | no |
| `produce_dc` | Produce receiving | 90 min | 20 min | 8 | 3% | 2% | 5% | no |
| `crossdock` | Cross-dock inbound | 60 min | 15 min | 6 | 0% | 0% | 0% | no |
| `pharma_dc` | GDP receiving | 30 min | 10 min | 4 | 0% | 0% | 0% | no |
| `parcel_hub` | Parcel inbound hub | 2 h | 20 min | 16 | 1% | 1% | 2% | yes |

`allow_blind` on a parcel hub does not post unexpected cartons; they still quarantine. Override `slots`, `receive_sla_min`, `watch_min`, `short_tol_pct`, `over_tol_pct`, or `damage_tol_pct` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "DOCK-3",
    "preset": "grocery_dc",
    "as_of": "2026-12-19T10:00"
  },
  "lines": [
    {
      "line_id": "A-101",
      "sku": "RICE-10KG",
      "family": "dry_grocery",
      "vendor": "Northline Dry",
      "expected": 200,
      "counted": 200,
      "damaged": 0,
      "pallets": 4,
      "arrived_at": "2026-12-19T08:00"
    }
  ]
}
```

Line ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `dry_grocery`, `produce`, `dairy`, `meat`, `frozen`, `pharma`, `parcel`. Omit `counted` until the clerk finishes the count (zero means counted zero). Closed lines need `closed_at`. Optional: `lot`, `uom` (`each` or `case`), `pack`, `seal_ok`, `vendor_watch`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/asngap`):

```bash
# List inbound dock presets
PYTHONPATH=src python3 -m asngap presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m asngap plan examples/grocery-clear.json

# Same result as JSON
PYTHONPATH=src python3 -m asngap plan examples/mixed-dock.json --json

# Local ASN vs count desk
PYTHONPATH=src python3 -m asngap serve --host 127.0.0.1 --port 8809
```

Then open [http://127.0.0.1:8809](http://127.0.0.1:8809).

On the page:

1. Pick a dock (default is grocery DC) and the as-of time.
2. Edit the line table, or load `grocery-clear`, `produce-shrink`, `grocery-short`, `grocery-over`, `blind-sku`, `missing-sku`, `damage-hold`, `late-count`, `seal-hold`, `case-pack`, or `mixed-dock`.
3. Click **Run plan**. Match/short counts, slots, the receive-clock map, and the receive-first order update together.

CLI exit codes: `0` every open line is ready to receive (or the dock is already clear), `2` at least one watch, hold, late, short, over, damage, missing, blind, or queued line, `1` usage or parse error.

### Optional install

```bash
pip install -e .
asngap plan examples/grocery-clear.json
asngap serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes a clear grocery match, produce shrink inside 3%, grocery short/over, blind and missing SKUs, zero-tolerance damage, late uncounted clock, seal hold, case-pack eaches, FIFO slots that do not skip a wide line, vendor-watch half short tolerance, overflow that does not hide a short, closed posted/claimed lines, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/grocery-clear.json` | 200 + 80 grocery eaches, counted equal, 2 h on a 4 h SLA → **MATCH**, receive (exit 0) |
| `examples/produce-shrink.json` | 97 / 100 romaine on a 3% produce dock → **MATCH** (exit 0) |
| `examples/case-pack.json` | 10 cases × 12 = 120 eaches, counted equal → **MATCH** (exit 0) |
| `examples/grocery-short.json` | 114 / 120 flour, grocery 0% short tol → **SHORT**, claim (exit 2) |
| `examples/grocery-over.json` | 54 / 48 oil → **OVER**, hold extra (exit 2) |
| `examples/blind-sku.json` | Counted 16 with ASN 0 → **BLIND**, quarantine (exit 2) |
| `examples/missing-sku.json` | ASN 40, counted 0 → **MISSING**, claim (exit 2) |
| `examples/damage-hold.json` | 8 / 96 jars damaged on 0% grocery → **DAMAGE** (exit 2) |
| `examples/late-count.json` | Uncounted, 5 h on a 4 h SLA → **LATE**, escalate (exit 2) |
| `examples/seal-hold.json` | Count matches, seal broke → **HOLD**, wait_seal (exit 2) |
| `examples/mixed-dock.json` | Match / short / over / damage / missing / blind / overflow / already posted → receive `L-MATCH` (exit 2) |

## Limits

- Planning desk: good for a fast OS&D screen, not a WMS receive, a claims portal, or a vendor scorecard.
- Tolerances are simple percents, not catch-weight (see ScaleGate) or GS1-128 lint (see Gs1Lint).
- One dock, one SLA. Per-door congestion, photo storage, and EDI 861 are out of scope.
- Blind lines always quarantine; `allow_blind` only describes hubs that see more of them.
