# TempHold

Cold-chain temperature excursion desk.

TempHold is a receiving-dock “did this logger stay in band?” planner. You describe the desk policy, the lots with a product band, and the logger samples; it returns accept / hold / reject, excursion minutes, mean kinetic temperature, and a local strip chart.

It is a planner, not a live WMS, a validated 21 CFR Part 11 logger, or a particular OEM reefer controller.

## How it works

1. **Band the SKU.** Each lot maps to a product band (`frozen` −25 to −15 °C, `ice_cream` −30 to −23, `chilled` 0 to 5, `produce` 2 to 8, `pharma_cold` 2 to 8, `pharma_crt` 15 to 25). Override `min_c` / `max_c` on the lot if the label is tighter.
2. **Settle, then score.** The first `settle_minutes` after the opening sample are ignored (probe still equilibrating after the trailer is cracked). Product-probe samples win over air; pharma desks **HOLD** `air_only` when there is no product probe.
3. **Spikes vs excursions.** A recovered run shorter than `grace_minutes` is **HOLD** `spike` (door-open). A consecutive run at or past `reject_minutes` is **REJECT** `excursion`. Still out at the end of the log, under the reject threshold, is **HOLD** `excursion`.
4. **Cumulative and MKT.** Minutes out of band across the trip at or past `cumulative_cap` **REJECT** `cumulative`. Pharma desks also compute USP 1150 / ICH Q1A mean kinetic temperature; MKT above the band max **REJECT** `mkt` even when each spike was short enough to grace.
5. **Pulp, freeze, dwell, gaps.** Frozen and reefer desks need a receiving pulp temp (**HOLD** `no_pulp`, **REJECT** `pulp` if it is out of band). Produce below 0 °C **REJECT** `freeze`; chilled below 0 °C **HOLD** `freeze`. Dock dwell past hold/reject minutes flags the lot even if the logger is clean. A hole in the strip longer than `max_gap_min` **HOLD** `logger_gap`. No samples **REJECT** `no_logger`. Unknown lots **REJECT** `unbooked`.

### Desk presets

| Id | What | Settle | Grace | Reject | Cap | Pulp | MKT |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `frozen_dc` | Frozen inbound | 15 | 5 | 15 | 30 | yes | no |
| `chilled_dc` | Chilled inbound | 10 | 10 | 30 | 45 | no | no |
| `produce_dc` | Produce inbound | 10 | 15 | 45 | 90 | no | no |
| `pharma_cold` | Pharma 2–8 °C | 5 | 15 | 60 | 90 | no | yes |
| `reefer_inbound` | Mixed reefer | 15 | 10 | 20 | 40 | yes | no |

Override `settle_minutes`, `grace_minutes`, `reject_minutes`, `cumulative_cap`, `pulp_required`, or `use_mkt` on the desk object.

### Ticket file

```json
{
  "desk": { "id": "COLD-1", "preset": "frozen_dc", "as_of": "2026-12-09" },
  "lots": [
    {
      "lot_id": "LOT-1001",
      "sku": "PEAS-IQF",
      "band": "frozen",
      "logger": "L-4411",
      "trailer": "REEF-09",
      "pulp_c": -17.4,
      "dwell_minutes": 6
    }
  ],
  "samples": [
    { "lot_id": "LOT-1001", "at": "06:00", "temp_c": -18.1, "probe": "product" }
  ]
}
```

Lot ids must be unique. Times are `HH:MM` on the desk as-of date. `probe` is `product` or `air`. Samples on a lot must stay in clock order.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/temphold`):

```bash
# List desk presets and bands
PYTHONPATH=src python3 -m temphold presets

# Check an example (human-readable table)
PYTHONPATH=src python3 -m temphold check examples/frozen-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m temphold check examples/frozen-excursion.json --json

# Local temperature desk
PYTHONPATH=src python3 -m temphold serve --host 127.0.0.1 --port 8804
```

Then open [http://127.0.0.1:8804](http://127.0.0.1:8804).

On the page:

1. Pick a desk policy (default is frozen inbound) and an as-of date.
2. Edit lots and logger samples, or load `frozen-ok`, `chilled-spike`, `frozen-excursion`, `pharma-mkt`, or `logger-gap`.
3. Click **Check loggers**. Status counts, the strip chart, and the hold/reject list update together.

CLI exit codes: `0` every lot in spec, `2` at least one hold or reject, `1` usage or parse error.

### Optional install

```bash
pip install -e .
temphold check examples/frozen-ok.json
temphold serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-spec frozen inbound, settle-window ignore, chilled door-open spike, frozen sustained excursion, cumulative minutes, pharma MKT, logger gap, missing logger, unbooked sample, pulp miss, dock dwell, produce freeze, chilled freeze, air-only pharma, open excursion, band override, product vs air probe, CLI exit codes, and the HTTP check API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/frozen-ok.json` | Two IQF lots, pulp in band, short dwell → **OK** (exit 0) |
| `examples/chilled-spike.json` | Yogurt, 5 min door-open to 9.1 °C, recovered → **HOLD** spike (exit 2) |
| `examples/frozen-excursion.json` | Berries warm to −8 °C for 60 min → **REJECT** excursion (exit 2) |
| `examples/pharma-mkt.json` | 2–8 °C vials, six short 14 °C spikes, MKT 8.3 °C → **REJECT** mkt (exit 2) |
| `examples/logger-gap.json` | 105 min hole in a frozen strip → **HOLD** logger_gap (exit 2) |

## Limits

- Planning desk: good for a fast inbound logger review, not a calibrated device file, 21 CFR Part 11 archive, or HACCP record.
- One calendar day, equal-weight MKT, no humidity and no door-switch channel beyond the temperature spike rule.
- Continuous chart recorders, wireless probes, and carrier claim packets are out of scope.
