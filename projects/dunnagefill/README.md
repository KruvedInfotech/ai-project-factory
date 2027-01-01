# DunnageFill

Void-fill / air-pillow / kraft / dunnage-bag planner for a pack bench or trailer desk.

DunnageFill is a dock-side “how do we fill this void?” planner. You describe the lane and the cartons or trailers that just came off the pack line; it returns a fill, a unit count, exception stamps, and a station-first board.

It is a planner, not a WMS, a pillow inflator, or a load-securement lab.

## How it works

1. **Pick a lane.** A preset sets the default fill, the skip-void ratio (tight pack ships with nothing), the max void before restow, the cover floor, pack-station heads, whether the lane is food-grade, whether foam-in-place is allowed, and the inflatable-bag gap window. Override those fields on the desk when the SOP is not the typical one.
2. **Measure the void.** Void is the cargo box minus the cargo cube, or the sum of named end / side / top gaps. End and side gaps between 80 mm and 400 mm take a dunnage bag; wider than 400 mm on a trailer / ocean desk cannot be braced.
3. **Choose a fill.** Air pillows are 1 L × 0.80. Kraft pads are 1.5 L × 0.80. Honeycomb sheets are 2.4 L × 0.70. Foam kits are 8 L × 0.95. Bags and blocking count gaps, not litres. Cover must reach the lane floor (85%).
4. **Stamp the job.** Peanuts always **REJECT** `quarantine`. Void over the lane max on a parcel / grocery / export carton → **HOLD** `restow`. A trailer / ocean gap over the bag window → **REJECT**. Food-grade lanes take kraft only; glass cannot ride shifting pillows when void is over 20%; liquids and steel need bags or blocking. Wet kraft / honeycomb → **HOLD** `wrap_first`. Export / ocean lumber without ISPM-15 → **HOLD** `add_ispm`. Short of the unit count → **REFILL** `add_fill`. Tight void → **PASS** `skip`. Otherwise **PASS** `fill`. VIP / SLA / hot SKUs / hazmat / ocean turn a reject into **ESCALATE**. FIFO fill stations take fill / restow / switch / wrap / ISPM / add-fill jobs; a job that does not fit is **WAIT** and later jobs do not jump it.
5. **Stations first.** Open jobs with a fill-station action sort ocean / trailer / export / VIP first, then earliest arrival. PASS skip ships. PASS fill and HOLD kits occupy a head. REFILL goes back for more dunnage. REJECT quarantines. ESCALATE goes to a supervisor.

### Lane presets

| Id | What | Default fill | Skip | Max void | Stn | Food | Foam | Bag window |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `parcel_bench` | Parcel pack bench | air pillow | 8% | 45% | 3 | no | yes | 80–400 mm |
| `grocery_dc` | Grocery outbound | kraft | 6% | 40% | 3 | yes | no | 80–400 mm |
| `export_box` | Export carton / pallet | honeycomb | 5% | 35% | 2 | no | no | 80–400 mm |
| `trailer_ftl` | FTL trailer | dunnage bag | 3% | 25% | 2 | no | no | 80–400 mm |
| `ocean_box` | Ocean container | dunnage bag | 3% | 20% | 2 | no | no | 80–400 mm |

Override `fill_stations`, `skip_void`, `max_void`, `cover`, `default_fill`, `food_grade`, `allow_foam`, or the bag window on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "PACK-A",
    "preset": "parcel_bench",
    "as_of": "2027-01-01T10:00"
  },
  "jobs": [
    {
      "job_id": "CTN-01",
      "sku": "MUG-SET",
      "family": "cases",
      "customer": "Metro Grocers",
      "dest": "parcel",
      "box_l_mm": 400,
      "box_w_mm": 300,
      "box_h_mm": 250,
      "cargo_l_mm": 360,
      "cargo_w_mm": 270,
      "cargo_h_mm": 210,
      "weight_kg": 4.2,
      "material": "auto",
      "arrived_at": "2027-01-01T09:20"
    }
  ]
}
```

Job ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `cases`, `glass`, `food`, `electronics`, `liquid`, `steel`, `mixed`. Destinations: `parcel`, `store`, `dc`, `export`, `trailer`, `ocean`. Materials: `auto`, `air_pillow`, `kraft`, `honeycomb`, `foam`, `dunnage_bag`, `blocking`, `peanuts`. Customer class defaults to `standard` (`priority`, `sla`). Closed jobs need `closed_at`. Optional: `fill_units`, `moisture`, `ispm15`, `hazmat`, `stations`, `hot_sku`, `gaps`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/dunnagefill`):

```bash
# List pack-bench / trailer presets
PYTHONPATH=src python3 -m dunnagefill presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m dunnagefill plan examples/parcel-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m dunnagefill plan examples/mixed-lane.json --json

# Local void-fill desk
PYTHONPATH=src python3 -m dunnagefill serve --host 127.0.0.1 --port 8813
```

Then open [http://127.0.0.1:8813](http://127.0.0.1:8813).

On the page:

1. Pick a lane (default is the parcel pack bench) and the as-of time.
2. Edit the job table, or load `parcel-ok`, `grocery-ok`, `export-ok`, `trailer-ok`, `ocean-ok`, `tight-skip`, `restow-empty`, `peanuts-ban`, `foam-food`, `kraft-wet`, `bag-too-wide`, `bag-on-parcel`, `blocking-no-ispm`, `steel-kraft`, `vip-peanuts`, `hot-sku`, `hazmat-void`, `glass-pillow`, `electronics-foam`, `liquid-pillow`, `short-fill`, `filled-closed`, `slot-block`, or `mixed-lane`.
3. Click **Run plan**. Pass/refill totals, station slots, the void map, and the fill-first order update together.

CLI exit codes: `0` every open job can ship (PASS, or the lane is already filled), `2` at least one hold, refill, wait, reject, or escalate, `1` usage or parse error.

### Optional install

```bash
pip install -e .
dunnagefill plan examples/parcel-ok.json
dunnagefill serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-spec parcel / grocery / export / trailer / ocean lanes, tight-pack skip, restow of an empty carton, banned peanuts, foam on food, wet kraft, over-wide trailer gaps, bags in a parcel carton, missing ISPM-15, kraft on steel, VIP and hot-SKU escalate, hazmat pillows, glass pillows, foam on electronics, liquid pillows, short fill counts, FIFO stations that do not skip a wide job, overflow that does not hide a reject, closed filled lanes, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/parcel-ok.json` | 12 air pillows into a 32% void → **PASS**, fill (exit 0) |
| `examples/grocery-ok.json` | Kraft on food-grade grocery → **PASS** (exit 0) |
| `examples/export-ok.json` | Honeycomb on export carton → **PASS** (exit 0) |
| `examples/trailer-ok.json` | 200 mm end + side gaps → 2 dunnage bags, **PASS** (exit 0) |
| `examples/ocean-ok.json` | Ocean container bags → **PASS** (exit 0) |
| `examples/tight-skip.json` | Void under 8% → **PASS** skip (exit 0) |
| `examples/filled-closed.json` | Already filled lane → **FILLED** (exit 0) |
| `examples/restow-empty.json` | 90% void parcel → **HOLD** restow (exit 2) |
| `examples/peanuts-ban.json` | Loose-fill peanuts → **REJECT** (exit 2) |
| `examples/foam-food.json` | Foam on food-grade → **HOLD** switch kraft (exit 2) |
| `examples/kraft-wet.json` | Kraft on a wet dock → **HOLD** wrap first (exit 2) |
| `examples/bag-too-wide.json` | 800 mm end gap → **REJECT** (exit 2) |
| `examples/bag-on-parcel.json` | Dunnage bag in a parcel carton → **REJECT** (exit 2) |
| `examples/blocking-no-ispm.json` | Export lumber, no ISPM-15 → **HOLD** (exit 2) |
| `examples/steel-kraft.json` | Kraft on a steel coil → **REJECT** (exit 2) |
| `examples/vip-peanuts.json` | SLA customer + peanuts → **ESCALATE** (exit 2) |
| `examples/hot-sku.json` | Watched SKU + peanuts → **ESCALATE** (exit 2) |
| `examples/hazmat-void.json` | Hazmat drums + pillows → **ESCALATE** (exit 2) |
| `examples/glass-pillow.json` | Glass + shifting pillows → **HOLD** honeycomb (exit 2) |
| `examples/electronics-foam.json` | Foam dust on electronics → **HOLD** kraft (exit 2) |
| `examples/liquid-pillow.json` | Drums + pillows → **HOLD** bags (exit 2) |
| `examples/short-fill.json` | 2 of 12 pillows → **REFILL** (exit 2) |
| `examples/slot-block.json` | 2-head job fills both stations → later job **WAIT** (exit 2) |
| `examples/mixed-lane.json` | skip / restow / refill / wait / reject / escalate together (exit 2) |

## Limits

- Greedy fill counts: good for a fast pack-bench check, not a finite-element load plan.
- Gaps are axis-aligned rectangles, not a scan of every cavity in the carton.
- Carrier dim-weight, film wrap, and strap tension are out of scope.
