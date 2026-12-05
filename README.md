# deposit-cover-check

Recheck synthetic household deposit lists against pinned deposit-insurance category limits.

[![Checks](https://github.com/bde-labs/deposit-cover-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/deposit-cover-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own files
uvx --from git+https://github.com/bde-labs/deposit-cover-check deposit-cover-check path/to/household.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/deposit-cover-check
deposit-cover-check path/to/household.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/deposit-cover-check.git && cd deposit-cover-check
python3 -B -m deposit_cover_check samples/clean.json
```

The bundled sample exits 0:

```
samples/clean.json: retirement-servicing info: April 10, 2026 GENIUS Act stablecoin-reserve proposal (FR doc 2026-06974, proposed 12 CFR 330.11(a)(3)) is not final as of 2026-11-30 and is not modelled
```

An offline teaching and regression aid for synthetic household deposit lists. All examples are synthetic. The FDIC determines actual coverage from bank records. This tool is not legal or financial advice. Rules are pinned to the eCFR date 2026-11-30.

Run `python3 -B -m deposit_cover_check samples/clean.json`, or add `--json` for structured results. Exit codes are 0 for matching results, 1 for mismatches, and 2 for invalid input or files. Amounts are integer cents.

Input is a JSON object with `people` (objects with `id`), `banks` (objects with `id` and `charter_id`), `accounts`, and `stated` (a `by_person_bank_category` array and `household_uninsured`). Each account has `id`, `bank`, `category`, `balance`, and `owners`. Joint accounts include `joint` with the four qualification booleans and optional owner `shares`. Trust accounts include `trust` with `grantors`, `beneficiaries` (each with `id`, `kind`, and `contingent`), optional `grantor_shares`, and optional `subtype`. Servicing accounts include `mortgagors` with `id` and `amount`. Shares are exact decimal or rational strings; omitted shares are equal. See the samples for input and stated row examples. Unknown keys, invalid references, and malformed values are rejected.

Accounts at branches with the same charter are aggregated (12 CFR 330.3(a)-(b)). Single and qualifying joint accounts have separate limits (330.6 and 330.9). Trust coverage counts up to five eligible beneficiaries per grantor, with a joint ownership exception (330.10). Certain retirement accounts have a separate limit (330.14(b)(2)). Mortgage principal and interest servicing is assessed per mortgagor; taxes and insurance are added to single ownership (330.7(a), (d)). This model follows only the specified simplified inputs and does not determine actual coverage.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/deposit-cover-check/issues) or start a [discussion](https://github.com/bde-labs/deposit-cover-check/discussions). Run `bash check` from the repository root to verify all tests offline.
