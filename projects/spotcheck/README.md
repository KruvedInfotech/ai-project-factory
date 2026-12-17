# SpotCheck

Inbound quality hold-and-release desk for a dock hold pad.

SpotCheck is a clerk-side “can this lot leave the cage?” planner. You describe the pad and the lots parked on quality hold; it returns remaining SLA minutes, missing evidence, defect gates, and a putaway-first board.

It is a planner, not a QMS, a LIMS, or a live WMS.

## How it works

1. **Pick a pad.** A preset sets pallet slots, hold SLA, the watch window, max hold, accept / reject defect percents, and the minimum sample. Override `slots` or the percents on the desk when the cage is not the typical pad.
2. **Collect evidence.** `pending_coa` needs a COA. `lab` needs `lab_clear`. `damage_claim` needs a photo. Families with a temperature window (dairy, meat, produce, frozen, pharma) need `receipt_c`. `spot_check`, `damage_claim`, and `vendor_watch` need a sample of at least `min_sample` units, or the whole lot if it is smaller. Vendor-watch (lot flag, reason, or desk list) doubles that sample.
3. **Stamp the lot.** Checks clear and the defect rate is at or under accept → **RELEASE** (putaway). Missing evidence with time left is **HOLD**. At or under the watch window is **WATCH**. Past the SLA, still pending, is **LATE**. Critical defects, or a defect rate at/over reject, is **REJECT** (return to vendor). Between accept and reject, or a label mismatch without a relabel, is **QUARANTINE** (100% sort). Receipt temperature outside the family window, or a perishable / GDP lot past max hold, is **REJECT** and **dump**. FIFO slots fill the pad; overflow is **WAIT**.
4. **Putaway first.** Open lots with action `putaway` sort oldest receipt first, then lot id. WATCH and LATE are chased. QUARANTINE is sorted. REJECT is returned or dumped.

### Pad presets

| Id | What | SLA | Watch | Max hold | Slots | Accept | Reject | n≥ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dry_pad` | Ambient hold pad | 48 h | 8 h | 72 h | 16 | 2.5% | 6.5% | 8 |
| `chill_pad` | Chilled inbound pad | 12 h | 2 h | 18 h | 10 | 1.5% | 4.0% | 13 |
| `freeze_pad` | Frozen inbound pad | 8 h | 1 h | 12 h | 8 | 1.0% | 3.0% | 13 |
| `produce_pad` | Produce hold pad | 6 h | 1 h | 10 h | 12 | 5.0% | 12.0% | 20 |
| `pharma_pad` | GDP hold pad | 4 h | 30 min | 6 h | 6 | 0% | 0.65% | 32 |

Override `slots`, `hold_sla_min`, `watch_min`, `max_hold_min`, `accept_pct`, `reject_pct`, or `min_sample` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "PAD-A",
    "preset": "dry_pad",
    "as_of": "2026-12-17T10:00"
  },
  "lots": [
    {
      "lot_id": "L-2201",
      "sku": "RICE-10KG",
      "family": "dry_grocery",
      "vendor": "Northline Dry",
      "hold_reason": "spot_check",
      "lot_size": 200,
      "pallets": 4,
      "received_at": "2026-12-16T10:00",
      "disposition": "open",
      "inspected_n": 8,
      "defects": 0,
      "critical": 0
    }
  ]
}
```

Lot ids must be unique. Datetimes are `YYYY-MM-DDTHH:MM`. Families: `dry_grocery`, `produce`, `dairy`, `meat`, `frozen`, `pharma`, `chemical`. Hold reasons: `spot_check`, `pending_coa`, `damage_claim`, `temp_abuse`, `lab`, `label_mismatch`, `vendor_watch`. Closed lots need `closed_at`. Optional flags: `coa`, `photo`, `lab_clear`, `relabel`, `vendor_watch`. Optional `receipt_c` is the temperature on receipt.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/spotcheck`):

```bash
# List hold-pad presets
PYTHONPATH=src python3 -m spotcheck presets

# Plan an example (human-readable table)
PYTHONPATH=src python3 -m spotcheck plan examples/grocery-clear.json

# Same result as JSON
PYTHONPATH=src python3 -m spotcheck plan examples/mixed-pad.json --json

# Local quality hold desk
PYTHONPATH=src python3 -m spotcheck serve --host 127.0.0.1 --port 8808
```

Then open [http://127.0.0.1:8808](http://127.0.0.1:8808).

On the page:

1. Pick a pad (default is ambient) and the as-of time.
2. Edit the lot table, or load `grocery-clear`, `chill-ok`, `missing-coa`, `watch-coa`, `late-coa`, `critical-fail`, `defect-quarantine`, `temp-abuse`, `perishable-dump`, or `mixed-pad`.
3. Click **Run plan**. Release/hold counts, slots, the hold-clock map, and the putaway-first order update together.

CLI exit codes: `0` every open lot is ready to putaway (or the pad is already clear), `2` at least one watch, hold, late, quarantine, reject, or queued lot, `1` usage or parse error.

### Optional install

```bash
pip install -e .
spotcheck plan examples/grocery-clear.json
spotcheck serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes a clear grocery spot-check, missing / watch / late COA clocks, critical reject, accept–reject quarantine band, dairy temp dump, perishable max-hold dump, FIFO slots that do not skip a wide lot, vendor-watch double sample, small-lot 100% inspect, label mismatch, freeze window, insufficient sample, closed lots clearing the pad, duplicate ids, CLI exit codes, and the HTTP plan API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/grocery-clear.json` | 200 dry cases, n = 8, 0 defects, received 24 h ago on a 48 h SLA → **RELEASE**, putaway (exit 0) |
| `examples/chill-ok.json` | Dairy at 3°C, n = 13, 6 h on a 12 h chill SLA → **RELEASE** (exit 0) |
| `examples/missing-coa.json` | Pending COA, 24 h into 48 h → **HOLD**, wait_check (exit 2) |
| `examples/watch-coa.json` | Pending COA, 40 h in, 8 h left → **WATCH**, chase (exit 2) |
| `examples/late-coa.json` | Pending COA, 49 h in → **LATE**, escalate (exit 2) |
| `examples/critical-fail.json` | 1 critical in 8 → **REJECT**, return_vendor (exit 2) |
| `examples/defect-quarantine.json` | 4 / 80 = 5% between 2.5% and 6.5% → **QUARANTINE**, sort_100 (exit 2) |
| `examples/temp-abuse.json` | Dairy receipt 12°C vs 0–5°C → **REJECT**, dump (exit 2) |
| `examples/perishable-dump.json` | Dairy 19 h on an 18 h max hold, otherwise clear → **REJECT**, dump (exit 2) |
| `examples/mixed-pad.json` | Release / hold / watch / late / quarantine / reject / overflow / already released → putaway `L-REL` (exit 2) |

## Limits

- Planning desk: good for a fast pad review, not a QMS, a lab, or a supplier scorecard.
- Defect gates are simple percents, not ISO 2859-1 / AQL letter cards (see AqlDraw for sampling).
- One pad, one SLA. Per-door congestion, photo storage, and e-signature are out of scope.
- Temperature windows are typical warehouse screens, not a particular HACCP or GDP protocol.
