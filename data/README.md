# JSON data storage

`mock` is the static source of truth. `working` is disposable application storage.

```text
data\
  mock\
    seed.json        Reference rules, demo users and three simple fictional scenarios
    discharge.json   Example update input, not an automatically applied change
  working\
    database.json    Mutable cases, requests, approvals, deadlines and event history
    .write.lock      Exists only while a command writes
```

Run these commands from the project root with the `.venv` active (see the [README](../README.md) setup):

```powershell
python -m claims init
python -m claims list
```

Initialization copies the mock reference records and three scenario definitions into the working database and creates each case's initial state and audit event. No payer replies are scripted in the source fixtures; a user enters each fictional payer response during the workflow. Initialization validates the complete replacement before writing and does **not** modify the mock files.

Running `init` again preserves existing work, including newly created cases. To retest from the original fixtures:

```powershell
python -m claims init --reset --yes
```

The optional Python UI (`python -m claims.ui`) uses this same working store. Opening or refreshing
it preserves your run. Its **Working data** panel requires a confirmation checkbox before reset.
Use `python -m claims.ui --working-dir .\data\practice-run` for a separate UI run. Do not edit the
working JSON manually while either interface is open; use commands/forms and refresh after CLI changes.

This replaces **only** `data\working\database.json`. Working changes, cases and history in that file are discarded. Other files are not deleted. Copy the working database somewhere safe first if you want to retain a run. The app never resets corrupted data automatically.

To keep several independent practice runs:

```powershell
python -m claims --working-dir .\data\practice-run init
python -m claims --working-dir .\data\practice-run list
```

Use the same `--working-dir` for subsequent commands. It must not overlap `data\mock`. Only the default `data\working` directory is ignored by Git; keep custom runs out of version control yourself.

The Playwright walkthrough is retained for later visual validation but is **not to be run until
the application is complete**. When resumed, it uses a separate practice store and does not reset
your normal working database.

## Editing data

- Change mock fixtures deliberately to design new scenarios, then explicitly reset the desired working run.
- Use application commands to change working cases. Do not hand-edit `database.json`: replay detects state/history mismatches, and reference data is fingerprinted.
- Rules are fictional, versioned configuration. If their meaning changes, use a new rule-set ID and reset for a fresh experiment.
- Amounts are integer INR paise; stored timestamps are UTC with `Z`. Offset-aware input is normalized. Day rules use IST calendar dates.
- Demo user names (`desk`, `supervisor`, `system`, `payer`) select simulated roles, not authenticated identities.
- No real patient records, credentials, external mailboxes or production payer connections are used.

## Reliability boundary

Each command takes an exclusive file lock, validates the existing data, and atomically replaces the JSON database after persisting a temporary file. A failed write keeps the previous database. Concurrent writers are refused rather than silently overwriting each other.

After a process crash, a lock may remain. Check that no writer is running before removing that exact `.write.lock` file. Do not delete the working directory to recover it.

Every case event contains its resulting state snapshot and a chained hash. Replay checks the sequence and rebuilds the state from those snapshots. This is deliberately simple and verbose for a small learning dataset; it is not a tamper-proof legal audit system or a multi-user production database.

See [Milestone 1](..\docs\milestone-1-case-engine.md) for complete command examples.
