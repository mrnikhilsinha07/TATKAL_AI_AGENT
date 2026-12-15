# TATKAL AI AGENT

Phase 3 is a single-user journey planner with a responsive FastAPI dashboard.
It prepares a draft and calculates the scheduled Tatkal opening time. It has
no live train, fare, availability, or reservation feed. Station and train
inputs are checked for format only. Verify eligibility and schedules on IRCTC.
Bookings, CAPTCHA, OTP and payment stay under manual user control.

## Run locally

For automatic setup, install Python 3.12 and extract the entire ZIP. On Windows double-click Start-Tatkal.bat. On macOS or Linux run python3 start_local.py in this folder. First launch needs internet for dependencies. Keep the terminal open while using the dashboard. No ChatGPT login is required.

### Manual setup

From the repository root with Python 3.12 on Linux or macOS, run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000
```

For Windows PowerShell use `py -3.12 -m venv .venv` and
`.\.venv\Scripts\Activate.ps1` for the first two steps. Open
http://127.0.0.1:3000/ for the dashboard or /docs for the API. Stop with Ctrl+C.
For an authenticated cloud preview bind to 0.0.0.0 on port 3000.
Keep access private. Saved journeys are shared per database
and no app-level login.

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
  passphrase loses access. Journey data and notification history are separate
  and unencrypted. Use a trusted device and keep passenger details out of chat.
- Desktop alerts require browser permission. Keep one dashboard tab open
  and the device awake. Check the browser and OS notification settings.
  Alerts run at 15, 5 and 1 minute before scheduled openings. Suspension
  or timer throttling can cause missed reminders. History keeps the latest
  200 events locally. A desktop request does not confirm OS delivery.

## Optional browser regression test

With the virtual environment active, run these commands from the project root.
The test uses an isolated database, Chromium and simulated notifications.

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser/dashboard.py
```

## Optional Ollama

With Ollama installed, start `ollama serve` if needed and run
`ollama pull llama3.2:3b` in a second terminal. To use another installed
model, set OLLAMA_MODEL to its exact name including tag before starting
FastAPI. The server contacts 127.0.0.1:11434 on the same machine.
The chat sends journey text to the local model for structured extraction.
Do not enter credentials or payment information. Local rules remain available
if the model is absent, times out or returns invalid data.

## API and layout

| Method and path | Purpose |
| --- | --- |
| GET /health | API liveness |
| GET /api/status | Ollama model presence and IST clock |
| POST /api/chat | Extract a draft from a JSON message field |
| GET /api/countdown | Opening time for start (YYYY-MM-DD) and travel_class |
| GET /api/journey | Most recently saved journey or null |
| POST /api/journey | Validate and save preferences |
| GET /api/catalog | Mock stations and train schedules |
| GET /api/journeys | Stored journeys with opening times |
| DELETE /api/journeys/{key} | Remove a saved journey |

app/main.py registers routes and static assets. app/api/planner.py handles
HTTP and SQLite. app/agent.py extracts preferences and app/journey.py
defines validation and scheduling. app/static contains the dashboard,
original train artwork and Lucide icons with their license. tests covers
health, scheduling, parsing, simulated Ollama responses, storage and HTTP.
