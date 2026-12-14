# Scope and source provenance

This release candidate adapts the canonical JSON, duplicate-field rejection, bounds and digest helpers of an existing offline coordination-admission rehearsal into a generic local application. The original rehearsal's fixed synthetic task slots, local Git publication simulation and private-project names are not distributed. The SQLite task model and command line were written for this candidate.

## Included

Python standard-library modules, a single local SQLite ledger, deterministic receipt encoding, unit tests, a temporary synthetic demonstration, and operating documentation.

## Excluded

Private controller, native process launcher and sandbox, credentials, browser bridge, live provider integrations, background scheduler, automated dispatch, automatic publishing, private media/research, private paths and ledgers. The package does not need or import private project code.

## Trust and limitations

Single trusted operator, not a multi-user authenticated system. Provider quotas are manually entered; the application cannot verify identities, test execution, actual balance or independent review. The database is not cryptographically tamper-proof. It has no live agent control. No Windows/macOS runtime test has yet been recorded for this exact candidate. Operator stops are state records, not external process control.

The owner has authorized release of this Community source under the [MIT license](../LICENSE), copyright (c) 2026 Thomas Hall. Public release still requires independent installation/behavior review and verification of the publication-only repository. Do not copy private repository history, state, or artifacts into a public repository.
