# TATKAL AI AGENT 1.0.0

[Installation](INSTALL.md) · [User guide](USER_GUIDE.md) · [Troubleshooting](TROUBLESHOOTING.md) · [Security](SECURITY.md) · [Tests](TESTING.md) · [Changes](CHANGELOG.md)

TATKAL AI AGENT is a single-user journey planner with a responsive FastAPI dashboard.
It prepares a draft and calculates the scheduled Tatkal opening time. It has
no live train, fare, availability, or reservation feed. Station and train
inputs are checked for format only. Verify eligibility and schedules on IRCTC.
Real bookings, CAPTCHA, OTP and payment stay under manual user control.

## Run locally

For automatic setup, install Python 3.12 and extract the entire ZIP. On Windows double-click **Setup-Tatkal.bat** for first use. Use **Start-Tatkal.bat** and **Stop-Tatkal.bat** thereafter. On macOS or Linux run python3 start_local.py in this folder. First launch needs internet for Python packages and the Playwright Chromium download unless a system chromium executable is available. Keep the terminal open while using the dashboard. No ChatGPT account, OpenAI key or Ollama installation is required. The launcher checks installed versions and dependency consistency on each start. After setup you can use local rules offline.

Complete the setup wizard or reopen **System setup** to check local storage and choose a model. Use `python3 start_local.py --stop` to stop a launcher session on macOS or Linux.

**Before upgrading**, back up your data. Version 1.0.0 migrates saved journeys to AES-SIV on first planner access. Keep journey.db and journey.db.key together in a protected directory. Losing the key loses access to saved journeys. The browser passenger vault uses a separate passphrase.

### Manual setup

From the repository root with Python 3.12 on Linux or macOS, run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m playwright install chromium
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000
```

For Windows PowerShell use `py -3.12 -m venv .venv` and
`.\.venv\Scripts\Activate.ps1` for the first two steps. Open
http://127.0.0.1:3000/ for the dashboard or /docs for the API. Stop with Ctrl+C.
The dashboard and API accept loopback traffic only. Use the exact address above on the computer running the server. Public previews, LAN access and cross-origin requests are blocked.
Keep access private. Use one server process and one user. All dashboard clients share journey and simulator data and can control the same run. The app has no login.

## Local setup and troubleshooting

1. Download [Python 3.12](https://www.python.org/downloads/) for your platform. On Windows use 64-bit Python with the launcher enabled. Extract the ZIP into a private, writable folder outside shared drives. Do not run from inside the ZIP.
2. Run `Start-Tatkal.bat --check` in Windows Command Prompt or `python3 start_local.py --check` on Linux/macOS to check and repair packages and locate Chromium. Internet is needed for missing downloads. If the virtual environment is damaged, stop the server, rename only the .venv folder and relaunch.
3. If the page does not open, keep the terminal running, check http://127.0.0.1:3000/health and use the same browser profile and address as before. Close a previous instance with Ctrl+C if port 3000 is busy. Use `--no-browser` to suppress automatic opening.
4. If simulation fails to launch, activate the environment and run `python -m playwright install chromium`. Check OS library requirements on Linux. If the database is unavailable, verify disk space and write permissions. Do not delete journey.db to troubleshoot.
5. Keep the database and backups in a private account folder. Enable disk encryption. The vault locks after roughly ten idle minutes or on page exit. Save the passphrase separately. Browser data and database backups are independent.

See [release testing](TESTING.md) for current results and [the Phase 6 report](SECURITY_PERFORMANCE.md) for historical benchmarks.

## Plan with the agent

Choose an installed Ollama model or **Local rules**. Try “Delhi to Jaipur”
and follow up with “tomorrow evening in 3A budget 1800”. Chat carries
structured journey fields between turns in the current page. **New chat**
clears that context and leaves the form intact. Resolve missing details
or conflicting preferences before starting the simulator.

The agent validates JSON from the model. Its optional calls list can only
plan a journey, select test aliases, search the sample catalog and start a
simulation. Planning comes first and simulation comes last. The middle
two tools may run in either order. Tools receive validated application
state. The model cannot set a browser URL, supply code or approve payment.
Malformed responses and unavailable models trigger local parsing.

The budget is a total in simulated credits for the whole party. Scores
compare services on the same route and class. The maximum points are

| Preference | Duration | Fare | Departure | Simulated seats |
| --- | ---: | ---: | ---: | ---: |
| Fastest | 50 | 20 | 10 | 20 |
| Cheapest | 15 | 55 | 10 | 20 |
| Morning or evening | 20 | 15 | 45 | 20 |

An explicit train number gets priority within budget. Watch the live
plan and score breakdown as the browser checks seats. The lost-hold
scenario expires the first selection. The agent tries each alternative
at most once, skips unaffordable or full trains and verifies the receipt
against the approved journey before saving a ticket.

Model, budget and ranking preferences persist in this browser. Analytics
cover all runs in the database. **Clear agent memory** requires confirmation
and an idle agent. It deletes shared saved journeys, run history, decisions,
screenshots and simulated tickets, resetting seat counts and duplicate checks.
It also clears this browser's test profiles, reminder history and preferences.
The encrypted passenger vault is retained. This is a logical database reset,
not secure erasure of backups or storage media.

## Run a simulation

1. Open **Agent** in the dashboard. Choose **Use example** or type
   “New Delhi to Mumbai tomorrow in 3A for two passengers”. You can also
   import the journey form. Only explicitly selected sample train numbers
   are copied from the form.
2. In **Test profiles**, enable up to four fictional aliases and save them.
   The first enabled profiles are selected in order. This roster is local to
   the browser and deliberately separate from the encrypted passenger vault.
   Only enter fictional data. The simulator never asks for credentials.
3. Choose a preference and scenario. **First train full** demonstrates
   a fallback. **All trains full** ends before payment. **Payment declined**
   simulates a failed payment after approval. **Normal service** uses
   simulated inventory. Select **Start Agent**.
4. Check **Decisions** and the stage screenshots. At the gateway, review the
   train, date, test passengers and credits. Select **Confirm simulated payment**
   within two minutes to receive a SIM-prefixed PNR. No funds move.
   Approval remains pending across reloads. **Stop Agent** cancels at a
   checkpoint. **Emergency stop** also cancels the running browser task.
   Neither action reverses an already committed ticket.
5. Inspect previous runs in **Booking history**. For another successful test,
   change the date, route or party. A test alias can only book a given route
   and boarding date once, including on alternative trains.

### Simulator boundaries and reliability

The browser loads app/simulation/rail.html from memory at one fixed loopback
URL in an offline Playwright context. Other requests are aborted and service
workers are disabled. There is no configurable target URL. The simulator
does not open the manual IRCTC link. Local Ollama is optional for extracting
instructions. Deterministic rules validate the trip and rank matching
services by requested sample number, departure preference and duration.
Use station names or codes from the sample catalog, an explicit date or
relative day, and SL, 3A, 2A or CC. Passenger count defaults to one.
Simulations run immediately without waiting for the real Tatkal window.

Each sample train starts with four simulated seats per date and class.
Credits are fictional. SQLite checks passenger overlap and capacity again
when it commits the ticket, PNR, report and final screenshot together.
Search can retry once on timeout. Payment is never retried. Browser actions
have a 4.5 second timeout and the workflow has a three-minute limit.
Restarting the server marks incomplete runs failed. Run history shows the
latest 50 entries. Logs and JPEG stage captures persist in the local
database without automatic deletion or encryption. The raw instruction
is not part of the stored report. Use a separate TATKAL_DB file for an
independent practice ledger.

## Plan a journey

Try "New Delhi to Mumbai Central tomorrow in 3A for 2 passengers".
Local rules handle common English routes, weekdays, today, tomorrow,
day after tomorrow, named dates, DD/MM/YYYY and YYYY-MM-DD. The initial
draft defaults to two days ahead, 3A and one passenger. Chat updates form
fields. Review every field before selecting Save journey. Saved journeys go into journey.db (override with TATKAL_DB). The last Phase 2 record migrates automatically. Saving a changed draft creates another journey. Remove obsolete entries to stop their reminders.
Expired journeys are not automatically restored. Activity and chat history last until reload.

Opening time is one calendar day before departure from the train's originating
station in Asia/Kolkata. The default assumes same-day boarding. Expand the
earlier start option for overnight trains. 3A, 2A and CC use 10 AM IST,
SL uses 11 AM IST, and 1A has no Tatkal opening. A passed opening time says
nothing about remaining seats. The form accepts 1–4 passengers.

## Prepare a booking

- Search stations by name or code. Compare 42 fictional services across seven
  bidirectional sample routes. Class filters the matches. Departure preference
  ranks them, then duration breaks ties. Sample trains set their origin date
  automatically. A manually typed number always uses the manual schedule.
- Save a trip, create a local passenger passphrase, add profiles and select
  the travellers for that trip. Verify both checklist items. Prepared status
  does not guarantee availability. The official IRCTC button opens a new tab
  without sending trip or passenger data.
- Profiles and assignments are encrypted in browser storage with AES-GCM
  and a PBKDF2-SHA256 key (600,000 iterations). Use HTTPS or loopback.
  Lock after use. Closing or refreshing locks profiles. Use the same browser
  profile, hostname and port next time. Clearing site data or forgetting the
  passphrase loses access. Saved journeys are encrypted separately. Notification history and simulator records are unencrypted. Use a trusted device and keep passenger details out of chat.
- Desktop alerts require browser permission. Keep one dashboard tab open
  and the device awake. Check the browser and OS notification settings.
  Alerts run at 15, 5 and 1 minute before scheduled openings. Suspension
  or timer throttling can cause missed reminders. History keeps the latest
  200 events locally. A desktop request does not confirm OS delivery.

## Optional browser regression test

With the virtual environment active, run these commands from the project root.
The test uses an isolated database, Chromium and simulated notifications. It also launches the offline agent through the dashboard, checks manual approval, duplicates and emergency stop. The pytest suite uses Chromium too. On Linux systems missing browser libraries use the official Playwright installation guidance for your distribution.

```bash
python tests/browser/dashboard.py
```

## Optional Ollama

Install the official [Ollama package](https://ollama.com/download) for your OS. On Windows start the installed app. In a terminal verify `ollama --version`. To run the service manually, start `ollama serve` if needed and run
`ollama pull llama3.2:3b` in a second terminal. To use another installed
model, set OLLAMA_MODEL to its exact name including tag before starting
FastAPI. The server contacts 127.0.0.1:11434 on the same machine.
Check `ollama list` and select the exact local tag on the dashboard.
For a persistent session default set `$env:OLLAMA_MODEL="llama3.2:3b"` in PowerShell or `export OLLAMA_MODEL=llama3.2:3b` in a POSIX shell, then launch from the same terminal. Choose Local rules to skip inference. If discovery fails, check that the service is running locally and refresh after downloading a model.
The chat sends journey text to the local model for structured extraction.
Do not enter credentials or payment information. Local rules remain available
if the model is absent, times out or returns invalid data.

## API and layout

| Method and path | Purpose |
| --- | --- |
| GET /health | API liveness |
| GET /api/status | Ollama model presence and IST clock |
| GET /api/models | Discover installed local models and the default |
| POST /api/chat | Send message with optional model and context, reuse returned context on the next turn |
| POST /api/simulation/clear | Reset shared journey and simulator memory with `{"confirm":true}` |
| GET /api/countdown | Opening time for start (YYYY-MM-DD) and travel_class |
| GET /api/journey | Most recently saved journey or null |
| POST /api/journey | Validate and save preferences |
| GET /api/catalog | Mock stations and train schedules |
| GET /api/journeys | Stored journeys with opening times |
| DELETE /api/journeys/{key} | Remove a saved journey |
| GET /api/simulation/runs | Current run ID and recent reports with decisions |
| POST /api/simulation/runs | Start one simulation with message, profiles, preference, model, budget and scenario |
| POST /api/simulation/runs/{id}/approve | Approve the waiting run with `{"confirm":true}` |
| POST /api/simulation/runs/{id}/stop | Request stop with `{}` |
| POST /api/simulation/runs/{id}/emergency | Cancel immediately with `{}` |
| GET /api/simulation/frames/{id}/{stage} | View a captured JPEG |

app/main.py registers routes and static assets. app/api/planner.py handles
HTTP and SQLite. app/agent.py extracts preferences and app/journey.py
defines validation and scheduling. app/static contains the dashboard,
original train artwork and Lucide icons with their license. tests covers
health, scheduling, parsing, simulated Ollama responses, storage and HTTP.
