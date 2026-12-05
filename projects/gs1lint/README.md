# Gs1Lint

Receiving-dock GS1-128 / element-string lint.

Gs1Lint is a receiving-desk “will this barcode ingest?” planner. You describe the label profile, the expected SKU, and the scan payloads; it returns accept / hold / reject, parsed Application Identifiers, and a local AI tape.

It is a planner, not a live WMS or a GS1-certified verifier. Profiles are typical DC receiving rules, not a particular retailer ASN spec.

## How it works

1. **Normalize.** AIM identifiers (`]C1`, `]d2`, …), `<GS>` / `{FNC1}` tokens, and ASCII 29 are folded into a GS1 element string.
2. **Parse AIs.** Parentheses (`(01)…(17)…`) or a linear walk (fixed-length AIs first; variable-length AIs until FNC1/GS). If a variable field is not last and has no separator, Gs1Lint will still split on the next known AI and **HOLD** `missing_fnc1`.
3. **Check digits.** SSCC `(00)`, GTIN `(01)` / `(02)`, and GLN `(410)`–`(415)` use the GS1 modulo-10 check. A wrong digit **REJECT** `bad_check`.
4. **Dates.** `(11)` `(12)` `(13)` `(15)` `(16)` `(17)` must be real YYMMDD. Day `00` means the whole month (expiry = last day). Impossible days **REJECT** `bad_date`. Expiry before production **REJECT** `date_order`. Expiry before the desk as-of date **REJECT** `expired` on food desks (hold on serialized / gate).
5. **Profile.** Required AIs missing **REJECT** `missing_required`. Recommended AIs missing **HOLD** `missing_recommended`. Forbidden AIs (for example `(01)` on a pallet SSCC) **REJECT** `forbidden_ai`. `(01)` and `(02)` together **REJECT** `combo_01_02`.
6. **PO match.** Unknown SKUs **REJECT** `unbooked`. GTIN / SSCC / lot mismatches **HOLD**. Extra scans **HOLD** `extra_scan`. Missing scans **HOLD** `unscanned`.

### Label presets

| Id | What | Required | Recommended | Forbidden | Expire |
| --- | --- | --- | --- | --- | --- |
| `case_dated` | Dated food case | `(01)` `(10)` `(17)` | `(11)` or `(13)` | `(00)` | reject |
| `catch_weight` | Catch-weight case | `(01)` `(310n\|320n)` `(10)` | `(17)` | `(00)` | reject |
| `serialized` | Serialized GTIN | `(01)` `(21)` | `(10)` | `(00)` | hold |
| `sscc_pallet` | Pallet SSCC | `(00)` | `(02)` `(37)` | `(01)` | hold |
| `gate_sscc` | Gate / yard SSCC | `(00)` | — | — | hold |

Override `as_of`, `expire_is_reject`, `scans_per_hour`, or the AI groups on the desk object. Omit the preset and pass those fields as a custom desk.

### Ticket file

```json
{
  "desk": { "id": "RECV-1", "preset": "case_dated", "as_of": "2026-12-05" },
  "expected": [
    {
      "sku": "MILK-12",
      "gtin": "00314141999995",
      "lot": "LOT42",
      "expected_scans": 1
    }
  ],
  "scans": [
    {
      "scan_id": "S-01",
      "sku": "MILK-12",
      "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42"
    }
  ]
}
```

Scan ids must be unique. Payloads may be human GS1 with parentheses, a wedge AIM string, or a packed element string with GS (JSON `\u001d`).

## How to run

Needs **Python 3.10+**. No pip packages.

From this project folder (the staged copy in the factory repo is `projects/gs1lint`):

```bash
# List label-profile presets
PYTHONPATH=src python3 -m gs1lint presets

# Lint an example (human-readable table)
PYTHONPATH=src python3 -m gs1lint lint examples/case-ok.json

# Same result as JSON
PYTHONPATH=src python3 -m gs1lint lint examples/bad-check.json --json

# Local GS1 desk
PYTHONPATH=src python3 -m gs1lint serve --host 127.0.0.1 --port 8802
```

Then open [http://127.0.0.1:8802](http://127.0.0.1:8802).

On the page:

1. Pick a label profile (default is dated food case) and an as-of date.
2. Edit expected SKUs and scan payloads, or load `case-ok`, `bad-check`, `missing-lot`, `expired`, or `sscc-pallet`.
3. Click **Lint ticket**. Status counts, the AI tape, and the hold/reject list update together.

CLI exit codes: `0` every scan in spec, `2` at least one hold or reject, `1` usage or parse error.

### Optional install

```bash
pip install -e .
gs1lint lint examples/case-ok.json
gs1lint serve
```

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Coverage includes in-spec food cases, GTIN check digits, missing lot, expired dates, pallet SSCC with AIM/GS, catch-weight `(310n)`, implied FNC1, `(01)+(02)` combo, unscanned / extra / unbooked, GTIN and lot mismatch, day-00 month dates, CLI exit codes, and the HTTP lint API.

## Examples

| File | What you should see |
| --- | --- |
| `examples/case-ok.json` | Two milk cases with GTIN, pack date, expiry, lot → **OK** (exit 0) |
| `examples/bad-check.json` | GTIN check digit 6 (should be 5) → **REJECT** bad_check (exit 2) |
| `examples/missing-lot.json` | Dated-case symbol without `(10)` → **REJECT** missing_required (exit 2) |
| `examples/expired.json` | `(17)261101` before as-of 2026-12-05 → **REJECT** expired (exit 2) |
| `examples/sscc-pallet.json` | `]C1` SSCC + content GTIN + count + lot → **OK** (exit 0) |

## Limits

- Planning desk: good for a fast receiving check, not a live WMS, GS1 verification lab, or ISO/IEC 15416 grade.
- AIs covered are the dock set (SSCC, GTIN, dates, lot, serial, count, weight, GLN, PO, internal 90–99). Healthcare `(7003)` and coupon AIs are out of scope.
- Code 128 start/FNC1 bytes are inferred from AIM `]C1` or an element string; the UI tape is a decode map, not a printable barcode.
