# MixRule

Allergen changeover desk for a packing line.

MixRule is a line-side “do we CIP?” planner. You describe the line policy, the SKUs with allergen sets, and the day’s run list; it returns a clean grade per hop, swab holds, total minutes, and an optional resequence that cuts allergen washes.

It is a planner, not a live WMS, a HACCP record, or a validated allergen swab lab.

## How it works

1. **Profile the SKU.** Each SKU lists `contains` allergens and optional `claims` (`allergen_free`, `gluten_free`, `vegan`). Form is `dry`, `wet`, or `packed`. Allergens: peanut, tree_nut, milk, egg, soy, wheat, fish, crustacean, sesame, sulphite.
2. **Delta the pair.** Carryover is outgoing allergens the next SKU does not contain. Added allergens (plain bun → sesame bun) need no allergen CIP — you are introducing them on purpose. Same SKU **continues** with a zero-minute hop. Empty carryover is **like-to-like** (a **flush** on dairy fill).
3. **Claim upgrade.** Incoming `allergen_free` after any allergen, or `gluten_free` after wheat, is a **validated CIP**. Vegan after milk or egg is noted; milk/egg carryover still drives the wash.
4. **Priority bump.** Peanut, sesame, or tree nut in carryover (on bakery / snack / nut-butter desks) always take **validated CIP** plus an allergen **swab hold** before the next start. Other carryover uses the line default: wet CIP on bakery and dairy, dry clean on snack and kitting. Packed-to-packed kitting stays on dry clean unless a priority allergen or claim upgrade hits.
5. **Clock the shift.** Each hop burns the grade’s minutes and crew. Run time is `cases × minutes_per_case`. Finishing after `due` is **HOLD** `late`. Color-coded utensil swap flags when peanut, sesame, or tree nut leave the line.
6. **Resequence.** MixRule tries unpinned jobs in “plain first, peanut last” order and a greedy nearest-neighbor. It keeps a candidate only when CIP minutes drop and late jobs do not increase.

### Desk presets

| Id | What | Like hop | Default clean | Priority |
| --- | --- | --- | --- | --- |
| `bakery_shared` | Shared bakery | like-to-like 15 | wet CIP 90 | peanut, sesame, tree nut |
| `snack_dry` | Dry snack | like-to-like 8 | dry clean 30 | peanut, sesame |
| `dairy_fill` | Liquid fill | flush 20 | wet CIP 80 | — |
| `kit_pack` | Kitting / VAS | like-to-like 5 | dry clean 20 | peanut |
| `nut_butter` | Nut butter | like-to-like 12 | wet CIP 90 | peanut, tree nut |

Validated CIP is 150 / 100 / 120 / 75 / 180 minutes on those desks. Override `shift_start`, `minutes_per_case`, `priority`, or the minutes map on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "LINE-B3",
    "preset": "bakery_shared",
    "as_of": "2026-12-11",
    "last_sku": "PLAIN-BUN"
  },
  "skus": [
    {
      "sku": "PLAIN-BUN",
      "name": "Allergen-free bun",
      "contains": [],
      "claims": ["allergen_free"],
      "form": "wet"
    },
    {
      "sku": "SESAME-BUN",
      "name": "Sesame bun",
      "contains": ["wheat", "sesame"],
      "form": "wet"
    }
  ],
  "jobs": [
    { "job_id": "J-101", "sku": "PLAIN-BUN", "cases": 40, "due": "09:00" },
    { "job_id": "J-102", "sku": "SESAME-BUN", "cases": 80, "due": "14:00" }
  ]
}
```

SKU codes and job ids must be unique. `last_sku` is what is on the line at shift start. Pin a job with `"pin": true` so resequence cannot move it. Times are `HH:MM`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/mixrule`):

```bash
# List desk presets and allergens
PYTHONPATH=src python3 -m mixrule presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m mixrule plan examples/plain-to-sesame.json

# Same result as JSON
PYTHONPATH=src python3 -m mixrule plan examples/bakery-messy.json --json

# Local allergen desk
PYTHONPATH=src python3 -m mixrule serve --host 127.0.0.1 --port 8805
```

Then open [http://127.0.0.1:8805](http://127.0.0.1:8805).

On the page:

1. Pick a line policy (default is shared bakery) and the last SKU on the line.
2. Edit SKUs and jobs, or load `plain-to-sesame`, `sesame-to-plain`, `bakery-messy`, `dairy-oat`, or `kit-pack-ok`.
3. Click **Plan changeovers**. CIP minutes, swab holds, the Gantt, and a cheaper sequence (when one exists) update together.

CLI exit codes: `0` no allergen CIP on the booked sequence, `2` at least one allergen clean, swab hold, or late job, `1` usage or parse error.

### Optional install

```bash
pip install -e .
mixrule plan examples/plain-to-sesame.json
mixrule serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes plain-to-sesame addition, sesame-to-plain validated swab, bakery resequence, dairy allergen-free oat, like-to-like kitting, peanut priority, gluten-free upgrade, continue same SKU, pin lock, late job, inconsistent claims, unknown SKU, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/plain-to-sesame.json` | Allergen-free bun continues, then sesame is an addition → **OK** (exit 0) |
| `examples/sesame-to-plain.json` | Sesame last-run into allergen-free bun → **HOLD** validated CIP + swab (exit 2) |
| `examples/bakery-messy.json` | Peanut cookie first, then loaf, then cheese → validated CIP; resequence loaf → cheese → peanut drops the peanut swab (milk still needs a wet CIP) (exit 2) |
| `examples/dairy-oat.json` | Milk into allergen-free oat → **HOLD** validated CIP (exit 2) |
| `examples/kit-pack-ok.json` | Packed cheese kit continues, yogurt kit same milk profile → **OK** (exit 0) |

## Limits

- Planning desk: good for a fast line sequence review, not a HACCP CCP, a validated clean record, or a lab swab result.
- One shift, one line, no shared-equipment matrix beyond the utensil-swap flag.
- Continuous CIP circuits, ATP vs allergen ELISA, and supplier “may contain” statements are out of scope.
