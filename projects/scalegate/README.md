# ScaleGate

Inbound catch-weight variance desk.

ScaleGate is a receiving-dock “is this case legal and in tolerance?” planner. You describe the station bands, the PO line, and the scale tickets; it returns accept / QA hold / reject, billed vs expected kilos, and a local variance chart.

It is a planner, not a live WMS or a certified scale. Bands are typical DC receiving figures, not a particular NIST Handbook 133 worksheet.

## How it works

1. **Tare down.** Product net is `gross − tare`, then glaze comes off: `product = net × (1 − glaze%/100)`. Frozen seafood often ships with an 8% glaze; protein and produce default to none.
2. **Per-case vs labeled net.** Under is tighter than over.
   - More than **MAV** under the labeled weight → **REJECT** `under_label` (individual package rule).
   - Past the hold band (under or over) → **REJECT** `out_of_tol`.
   - Between accept and hold → **HOLD** `qa`.
   - Inside the accept band → **ACCEPT** `in_tol`.
3. **Lot average.** When `lot_average_must_meet_label` is on, the mean product net of the sampled cases must still meet the label. A lot of slightly-light cases can **HOLD** `lot_short` even when every case was individually in tolerance.
4. **PO count.** Missing cases **HOLD** `short_ship`. Extra cases on a known SKU **HOLD** `extra_case` (unless the weight already rejected). Unknown SKUs **REJECT** `unbooked`. Tare that eats the gross **REJECT** `bad_tare`.
5. **Billed kilos.** Inventory / pay weight is the sum of **accepted** product nets. Shrink is expected (`cases × nominal`) minus billed.

### Station presets

| Id | What | Accept −/+ | Hold −/+ | MAV under | Tare | Glaze | Lot avg |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `meat_dock` | Boxed protein | 1.5 / 3% | 3 / 6% | 2% | 0.35 kg | 0 | yes |
| `produce_dock` | Case produce | 3 / 5% | 6 / 10% | 4% | 0.50 kg | 0 | yes |
| `seafood_dock` | Frozen seafood | 1.5 / 3% | 3 / 6% | 2% | 0.40 kg | 8% | yes |
| `dairy_dock` | Cheese and butter | 2 / 3% | 4 / 6% | 2.5% | 0.30 kg | 0 | yes |
| `mill_dock` | Industrial catch-weight | 1 / 2% | 2 / 4% | 1.5% | 0.20 kg | 0 | no |

Override bands, tare, glaze, or `lot_average_must_meet_label` on the station object. Omit the preset and pass those fields as a custom station. A SKU may override `tare_kg` and `glaze_pct`; a weighing may override them again.

### Ticket file

```json
{
  "station": { "id": "MEAT-1", "preset": "meat_dock" },
  "skus": [
    {
      "sku": "CHK-10",
      "name": "Chicken 10 kg case",
      "expected_cases": 4,
      "labeled_net_kg": 10
    }
  ],
  "weighings": [
    { "sku": "CHK-10", "case_id": "C-01", "gross_kg": 10.40 }
  ]
}
```

`nominal_net_kg` defaults to the labeled net (PO expected kilos). Case ids must be unique. Weights are kilograms.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/scalegate`):

```bash
# List scale-station presets
PYTHONPATH=src python3 -m scalegate presets

# Weigh an example (human-readable table)
PYTHONPATH=src python3 -m scalegate weigh examples/in-tol.json

# Same result as JSON
PYTHONPATH=src python3 -m scalegate weigh examples/under-label.json --json

# Local scale desk
PYTHONPATH=src python3 -m scalegate serve --host 127.0.0.1 --port 8801
```

Then open [http://127.0.0.1:8801](http://127.0.0.1:8801).

On the page:

1. Pick a station preset (default is boxed protein).
2. Edit SKUs and scale tickets, or load `in-tol`, `qa-hold`, `under-label`, `lot-short`, or `glaze-ok`.
3. Click **Weigh ticket**. Status counts, billed vs expected, the variance chart, and the hold/reject list update together.

CLI exit codes: `0` every case accepted and lots in tolerance, `2` at least one hold or reject, `1` usage or parse error.

### Optional install

```bash
pip install -e .
scalegate weigh examples/in-tol.json
scalegate serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-tolerance meat, QA hold, MAV under-label reject, lot-average hold on light cases, seafood glaze, short-ship, extra case, unknown SKU, bad tare, overweight reject, mill dock skipping lot average, CLI exit codes, and the HTTP weigh API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/in-tol.json` | Four 10 kg chicken cases inside ±1% → **OK** (exit 0) |
| `examples/qa-hold.json` | **C-02** at 1.80% under → **HOLD** qa (exit 2) |
| `examples/under-label.json` | **C-02** at 4% under labeled → **REJECT** under_label (exit 2) |
| `examples/lot-short.json` | Four cases each 0.80% under, all individually accept, lot mean below label → **HOLD** lot_short (exit 2) |
| `examples/glaze-ok.json` | Frozen shrimp: heavy gross, 8% glaze, product net in band → **OK** (exit 0) |

## Limits

- Planning desk: good for a fast receiving check, not a live WMS or NTEP-certified scale.
- One ticket, kilograms only, no random sampling plan (n, c) and no MAV tables by package size.
- Price, catch-weight invoice units, and moisture-loss allowances beyond glaze % are out of scope.
