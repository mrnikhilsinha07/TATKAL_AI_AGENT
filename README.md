# TATKAL AI AGENT

Phase 2 is a single-user journey planner with a responsive FastAPI dashboard.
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
Keep access private. There is one shared preference record per database
and no app-level login.

## Plan a journey

Try "New Delhi to Mumbai Central tomorrow in 3A for 2 passengers".
Local rules handle common English routes, weekdays, today, tomorrow,
day after tomorrow, named dates, DD/MM/YYYY and YYYY-MM-DD. The initial
draft defaults to two days ahead, 3A and one passenger. Chat updates form
fields. Review every field before selecting Save journey. The latest saved
preferences replace the previous record in journey.db (override with TATKAL_DB).
Expired journeys are not restored. Activity and chat history last until reload.

Opening time is one calendar day before departure from the train's originating
station in Asia/Kolkata. The default assumes same-day boarding. Expand the
earlier start option for overnight trains. 3A, 2A and CC use 10 AM IST,
SL uses 11 AM IST, and 1A has no Tatkal opening. A passed opening time says
nothing about remaining seats. The form accepts 1–4 passengers.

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
| GET /api/journey | Last saved preferences or null |
| POST /api/journey | Validate and replace preferences |

app/main.py registers routes and static assets. app/api/planner.py handles
HTTP and SQLite. app/agent.py extracts preferences and app/journey.py
defines validation and scheduling. app/static contains the dashboard,
original train artwork and Lucide icons with their license. tests covers
health, scheduling, parsing, simulated Ollama responses, storage and HTTP.
