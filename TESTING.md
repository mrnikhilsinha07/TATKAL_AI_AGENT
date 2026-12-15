# Verification report · 1.0.0

## Verified on Linux

- Baseline 3a206a1 passed 120 pytest tests and the standalone Chromium regression.
- The release passed 127 pytest tests with warnings treated as errors in 19.51 seconds. The separate Chromium dashboard regression passed. That browser run is not included in the 127.
- A fresh Python 3.12.14 environment installed the release requirements and passed pip check. The launcher detected system Chromium 156 and no local Ollama model. Tests used Playwright 1.62.0 with temporary databases and browser profiles.
- Verified launcher startup, HTTP health, dashboard rendering and graceful CLI shutdown with port closure. Browser launch readiness was unit-tested with a simulated browser handoff. Chromium loaded the actual dashboard.
- Checked first-run setup, model persistence, system indicators, wizard layout at 320, 390 and 1280 pixels, dashboard layout including 768 pixels, journey editing and comparison, passenger confirmation and CRUD, locking, notifications, network recovery, simulated approval, errors, duplicates, emergency stop, alternative selection, memory reset and history.
- Verified migration from plaintext, ID preservation, compatibility with older records missing origin dates, wrong and absent keys, corrupted ciphertext and restoring the correct key.
- pip-audit found no known advisories for the 28 resolved Linux packages plus the Windows tzdata and colorama versions. This check excludes OS and browser binaries.
- Windows x64 Python 3.12 wheel downloads succeeded with Windows-specific packages included explicitly. The batch files were reviewed.

## Still requires native testing

On Windows, extract the ZIP into a fresh user folder, run Setup-Tatkal.bat and verify the default browser opens. Test Start-Tatkal.bat after closing, check the encrypted journey survives restart and use Stop-Tatkal.bat to confirm port 3000 is released. Verify Windows folder permissions and notification delivery. Native Windows and the Playwright-managed browser download path were not exercised here.

With a real local Ollama installation, pull a model, refresh the wizard and verify extraction, follow-up answers and manual approval using test aliases. Stop Ollama and repeat using local rules. Live inference was not performed. Tests used controlled model responses, malformed JSON, transport failures and real absence of a local model.

## Reproduce

Activate the virtual environment from the extracted project folder.

```bash
python -m pip check
python -m pytest -q -W error
python tests/browser/dashboard.py
```

No live reservation, payment or automated interaction with IRCTC is part of this test plan.
