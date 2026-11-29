# RackSafe

Selective pallet-rack bay capacity checker.

RackSafe is a dock-side “will this bay take the load?” desk. You describe the beam pair, the upright frame, and the pallets on each level; it returns beam-pair fill, frame fill, leftover geometry, and a local elevation.

It is a planner, not an engineer stamp. Ratings are typical teardrop-chart figures converted to kilograms, not a particular OEM spec sheet.

## How it works

1. **Two ratings, two failures.** A beam pair is rated **per level**, uniformly distributed. An upright frame is rated for the **sum of every beam level**. Floor pallets sit on the slab and do not count against the frame. The usual trap: every beam looks fine and the column is already over.
2. **Occupancy.** Charts include impact for two pallets side by side. One pallet on a shelf is treated as a point load (×0.90). Three-wide is ×0.95. More pallets than the bay’s `pallets_per_level` fails the shelf.
3. **Unbraced length.** The largest gap between consecutive beam elevations (including the slab at 0) derates the frame: ≤1500 mm keeps the full rating, then 85%, 70%, 55% as the gap grows.
4. **Geometry.** Each pallet may turn on the beam. A pose is kept only if overhang past the frame is within `max_overhang_mm` (default 76 mm / 3 in). Faces plus 75 mm side gaps must fit the beam span. Pallet height plus lift clearance must fit the opening to the next beam underside, or to the sprinkler line on the top level.
5. **Uneven shelves.** If the heaviest pallet is more than 65% of a two-or-more pallet level, the bay warns. It does not change the kilogram rating.

### Beam presets (capacity per pair)

| Id | What | Span × face (mm) | kg / pair | Typical pallets |
| --- | --- | --- | --- | --- |
| `beam_48_3` | 48 in × 3 in teardrop | 1219×76 | 2722 | 1 |
| `beam_96_3` | 96 in × 3 in teardrop | 2438×76 | 907 | 2 |
| `beam_96_4p5` | 96 in × 4.5 in teardrop | 2438×114 | 2359 | 2 |
| `beam_108_4` | 108 in × 4 in teardrop | 2743×102 | 1406 | 2 |
| `beam_108_5` | 108 in × 5 in teardrop | 2743×127 | 2449 | 2 |
| `beam_120_5p5` | 120 in × 5.5 in teardrop | 3048×140 | 2631 | 2 |
| `beam_144_5` | 144 in × 5 in teardrop | 3658×127 | 1361 | 3 |
| `beam_144_6` | 144 in × 6 in teardrop | 3658×152 | 2812 | 3 |

### Frame presets (all beam levels combined)

| Id | What | H×D (mm) | kg |
| --- | --- | --- | --- |
| `frame_96_42` | 96 in / 42 in upright | 2438×1067 | 7711 |
| `frame_120_42` | 120 in / 42 in upright | 3048×1067 | 7711 |
| `frame_144_42` | 144 in / 42 in upright | 3658×1067 | 9525 |
| `frame_192_42` | 192 in / 42 in upright | 4877×1067 | 9525 |
| `frame_144_48` | 144 in / 48 in upright | 3658×1219 | 9525 |
| `frame_192_48` | 192 in / 48 in upright | 4877×1219 | 9525 |

Override `beam_length_mm`, `beam_face_height_mm`, `beam_capacity_kg`, `frame_height_mm`, `frame_depth_mm`, or `frame_capacity_kg` on the bay object, or omit the presets and pass those fields as a custom pair / frame.

### Bay file

```json
{
  "bay": {
    "id": "A-12",
    "beam_preset": "beam_96_4p5",
    "frame_preset": "frame_192_42",
    "pallets_per_level": 2,
    "sprinkler_clearance_mm": 457,
    "lift_clearance_mm": 150,
    "max_overhang_mm": 76,
    "allow_turn": true
  },
  "levels": [
    {
      "id": "L1",
      "beam_height_mm": 180,
      "pallets": [
        {
          "sku": "GMA-A",
          "face_mm": 1016,
          "depth_mm": 1219,
          "height_mm": 900,
          "weight_kg": 400,
          "quantity": 2
        }
      ]
    }
  ]
}
```

Bay and level ids must be unique. `face_mm` is along the beam; `depth_mm` is into the rack. Beam height is millimetres from the slab to the top of the beam (the pallet sits on it). Mark floor storage with `"on_floor": true` and `beam_height_mm: 0`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/racksafe`):

```bash
# List beam and frame presets
PYTHONPATH=src python3 -m racksafe presets

# Check an example (human-readable table)
PYTHONPATH=src python3 -m racksafe check examples/two-wide-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m racksafe check examples/frame-overloaded.json --json

# Local rack desk
PYTHONPATH=src python3 -m racksafe serve --host 127.0.0.1 --port 8799
```

Then open [http://127.0.0.1:8799](http://127.0.0.1:8799).

On the page:

1. Pick a beam pair and an upright frame (default is 96 in × 4.5 in beams on a 192 in / 42 in frame).
2. Edit levels, or load `two-wide-ok`, `frame-overloaded`, `shallow-beam`, `too-tall`, or `floor-and-beams`.
3. Click **Check bay**. Status, worst beam %, frame %, unbraced gap, notes, and the elevation update together.

CLI exit codes: `0` no failures (warnings still count as 0), `2` at least one fail, `1` usage or parse error.

### Optional install

```bash
pip install -e .
racksafe check examples/two-wide-ok.json
racksafe serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes two-wide GMA fit, frame overload with legal beams, shallow 3 in beams, tall-load opening, floor load excluded from the frame, 1-pallet point-load derate, 3-wide occupancy, turn-to-fit, unbraced-gap derate, uneven shelf, CLI exit codes, and the HTTP check API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/two-wide-ok.json` | Bay **A-12**, 6 GMA pallets, frame **2400 kg**, status **OK** (exit 0) |
| `examples/frame-overloaded.json` | Beams legal, frame **8000 / 7711 kg** → **FAIL** (exit 2) |
| `examples/shallow-beam.json` | 96 in × 3 in pair, 1000 kg on a 907 kg shelf → **FAIL** (exit 2) |
| `examples/too-tall.json` | L1 needs **1550 mm**, opening **1106 mm** → **FAIL** (exit 2) |
| `examples/floor-and-beams.json` | **1200 kg** on the slab, frame only **1600 kg** (exit 0) |

## Limits

- Planning desk: good for a fast bay check, not a certified rack design.
- Uniform-load beam model, not a point-load FEA (the 0.90 / 0.95 factors are the whole point-load story).
- Seismic, damaged steel, missing clips, decking, and manufacturer charts for a named section are out of scope.
