# Troubleshooting

| Symptom | Action |
| --- | --- |
| Setup window closes or Python is missing | Extract the full ZIP. Run Setup-Tatkal.bat from Command Prompt to see messages. Install Python 3.12 x64 with pip and launcher support. Check py -3.12 -V. |
| Package installation or Chromium download fails | Check internet access, available disk space and folder permissions. Run Start-Tatkal.bat --check. With the environment activated run python -m pip check and python -m playwright install chromium. On Linux check Playwright system libraries. |
| Copied installation fails | Stop the app, rename only .venv and rerun Setup-Tatkal.bat. Do not rename the database or key. |
| Connection refused | Start the server on the same computer. Keep its console open. Visit http://127.0.0.1:3000/health and then http://127.0.0.1:3000/. A cloud preview or another computer's localhost will not work. |
| Port occupied | Stop the earlier instance from its original folder or use Ctrl+C there. Do not terminate unrelated processes. |
| Shutdown not acknowledged | Use Ctrl+C in the server console. Manual Uvicorn sessions do not use the launcher stop file. A crash may leave a stale marker. Starting the launcher again replaces it if the port is free. |
| Local rules instead of AI | Check ollama list, install a local model and use System setup to refresh the list. Start the service on 127.0.0.1:11434. Invalid responses and timeouts also activate local rules. |
| Journey data locked | Stop the app. Restore a known-good backup of journey.db and its matching journey.db.key together. Never replace a missing key with a new one. Recovering encrypted journeys without the original key is not possible. |
| Passenger vault empty or locked | Use the original browser profile, port and exact address. Check storage permission and passphrase. The vault locks on reload and after inactivity. The database key cannot unlock it. |
| No reminder | Check system clock, origin date, notification permission, sleep and browser throttling. Keep the dashboard open. |
| Simulation fails | Choose a supported sample route, class and date. Check alias count, budget, scenario, duplicate history and Chromium. Test holds and approvals can expire. Review decisions before trying again. |

When requesting help, share the version and sanitized error text. Never attach your database, key, passenger data, private screenshots or credentials.
