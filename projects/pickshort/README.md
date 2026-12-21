# PickShort

Short-pick exception desk for a warehouse pick wave.

PickShort is a clerk-side “the picker came back short — now what?” planner. You describe the floor and the lines that missed qty; it returns remaining cutoff minutes, exception stamps, and a replen-first board.

It is a planner, not a WMS, a labor system, or a customer-service portal.

## How it works

1. **Pick a floor.** A preset sets replen-walker slots, the wait window for inbound/replen ETA, the watch window before cutoff, and whether the floor substitutes, splits, cycle-counts an empty face that still shows system qty, or drops a line. Override `replen_slots` or the flags on the desk when the wave is not the typical floor.
2. **Measure the short.** Each line has ordered qty and picked qty. Short units are ordered minus picked. Case UOM multiplies by `pack` so the desk always compares eaches. Reserve qty and substitute qty use the same UOM.
3. **Stamp the line.** Picked in full → **CLEAR**. A picker-empty face that still shows system on-hand (and the floor counts on empty), a wrong lot, or an explicit system-vs-physical miss → **COUNT** (freeze the face). Reserve that covers the short → **FILL** (replen then finish). An inbound ETA inside the wait window, and outside the watch window before cutoff, → **WAIT**. An allowed substitute that covers the short → **SUB**. A partial pick with no other path, on a floor that splits → **SPLIT**. Past cutoff, or no path left, **DROP**s a standard line. VIP / SLA customers, hot SKUs, and GDP floors that will not drop → **ESCALATE**. FIFO replen walkers fill the desk; a line that does not fit is **WAIT** (queued) and later lines do not jump it.
4. **Replen first.** Open lines with action `replen_pick` sort soonest cutoff first, then line id. COUNT freezes. WAIT is chased. SUB substitutes. SPLIT backorders. DROP short-ships. ESCALATE goes to a supervisor.

### Floor presets

| Id | What | Wait | Watch | Walkers | Sub | Split | Count empty | Drop |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `grocery_dc` | Grocery DC pick | 45 min | 20 min | 4 | no | yes | yes | yes |
| `ecom_fc` | E-commerce FC pick | 20 min | 15 min | 8 | yes | yes | yes | yes |
| `pharma_dc` | GDP / pharma pick | 15 min | 10 min | 2 | no | no | yes | no |
| `cold_dc` | Frozen / cold pick | 30 min | 15 min | 3 | no | yes | yes | yes |
| `threepl` | 3PL mixed pick | 60 min | 25 min | 6 | yes | yes | no | yes |

`count_on_empty` on a 3PL skips the empty-face freeze when system qty remains; wrong-lot and system-vs-physical still freeze. Override `replen_slots`, `wait_min`, `watch_min`, `allow_sub`, `allow_split`, `count_on_empty`, or `drop_ok` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "WAVE-A",
    "preset": "grocery_dc",
    "as_of": "2026-12-21T14:00"
  },
  "lines": [
    {
      "line_id": "P-101",
      "order_id": "SO-4401",
      "sku": "RICE-10KG",
      "family": "dry_grocery",
      "customer": "Metro Grocers",
      "ordered": 24,
      "picked": 10,
      "face_on_hand": 0,
      "reserve_qty": 20,
      "reason": "empty_face",
      "cutoff_at": "2026-12-21T16:00",
      "picked_at": "2026-12-21T13:40"
    }
  ]
}
```

Line ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `dry_grocery`, `produce`, `dairy`, `meat`, `frozen`, `pharma`, `parcel`. Reasons: `empty_face`, `damaged`, `wrong_lot`, `system_vs_physical`, `lot_expired`. Customer class defaults to `standard` (`priority`, `sla`). Closed lines need `closed_at`. Optional: `uom` (`each` or `case`), `pack`, `walkers`, `replen_eta_min`, `substitute_sku`, `substitute_qty`, `hot_sku`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/pickshort`):

```bash
# List pick-floor presets
PYTHONPATH=src python3 -m pickshort presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m pickshort plan examples/grocery-fill.json

# Same result as JSON
PYTHONPATH=src python3 -m pickshort plan examples/mixed-wave.json --json

# Local short-pick desk
PYTHONPATH=src python3 -m pickshort serve --host 127.0.0.1 --port 8810
```

Then open [http://127.0.0.1:8810](http://127.0.0.1:8810).

On the page:

1. Pick a floor (default is grocery DC) and the as-of time.
2. Edit the line table, or load `grocery-fill`, `case-pack`, `ecom-sub`, `grocery-split`, `empty-count`, `wait-replen`, `wait-too-close`, `past-cutoff`, `vip-escalate`, `pharma-no-sub`, `slot-block`, `threepl-empty`, `wrong-lot`, `hot-sku`, `lot-expired`, or `mixed-wave`.
3. Click **Run plan**. Fill/count totals, walker slots, the cutoff-clock map, and the replen-first order update together.

CLI exit codes: `0` every open line can finish the original SKU this wave (CLEAR or FILL, or the wave is already filled), `2` at least one wait, sub, split, count, drop, escalate, or queued line, `1` usage or parse error.

### Optional install

```bash
pip install -e .
pickshort plan examples/grocery-fill.json
pickshort serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes a grocery reserve fill, case-pack eaches, e-com substitute, grocery split, empty-face freeze, 3PL skip-empty, wait inside the window, wait too close to cutoff, past-cutoff drop even with reserve, VIP escalate, GDP no-sub no-drop, FIFO walkers that do not skip a wide line, hot-SKU escalate, expired lot that uses reserve, wrong-lot freeze, overflow that does not hide a count, closed filled lines, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/grocery-fill.json` | 10 / 24 rice, empty face, reserve 20, 2 h to cutoff → **FILL**, replen (exit 0) |
| `examples/case-pack.json` | 2 / 4 cases × 6 = 12 eaches short, reserve 3 cases → **FILL** (exit 0) |
| `examples/lot-expired.json` | Frozen peas, expired face, reserve 14 → **FILL** (exit 0) |
| `examples/threepl-empty.json` | Empty face still shows 8, 3PL skips count, reserve covers → **FILL** (exit 0) |
| `examples/ecom-sub.json` | 0 / 3 mugs, substitute navy 5, e-com allows sub → **SUB** (exit 2) |
| `examples/grocery-split.json` | 6 / 10 flour, no reserve, grocery splits → **SPLIT** (exit 2) |
| `examples/empty-count.json` | Empty face, system 12, grocery counts on empty → **COUNT** (exit 2) |
| `examples/wrong-lot.json` | Wrong lot in the dairy face → **COUNT** (exit 2) |
| `examples/wait-replen.json` | ETA 25 min, wait 45, 2 h to cutoff → **WAIT** (exit 2) |
| `examples/wait-too-close.json` | ETA 25 min, 15 min to cutoff, watch 20 → **SPLIT** (exit 2) |
| `examples/past-cutoff.json` | Cutoff 60 min ago, reserve sitting unused → **DROP** (exit 2) |
| `examples/vip-escalate.json` | SLA customer, no stock → **ESCALATE** (exit 2) |
| `examples/pharma-no-sub.json` | Substitute present, GDP will not sub or drop → **ESCALATE** (exit 2) |
| `examples/hot-sku.json` | Hot banana case, no stock → **ESCALATE** (exit 2) |
| `examples/slot-block.json` | 2 walkers, early line takes both, late FILL queues → **WAIT** (exit 2) |
| `examples/mixed-wave.json` | Clear / fill / count / split / queued / drop / already filled → replen `L-FILL` (exit 2) |

## Limits

- Planning desk: good for a fast short-pick screen, not a WMS pick confirm, a labor standard, or a customer notification.
- Substitutes are a yes/no cover check, not a dietary or lot-equivalence engine (see MixRule / LotDraw).
- One wave, one wait window. Per-aisle congestion, picker travel, and live inventory snapshots are out of scope.
- Past cutoff never FILLs from reserve: that wave already missed the door.
