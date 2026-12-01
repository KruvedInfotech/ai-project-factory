# GatePass

Warehouse gate check-in desk.

GatePass is a yard-gate “can this trailer come in?” planner. You describe the appointment book, the papers on the truck, and the doors; it returns check-ins, holds, turnaways, and a local dock timeline.

It is a planner, not a live YMS. Windows and door counts are typical DC figures, not a particular site config.

## How it works

1. **Match the book.** Every arrival names an appointment id. Unknown ids and a second trailer on an already-used appointment are turned away. Carrier name and SCAC must match.
2. **Papers, then the clock.** TWIC-required yards reject a driver without a card. Arrive after close, or later than `late_grace_min` past the appointment, and the gate turns the truck around. Arrive more than `early_grace_min` early and it holds in the staging lot (papers are noted, but no door is assigned yet). Inside the window, a missing BOL or a seal that does not match the book holds at the booth.
3. **Clerk time.** The gate checks in at most `trucks_per_hour`. Service is `60 / rate` minutes (12 tph → 5 min). Check-in starts at the later of arrival, yard open, and the next free clerk slot. A truck that arrived on time but would only reach the booth at or after close is held as `queue_past_close`.
4. **Commodity vs door.** Live loads take a matching **dock**. Drops take a matching **yard slot**. Dry, reefer, and haz never mix. First-fit by resource id; occupancy is `[check-in, check-in + duration]`. Nothing free → hold `no_capacity`. Live is not auto-converted to a drop.

### Yard presets

| Id | What | Window | Grace | tph | Doors | Yard | TWIC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dry_dc` | Regional dry DC | 06:00–18:00 | −30/+15 | 12 | 6 dry live | 20 dry drop | no |
| `cold_dc` | Cold storage | 05:00–21:00 | −20/+10 | 8 | 4 reefer + 2 dry | 8 plugs + 4 dry | no |
| `haz_terminal` | Hazmat terminal | 07:00–17:00 | −15/+10 | 6 | 2 haz + 4 dry | 2 haz + 10 dry | yes |
| `cross_dock` | High-flow cross-dock | 04:00–14:00 | −15/+10 | 20 | 12 dry live | 8 dry drop | no |

Override `open`, `close`, grace, `trucks_per_hour`, or `twic_required` on the yard object. Pass `docks` and/or `yard_slots` to replace the preset doors. Omit the preset and pass those fields as a custom yard.

### Gate file

```json
{
  "yard": { "id": "DC-EAST", "preset": "dry_dc" },
  "appointments": [
    {
      "id": "A-100",
      "carrier": "Swift",
      "scac": "SWFT",
      "expected": "08:00",
      "mode": "live",
      "commodity": "dry",
      "duration_min": 90,
      "expected_seal": "S-4411"
    }
  ],
  "arrivals": [
    {
      "trailer": "TRL-09",
      "appointment_id": "A-100",
      "carrier": "Swift",
      "scac": "SWFT",
      "arrive": "07:50",
      "seal": "S-4411",
      "bol": true
    }
  ]
}
```

Times are `HH:MM` on a single day. `mode` is `live` or `drop`. `commodity` is `dry`, `reefer`, or `haz`. Trailer ids and appointment ids must be unique. Seal check is skipped when `expected_seal` is empty.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/gatepass`):

```bash
# List yard presets
PYTHONPATH=src python3 -m gatepass presets

# Check an example (human-readable table)
PYTHONPATH=src python3 -m gatepass checkin examples/on-time-live.json

# Same result as JSON
PYTHONPATH=src python3 -m gatepass checkin examples/late-reject.json --json

# Local gate desk
PYTHONPATH=src python3 -m gatepass serve --host 127.0.0.1 --port 8800
```

Then open [http://127.0.0.1:8800](http://127.0.0.1:8800).

On the page:

1. Pick a yard preset (default is the regional dry DC).
2. Edit appointments and arrivals, or load `on-time-live`, `early-hold`, `late-reject`, `yard-drop`, or `no-dock`.
3. Click **Check in**. Status counts, the dock timeline, and the hold/turnaway list update together.

CLI exit codes: `0` every trailer checked in, `2` at least one hold or reject, `1` usage or parse error.

### Optional install

```bash
pip install -e .
gatepass checkin examples/on-time-live.json
gatepass serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes on-time live docks, early hold, late reject, drop stalls, one-dock overflow, missing BOL, seal mismatch, TWIC, reefer vs dry, after hours, clerk queue past close, duplicate appointment, CLI exit codes, and the HTTP check-in API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/on-time-live.json` | **TRL-09** → **D1** 07:50–09:20, **TRL-11** → **D2** 08:10–09:10, status **OK** (exit 0) |
| `examples/early-hold.json` | **TRL-02** at 06:00 for 08:00 → **HOLD** early (exit 2) |
| `examples/late-reject.json` | **TRL-44** at 08:40 for 08:00 → **REJECT** late (exit 2) |
| `examples/yard-drop.json` | Two drops → **Y1** and **Y2**, no docks used (exit 0) |
| `examples/no-dock.json` | One live door, two 08:00 trucks → first **IN**, second **HOLD** no_capacity (exit 2) |

## Limits

- Planning desk: good for a fast gate board, not a live YMS.
- One calendar day, no overnight appointments, no multi-stop live unloads.
- Detention clocks, lumper fees, and scale tickets are out of scope.
