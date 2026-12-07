# SealLog

Trailer and container seal integrity desk.

SealLog is a dock-side “is this seal chain intact?” planner. You describe the policy, the booked seals, and the inspect / break / apply events; it returns accept / hold / reject, a chain of custody, and a local seal board.

It is a planner, not a live YMS or a C-TPAT auditor. Policies are typical DC figures, not a particular ISO 17712 certificate.

## How it works

1. **Book the seals.** Each inbound or transload trailer starts with booked serials by position (`rear`, `side`, `kingpin`, `recorder`, `rail`). Outbound starts empty unless a pack list already assigned a serial.
2. **Inspect before you cut.** An inspect must match the live serial (hyphens ignored) and kind. Intact → **ACCEPT** `intact`. Wrong number or clerk `mismatch` → **REJECT** `mismatch`. Clerk `missing` → **REJECT** `missing_seal`. Wrong kind on a matching serial → **REJECT** `wrong_kind`.
3. **Broken inbound is tamper.** On dry, C-TPAT, and reefer desks a `broken` inspect **REJECT** `tamper`. Transload **HOLD** `broken_seal` so the clerk can swap. Break or replace before a good inspect **REJECT** `unauthorized_break`.
4. **Apply and replace.** Apply on an occupied position **REJECT** `already_sealed`. Replace is break + apply and needs `old_seal` plus a reason. Break without a reason **HOLD** `missing_reason`. After a good inbound inspect, break with reason `unload` is allowed.
5. **Policy close.** C-TPAT needs **rear and kingpin** inspected intact (partial → **HOLD** `missing_dual`). Reefer needs **rear and recorder**. Outbound must have a live seal on each required position or **HOLD** `unsealed`. Transload must inspect inbound, break it, then apply outbound (skip the break → **HOLD** `still_inbound`). Serials must be unique on the board or **HOLD** `duplicate_serial`. Unknown loads **REJECT** `unbooked`. Events must stay in clock order.

### Seal serials

Hyphens and spaces are ignored; the rest must be letters and digits.

| Kind | Length (after stripping `-`) |
| --- | --- |
| `bolt` | 6–12 |
| `cable` | 8–16 |
| `indicative` | 4–10 |
| `recorder` | 6–14 |

C-TPAT rear and kingpin are **bolt** only. A short or non-alphanumeric serial **REJECT** `bad_serial`. A kind the preset does not allow on that position **REJECT** `forbidden_kind`.

### Desk presets

| Id | What | Need | Direction | Broken |
| --- | --- | --- | --- | --- |
| `inbound_dry` | Dry inbound | rear | inbound | reject |
| `inbound_ctpat` | C-TPAT / bonded | rear + kingpin | inbound | reject |
| `reefer_door` | Reefer inbound | rear + recorder | inbound | reject |
| `outbound_ship` | Outbound ship | rear | outbound | hold |
| `transload` | Transload swap | rear | transload | hold |

Override `as_of`, `broken_is_reject`, `required`, or `allowed_kinds` on the desk object. Omit the preset and pass those fields as a custom desk.

### Ticket file

```json
{
  "desk": { "id": "DOCK-3", "preset": "inbound_dry", "as_of": "2026-12-07" },
  "loads": [
    {
      "load_id": "IN-4411",
      "trailer": "TRL-09",
      "direction": "inbound",
      "booked": [
        { "position": "rear", "seal": "B-441188", "kind": "bolt" }
      ]
    }
  ],
  "events": [
    {
      "event_id": "E-01",
      "load_id": "IN-4411",
      "at": "08:12",
      "action": "inspect",
      "position": "rear",
      "seal": "B-441188",
      "kind": "bolt",
      "condition": "intact",
      "clerk": "J. Rao"
    }
  ]
}
```

Load ids and event ids must be unique. Times are `HH:MM` on the desk as-of date. `action` is `inspect`, `apply`, `break`, or `replace`. `condition` is `intact`, `broken`, `missing`, or `mismatch`.

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/seallog`):

```bash
# List seal-policy presets
PYTHONPATH=src python3 -m seallog presets

# Check an example (human-readable table)
PYTHONPATH=src python3 -m seallog check examples/inbound-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m seallog check examples/mismatch.json --json

# Local seal desk
PYTHONPATH=src python3 -m seallog serve --host 127.0.0.1 --port 8803
```

Then open [http://127.0.0.1:8803](http://127.0.0.1:8803).

On the page:

1. Pick a seal policy (default is dry inbound) and an as-of date.
2. Edit booked seals and events, or load `inbound-ok`, `mismatch`, `tamper`, `ctpat-ok`, or `outbound-ok`.
3. Click **Check seals**. Status counts, the trailer board, and the hold/reject list update together.

CLI exit codes: `0` every load in spec, `2` at least one hold or reject, `1` usage or parse error.

### Optional install

```bash
pip install -e .
seallog check examples/inbound-ok.json
seallog serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-spec dry inbound, hyphen-insensitive serials, mismatch, tamper, C-TPAT dual seals, missing kingpin, outbound apply, outbound unsealed, transload inspect-break-apply, still-inbound, already sealed, unauthorized break, unload after inspect, missing break reason, duplicate serials, forbidden kind, bad serial, unbooked event, time order, replace, reefer recorder, missing seal, wrong kind, CLI exit codes, and the HTTP check API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/inbound-ok.json` | Two dry trailers, rear bolts intact → **OK** (exit 0) |
| `examples/mismatch.json` | Booked `B-441188`, inspected `B-441177` → **REJECT** mismatch (exit 2) |
| `examples/tamper.json` | Rear bolt reported broken → **REJECT** tamper (exit 2) |
| `examples/ctpat-ok.json` | Rear + kingpin both intact → **OK** (exit 0) |
| `examples/outbound-ok.json` | Apply `B-550011` on rear → **OK** (exit 0) |

## Limits

- Planning desk: good for a fast seal board, not a live YMS, ISO 17712 lab, or C-TPAT audit file.
- One calendar day, one board, no photo evidence and no high-security (H) vs indicative (I) grade beyond kind.
- Customs holds, carrier claims, and electronic seal (e-seal) GPS pings are out of scope.
