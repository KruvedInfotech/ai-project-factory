# BondHold

Bonded-warehouse dwell clock for a class 2/3 cage, an FTZ, a TIB, or an in-bond move.

BondHold is a clerk-side “how long can this lot stay bonded, and what is the duty at risk?” planner. You describe the regime and the lots on the floor; it returns last-free days, remaining days, storage fees, duty at risk, and a pull-first board.

It is a planner, not ACE, a CBP liquidation, or a warehouse WMS.

## How it works

1. **Pick a clock.** A preset sets the dwell window, the watch threshold, free storage days, the daily pallet rate, and whether consumption is allowed. TIB uses a **2×** bond factor (liquidated damages shape). TIB and T&E cannot be entered for consumption.
2. **Count last free day.** LFD is the admission date plus the dwell window. Class 2/3 bonded warehouse uses the **5-year anniversary**. TIB uses **1 year**, plus optional 1-year extensions (max two). FTZ operator policy is **365 calendar days**. Immediate transportation and T&E are **30 calendar days**. **Withdrawal on LFD is still on time.**
3. **Stamp the lot.** Remaining days above the watch window is **OK**. At or under the watch window is **WATCH**. A customs or PGA hold is **HOLD** and comes off the pull board — the dwell clock still runs. Past LFD is **EXPIRED**. Closed consumption / export / destroy / transfer lots drop off the open board.
4. **Price the risk.** Estimated duty is `value × duty rate`. Duty at risk on an open lot multiplies by the bond factor. Storage charges calendar days after the free-storage LFD, through `as_of` or `closed_on`, times pallets times the daily rate.
5. **Pull first.** Open lots that are not on hold sort soonest LFD first, then highest duty at risk. WATCH with duty remaining recommends **export** (or **consume** when duty is $0 and the clock allows it). EXPIRED is **file_now**. Holds are **blocked**.

### Desk presets

| Id | What | Dwell | Watch | Free storage | Bond |
| --- | --- | --- | --- | --- | --- |
| `cbw_5y` | US class 2/3 bonded warehouse | 5-year anniversary | 90 days | 30d at $4.50/pallet | 1× |
| `ftz_policy` | FTZ operator policy (not the statute) | 365 calendar days | 30 days | 14d at $3.25/pallet | 1× |
| `tib_1y` | Temporary importation under bond | 1-year anniversary, +2 extensions | 45 days | 7d at $6.00/pallet | 2× |
| `inbond_it` | Immediate transportation | 30 calendar days | 5 days | none | 1× |
| `inbond_te` | Transportation and exportation | 30 calendar days | 5 days | none | 1× export-only |

Override `watch_days`, `free_storage_days`, `daily_storage_usd`, or `bond_factor` on the desk object.

### Ticket file

```json
{
  "desk": {
    "id": "CBW-A",
    "preset": "cbw_5y",
    "as_of": "2026-12-13"
  },
  "lots": [
    {
      "lot_id": "L-1001",
      "entry_no": "21-2024-1001456",
      "sku": "COFFEE-GREEN",
      "origin": "BR",
      "admitted_on": "2024-01-15",
      "pallets": 12,
      "pieces": 480,
      "value_usd": 84000,
      "duty_rate": 0.10,
      "status": "in_bond"
    }
  ]
}
```

Lot ids must be unique. Dates are `YYYY-MM-DD`. Holds: `customs_exam`, `pga_fda`, `pga_usda`, `cbp_trace`. Closed lots need `closed_on`. TIB may set `"extensions": 1` or `2`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/bondhold`):

```bash
# List dwell presets
PYTHONPATH=src python3 -m bondhold presets

# Clock an example (human-readable table)
PYTHONPATH=src python3 -m bondhold clock examples/still-inside.json

# Same result as JSON
PYTHONPATH=src python3 -m bondhold clock examples/mixed-floor.json --json

# Local bonded-warehouse desk
PYTHONPATH=src python3 -m bondhold serve --host 127.0.0.1 --port 8806
```

Then open [http://127.0.0.1:8806](http://127.0.0.1:8806).

On the page:

1. Pick a regime (default is class 2/3 bonded warehouse) and the as-of date.
2. Edit the lot table, or load `still-inside`, `watch-window`, `exam-hold`, `tib-expired`, `inbond-due`, or `mixed-floor`.
3. Click **Run clock**. Duty at risk, storage, the dwell map, and the pull-first order update together.

CLI exit codes: `0` every open lot is inside free time, `2` at least one watch, hold, or expired lot, `1` usage or parse error.

### Optional install

```bash
pip install -e .
bondhold clock examples/still-inside.json
bondhold serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes 5-year anniversary LFD, withdrawal on LFD still on time, leap-day roll to 28 Feb, CBW watch window, customs exam block, TIB 2× bond and extensions, TIB never recommends consume, IT 30-day window, FTZ 365-day policy, storage free then charge, closed lot duty $0, expired-plus-hold stays blocked, pull order by remaining days then duty, duplicate ids, CLI exit codes, and the HTTP clock API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/still-inside.json` | Coffee admitted 15 Jan 2024, as-of 13 Dec 2026 → LFD 15 Jan 2029, **OK**, 764 days left (exit 0) |
| `examples/watch-window.json` | Tea admitted 27 Jan 2022 → LFD 27 Jan 2027, 45 days left → **WATCH**, recommend export (exit 2) |
| `examples/exam-hold.json` | Chili still inside the 5-year clock with a customs exam → **HOLD**, empty pull board (exit 2) |
| `examples/tib-expired.json` | Show press admitted 1 Jun 2025, no extension → LFD 1 Jun 2026, **EXPIRED**, duty at risk $6,000 at 2× (exit 2) |
| `examples/inbond-due.json` | IT auto parts admitted 16 Nov 2026 → LFD 16 Dec, 3 days left → **WATCH** (exit 2) |
| `examples/mixed-floor.json` | Expired rubber, watch tea, ok coffee, FDA-held chili, exported cocoa → pull `L-EXP → L-WATCH → L-OK`, chili blocked (exit 2) |

## Limits

- Planning desk: good for a fast cage review, not a CBP entry, an ACE query, or a warehouse invoice.
- One desk, one regime. Per-lot clocks, weekly storage tiers, and HTS-specific rates are out of scope.
- Five-year and TIB windows are anniversary dates, not a leap-day-exact CBP calendar. FTZ has no statutory max dwell — the 365-day clock is operator policy.
