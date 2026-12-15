# Install TATKAL AI AGENT 1.0.0

## Windows

1. Install [64-bit Python 3.12](https://www.python.org/downloads/windows/) with pip and the Python launcher. Check that `py -3.12 -V` works in Command Prompt.
2. Download **TATKAL_AI_AGENT_v1.0.0.zip** from the project's GitHub release. Use **Extract All** into a writable private folder. Avoid a shared or synchronized drive. Keep all extracted files together.
3. Double-click **Setup-Tatkal.bat**. It checks Python, creates a private .venv, installs missing packages and Chromium, checks for local Ollama models, then starts the server. Internet access is needed for downloads. No administrator account, ChatGPT login or OpenAI key is required.
4. Keep the console open. The default browser should open [the dashboard](http://127.0.0.1:3000/). Finish the three setup screens. Choose **Local rules** for offline use.
5. Next time double-click **Start-Tatkal.bat**. When finished, use **Stop-Tatkal.bat** from the same folder or Ctrl+C in the original console. Closing a tab alone leaves the server running.

## Linux and macOS

Install Python 3.12 with venv support. In the extracted directory run `python3 start_local.py`. Stop with `python3 start_local.py --stop` or Ctrl+C. Pass `--check` to prepare dependencies only or `--no-browser` to skip opening the browser. For a manual launch see README.md. Stop commands apply to launcher sessions only.

## Optional local model

Install [Ollama](https://ollama.com/download), open the application or run `ollama serve`, then in a separate terminal run `ollama pull llama3.2:3b` and `ollama list`. Open **System setup**, continue to the assistant screen and refresh models. Select your installed model and finish. Instructions and structured context go to the local service. Local rules remain available without a model.

## Upgrading or moving

Stop the previous instance. Make a private backup of journey.db and any corresponding journey.db.key file. Extract 1.0.0 into a new folder. To keep the old schedule, copy the database and its matching key into that folder before first launch. Legacy plaintext journeys migrate on first planner access. Keep the untouched backup for rollback. Never run earlier software against migrated records. Do not copy .venv. Keep the same browser profile and 127.0.0.1 address for the separate passenger vault. A database backup does not contain that vault.

Read [the user guide](USER_GUIDE.md) and [troubleshooting](TROUBLESHOOTING.md). Native Windows execution still requires verification.
