# Phase 6 security and performance report

## Scope and evidence

Compared with Phase 5 commit bce30b3 on Linux with Python 3.12.14, Playwright 1.62 and Chromium 156. The baseline passed 99 tests and the dashboard regression. Phase 6 passed 120 pytest cases with warnings treated as errors plus the separate Chromium regression. All booking actions used the isolated simulator, temporary databases and test aliases. No IRCTC transaction was performed.

## Findings and controls

| Area | Review result and action |
| --- | --- |
| API access | A server bound beyond loopback previously had no application-level locality check. Requests now require a local peer and Host. The app checks browser origin and fetch metadata, rejects foreign origins and requires JSON for POST. The launcher binds only to 127.0.0.1 and disables proxy headers. |
| Validation and disclosure | Validation errors could echo submitted values. Responses now omit those values. API writes have a 16 KiB limit. Journey deletion keys must fit positive SQLite integers. Known credential patterns are rejected before chat inference. Model responses are capped at 1 MiB. |
| Database and SQL | Reviewed the planner and simulator SQL. User values are bound parameters. Memory reset uses a fixed internal table list. No SQL injection finding was confirmed. Added a persistence test with an apostrophe in a station name. POSIX database files now use owner-only permissions and reject a final symlink. SQLite secure deletion is enabled. Database errors return a generic 503. |
| Browser and XSS | Dashboard rendering uses text nodes. No script injection finding was confirmed. Added a same-origin dashboard content policy, frame blocking, nosniff, same-origin resource policy and no-referrer. API responses use no-store. The optional FastAPI documentation pages retain their external documentation assets and are excluded from the dashboard CSP. |
| Passenger privacy | The existing AES-GCM vault now locks after ten idle minutes, checked every 15 seconds and on visibility changes. Browser checks verify the decrypted list is cleared and the encrypted data can be unlocked again. Disabled Uvicorn access logging and removed simulator traceback logging. No raw prompts or vault records are written to the simulation ledger. |
| Automation | Verified the fixed, offline simulator document allowlist, blocked external requests, cancellation, duplicate checks, bounded search retry, alternative selection, approval expiry, declined payment and receipt verification. Real booking and payment remain manual. |

## Dependencies and installation

pip-audit 2.10.1 reported **zero known vulnerabilities** for the 25 installed application and test packages plus the Windows tzdata and colorama versions. The audit used an exact pip freeze with those Windows packages added, using the PyPI advisory service with dependency resolution disabled. A clean Linux install produced the same freeze. pip check passed. This snapshot excludes the operating system, browser binary, Ollama and Python interpreter. Recheck advisories after upgrades.

Windows x64 CPython 3.12 wheel downloads succeeded, including Windows-only dependencies supplied explicitly during cross-platform resolution. The batch file was reviewed but could not be executed on Windows. Linux setup and startup were exercised using system Chromium. Ollama network and malformed response handling used controlled test doubles. No live model quality assessment was performed.

## Measurements

The benchmark used three alternating Phase 5 and Phase 6 runs on the same machine. Each used a new temporary database containing 1,000 synthetic reports with 20 events each. After warming each endpoint it made 100 sequential TestClient requests accepting gzip. Values below are medians of the three per-run medians and p95s, in milliseconds. Body sizes exclude headers.

| Request | Median before → after | p95 before → after | Body bytes before → after |
| --- | ---: | ---: | ---: |
| Unchanged simulation history | 12.846 → 1.566 | 16.245 → 1.884 | 104,908 → 0 |
| Latest journey, empty | 1.314 → 1.747 | 1.798 → 2.186 | 4 → 4 |
| Dashboard HTML | 2.055 → 2.297 | 2.595 → 2.844 | 19,864 → 5,000 |

Conditional requests skip unchanged history reads, aggregation, serialization and dashboard rebuilding. Median time fell 87.8% for this case. New events still require a full refresh. The dashboard gets clock and model discovery from one status call instead of two model-list lookups per refresh. SQLite indexes cover journey recency and status/fare aggregation. Gzip reduced the HTML body by 74.8%. The HTML and empty journey medians increased by 0.242 and 0.433 ms respectively. These measurements do not establish full browser load time, live AI latency or concurrent throughput.

Run from the repository root with the environment activated.

```bash
python -m pytest -q -W error
python tests/browser/dashboard.py
python -m tests.benchmark
```

The browser run covers journey planning, mock comparison, Tatkal reminders, passenger CRUD, vault locking, failed chat transport and recovery, manual approval, duplicates, emergency stop, history, analytics and memory reset at desktop and mobile widths. Restart tests recreate the application lifespan with the same temporary database and check interrupted runs and persistent records.

## Remaining trust boundaries

Use a private device, one process and one user. Loopback checks cannot distinguish trusted users from other software on the same machine. Do not expose the server through a proxy. Database records, demonstration screenshots and browser reminder history are not encrypted by the application. Windows uses inherited filesystem permissions. Protect the containing folder and backups with OS access controls and disk encryption. SQLite deletion does not guarantee physical erasure. Never enter secrets or real passenger details into the simulator or chat. Pattern filtering cannot recognize every possible secret. Keep third-party debug logging disabled.
