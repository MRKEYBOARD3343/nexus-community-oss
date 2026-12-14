# Supervised workflow

Run commands from the source directory. `--db` is a local path and must appear before the command. First initialize a new ledger, then add a task:

```sh
python -B -m nexus_community --db board.sqlite3 init
python -B -m nexus_community --db board.sqlite3 new docs-1 "Documentation" "Check installation instructions and fix inaccuracies"
```

For the two seats, record the actual reported allowance and observation time. Substitute current, real values below. The 10% reserve is a fixed default, not a prediction of how much work a task consumes. Use one label per actual shared quota pool.

```text
python -B -m nexus_community --db board.sqlite3 observe builder PERCENT --observed UTC_TIMESTAMP
python -B -m nexus_community --db board.sqlite3 observe reviewer PERCENT --observed UTC_TIMESTAMP
```

If you just observed the balance, you can use `--observed-now` instead of `--observed UTC_TIMESTAMP`. This records your report at the current local clock time; it does not query a provider.

An optional `--reset UTC_TIMESTAMP` expires the observation at the indicated reset; the next allowance remains unknown until recorded. Timestamps require an explicit timezone. Example format: `2026-01-01T12:00:00Z` (format example only, not a current observation).

```sh
python -B -m nexus_community --db board.sqlite3 recommend docs-1
python -B -m nexus_community --db board.sqlite3 assign docs-1 builder reviewer
python -B -m nexus_community --db board.sqlite3 handoff docs-1
```

`recommend` is a suggestion, sorted by remaining reported percentage and stable seat ID. It excludes unavailable and busy seats. Percentage values do not measure comparable model capacity or predict task success. Check skill fit before assigning.

Share the handoff only after checking its contents. Complete the work in a separately trusted environment. Substitute the actual attempt number, candidate commit identifier, and reported test counts:

```text
python -B -m nexus_community --db board.sqlite3 deliver docs-1 1 builder CANDIDATE_HASH PASSED TOTAL
python -B -m nexus_community --db board.sqlite3 handoff docs-1
```

Give the reviewer the exact candidate and evidence, and record their actual decision. The second handoff includes the SHA-256 delivery receipt. Use that value, not a new hash or an approximation.

```text
python -B -m nexus_community --db board.sqlite3 review docs-1 1 reviewer CANDIDATE_HASH DELIVERY_SHA256 REVISE "Describe the actual issue"
```

`REVISE` permits an explicit next assignment, with fresh capacity. `PASS` requires nonzero fully passing reported tests and a matching delivery; `BLOCKED` ends the tracked task. Repeated identical delivery or review receipts are idempotent while the attempt remains current. An old attempt may be inspected but cannot be rewritten by replaying it.

```sh
python -B -m nexus_community --db board.sqlite3 status
python -B -m nexus_community --db board.sqlite3 history docs-1
python -B -m nexus_community --db board.sqlite3 evidence docs-1
```

If work cannot continue, the operator may record a stop using `block TASK REASON`. Confirm external work is actually stopped before freeing the seat. This command does not terminate processes, change accounts or revoke tokens.

## Recovery

Close the program normally and reopen the same database path. Assignment and receipt writes use SQLite transactions. There is no automatic task replay. A duplicate delivery with exactly the same data returns its existing digest; different bytes for the same attempt are refused. Keep a backup of the closed ledger if desired. Manual tampering, multi-host synchronization and hostile users are out of scope.
