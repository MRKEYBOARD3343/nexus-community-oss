# Nexus Community

**Release candidate 0.1.0rc2 | Local, supervised multi-agent coordination**

When several people or coding assistants share a project, the difficult part is often knowing who owns the next task, which candidate was tested, which review belongs to it, and whether another assignment will exhaust a quota. Nexus Community offers a small local ledger for that work. It is provider-neutral and runs with the Python standard library.

## Try it in two commands

Use Python 3.10 or newer. From this directory, run:

```sh
python -B -m nexus_community demo
python -B -m unittest discover -s tests -v
```

The reproducible demo uses a temporary SQLite database, synthetic reports, a refused 2% assignment, a revision, a database reopen and an accepted second attempt. It does not contact or invoke a model, run anyone's code, or claim a real software review.

![Actual generated synthetic demo report](docs/demo.png)

Open [the offline demo report](docs/demo.html), or regenerate it with `python -B -m nexus_community demo --format html > demo.html`. The screenshot depicts this generated report, not a live dashboard.

## What works

- Track manually observed capacity for any named seat; one seat can represent a shared subscription group.
- Refuse new assignments with missing, expired, or below-reserve capacity observations.
- Suggest a pair of available seats using reported percentages, excluding busy and reserved seats. This is a read-only heuristic, not a task-fit model or automatic assignment.
- Keep an assigned implementer and distinct reviewer label per attempt.
- Make handoffs and exact candidate/receipt identifiers explicit.
- Record revisions, reported tests, reviews and operator stops in a persistent ledger.
- Reopen the same ledger without silently reassigning completed work.
- Check recorded receipt digests and refuse conflicting duplicates.

## Manual workflow

```sh
python -B -m nexus_community --db board.sqlite3 init
python -B -m nexus_community --db board.sqlite3 new docs-1 "Improve documentation" "Correct the installation example"
python -B -m nexus_community --db board.sqlite3 status
```

Record actual observed capacity for two distinct seats, using a current UTC timestamp (not a guessed reading). Use `recommend TASK` to inspect a suggested pair, then explicitly assign, retrieve the handoff, perform work in your own trusted environment, and record the observed delivery. The review must reference exactly that attempt, candidate and delivery digest. See [the workflow guide](docs/workflow.md) for commands and failure cases.

## Design boundary

This is a **manual coordination board**, not an autonomous coding-agent runner. It does not call APIs, scrape quota screens, automate browsers, run shell commands, access remote repositories, install updates, authenticate agents, or promote code. Agent names, quotas, test counts and reviews are operator-entered reports. A digest checks bytes, not reviewer identity or truth. The `ACCEPTED` state is a recorded workflow decision, not a release or security certification. Reserve threshold is 10%; quota observations expire after 15 minutes or at an explicitly recorded reset, whichever arrives first. A reset never implies restored capacity.

The ledger is local to one trusted operator. Do not expose its database to untrusted writers or treat it as a server or audit-grade tamper-proof log. Keep personal project details, tokens and private content out of shared handoffs. Do not commit database files. Operator blocking releases the *tracking slot* only; verify any real external work is stopped before reassigning a seat.

## Development and release status

This candidate is derived from the data-only coordination receipt rehearsal, with a new reusable local task ledger and CLI. It does not contain the private controller, browser integration, project history or live configuration. See [scope and provenance](docs/scope.md), [roadmap](docs/roadmap.md), [contributing](CONTRIBUTING.md) and [security](SECURITY.md).

**License:** [MIT](LICENSE), copyright (c) 2026 Thomas Hall. The owner authorized publication of Nexus Community under MIT. This is a release candidate pending independent installation and source review. No third-party adoption or production integration is claimed.
