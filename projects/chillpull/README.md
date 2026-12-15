# ChillPull

Blast-freezer pull-time planner for a blast cell, a cook-chill tunnel, a spiral IQF, or a plate freezer.

ChillPull is a clerk-side “when do I pull this lot, and is the cook-chill window still legal?” desk. You describe the cell and the lots on the floor; it returns pull times, remaining minutes, food-safety flags, slot overflow, and a pull-first board.

It is a planner, not a WMS, a PLC, or a probe log.

## How it works

1. **Pick a cell.** A preset sets air temperature, pallet slots, the watch window, how long a lot may sit after it is ready (over-freeze), max dwell, door style, and freeze vs chill. Override `air_c` or `slots` on the desk when the room is not the typical cell.
2. **Count pull time.** Time in the cell is Newton's cooling down to the freeze point, a Plank-style latent hold scaled by thickness and water fraction, then Newton's cooling to target. IQF pieces are minutes; cartons are a couple of hours; a whole-pallet core is slow on purpose — the desk tells you to break it down. Default target is **-18°C** in a freezer and **3°C** in the cook-chill cell.
3. **Stamp the lot.** Remaining minutes above the watch window is **OK**. At or under the watch window is **WATCH**. Core at target is **READY**. A QA / metal / allergen / cross-contam hold is **HOLD** and comes off the pull board. Past the over-freeze window, or past max dwell, is **LATE**. Cook-chill lots that miss **57°C→21°C in 120 min** or **21°C→5°C in 240 min** (FDA Food Code) are **UNSAFE**. FIFO slots fill the cell; overflow is **WAIT**.
4. **Keep the cell honest.** Raw (poultry, beef, seafood) and RTE (cooked, bakery, dairy) cannot share a cell — RTE is blocked with `cross_contam`. Produce may sit with either. A shared door does not add a time tax; ready lots should still be staged together.
5. **Pull first.** Open lots that are not on hold and not queued sort soonest remaining minutes first, then lot id. READY and LATE recommend **pull_now**. WATCH is **stage_pull**. UNSAFE is **dump**.

### Cell presets

| Id | What | Air | Slots | Watch | Over-freeze | Max dwell | Door |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `blast_std` | Standard blast cell | -35°C | 12 | 20 min | 90 min | 24 h | shared |
| `blast_deep` | Deep blast | -40°C | 8 | 15 min | 60 min | 18 h | shared |
| `chill_cook` | Blast chiller (cook-chill) | -5°C | 10 | 15 min | 30 min | 6 h | racked |
| `spiral_iqf` | Spiral IQF | -40°C | 4 | 5 min | 20 min | 2 h | continuous |
| `plate_block` | Plate freezer | -35°C | 6 | 20 min | 60 min | 12 h | racked |

Override `air_c`, `slots`, `watch_min`, `overfreeze_min`, or `max_dwell_min` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "CELL-A",
    "preset": "blast_std",
    "as_of": "2026-12-15T08:00"
  },
  "lots": [
    {
      "lot_id": "L-4102",
      "sku": "CHX-THIGH-10",
      "family": "poultry",
      "form": "carton",
      "thickness_mm": 80,
      "start_c": 4,
      "pallets": 4,
      "admitted_at": "2026-12-15T06:30",
      "status": "in_cell"
    }
  ]
}
```

Lot ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `poultry`, `beef`, `seafood`, `veg`, `bakery`, `dairy`, `cooked_rte`. Forms: `iqf_piece`, `carton`, `tote`, `plate_block`, `pallet`. Holds: `qa_hold`, `metal_detect`, `allergen_flush`. Closed lots need `pulled_at`. Optional `target_c` overrides the preset default.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/chillpull`):

```bash
# List blast-cell presets
PYTHONPATH=src python3 -m chillpull presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m chillpull plan examples/poultry-carton.json

# Same result as JSON
PYTHONPATH=src python3 -m chillpull plan examples/mixed-cell.json --json

# Local blast-freezer desk
PYTHONPATH=src python3 -m chillpull serve --host 127.0.0.1 --port 8807
```

Then open [http://127.0.0.1:8807](http://127.0.0.1:8807).

On the page:

1. Pick a cell (default is the standard blast) and the as-of time.
2. Edit the lot table, or load `poultry-carton`, `watch-iqf`, `cook-chill-ok`, `cook-chill-unsafe`, `qa-hold`, `overdue-pull`, or `mixed-cell`.
3. Click **Run plan**. Ready/watch counts, slots, the dwell map, and the pull-first order update together.

CLI exit codes: `0` every open lot is still on track, `2` at least one watch, ready, hold, late, unsafe, or queued lot, `1` usage or parse error.

### Optional install

```bash
pip install -e .
chillpull plan examples/poultry-carton.json
chillpull serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes carton freeze time, IQF watch window, cook-chill FDA 2 h / 4 h split, whole-pallet cook-chill dump, metal-detect block, over-freeze LATE, max-dwell while still chilling, FIFO slots that do not skip a wide lot, raw/RTE cross-contam, produce sharing with raw, air warmer than target, pulled lots clearing the cell, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/poultry-carton.json` | 80 mm poultry cartons into a -35°C blast, admitted 06:30, as-of 08:00 → 118.7 min cycle, **OK**, 29 min left (exit 0) |
| `examples/watch-iqf.json` | 15 mm IQF peas on the spiral, admitted 07:55 → 9.7 min cycle, 5 min left → **WATCH**, stage pull (exit 2) |
| `examples/cook-chill-ok.json` | Cooked stew carton 70°C→3°C → 57→21 in 60.8 min, 21→5 in 66.9 min, **OK** (exit 0) |
| `examples/cook-chill-unsafe.json` | Whole-pallet lasagna in the chiller → 417 min through 57→21 → **UNSAFE**, dump (exit 2) |
| `examples/qa-hold.json` | Poultry carton already at target with a metal-detect hold → **HOLD**, empty pull board (exit 2) |
| `examples/overdue-pull.json` | Same carton admitted 04:30 → 91 min past pull → **LATE** (exit 2) |
| `examples/mixed-cell.json` | Late / ready / watch / ok poultry, metal-detect hold, RTE blocked, 2-pallet overflow, one pulled → pull `L-LATE → L-READY → L-WATCH → L-OK` (exit 2) |

## Limits

- Planning desk: good for a fast cell review, not a probe, a PLC, or a batch record.
- Newton's cooling plus a Plank-style latent term — not a CFD model. Air velocity, carton voids, and sugar/salt freeze-point depression are out of scope.
- One cell, one air set-point. Per-rack probes, defrost interrupts, and door-open recovery are out of scope.
- The 57/21/5 windows follow the FDA Food Code sketch, not a particular USDA establishment's HACCP plan.
