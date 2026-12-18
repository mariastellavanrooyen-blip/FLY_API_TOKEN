#!/data/data/com.termux/files/usr/bin/bash
# One command for "the app won't load" or "I can't log in":
#   bash ~/FLY_API_TOKEN/lead-engine/deploy/android/fix.sh
# Restarts the engine, waits for the dashboard, clears login lockouts and shows your username.
DIR="$(cd "$(dirname "$0")" && pwd)"
APP="$(cd "$DIR/../.." && pwd)"
export LEAD_SETTINGS_FILE="$HOME/seamwise-settings.env"
PY="$HOME/seamwise-venv/bin/python"
say() { printf '\n\033[1;34m== %s ==\033[0m\n' "$1"; }

say "Checking the engine's parts"
# After a git pull, new parts (like the Excel export) may be needed. Already-installed parts are skipped.
REQ="$(mktemp)"
grep -v -e '^cryptography' -e '^uvicorn' "$APP/requirements.txt" > "$REQ"
if "$HOME/seamwise-venv/bin/pip" install -q -r "$REQ" >/dev/null 2>&1; then echo "All parts installed."
else echo "Couldn't check the parts (no internet?). Carrying on."; fi
rm -f "$REQ"

say "Restarting the engine"
bash "$DIR/restart.sh" >/dev/null
up=""
for _ in $(seq 45); do
  if curl -s -o /dev/null --max-time 2 http://127.0.0.1:8000/; then up=1; break; fi
  sleep 1
done
if [ -n "$up" ]; then
  echo "The dashboard is running: open the Seamwise Leads app and reload."
else
  echo "The dashboard did NOT start. Send Claude a screenshot of the lines below:"
  tail -20 "$HOME/seamwise-data/console.log" 2>/dev/null
  tail -10 "$HOME/seamwise-data/engine.log" 2>/dev/null
  exit 1
fi

say "Your login"
cd "$APP" && "$PY" -m leadengine.cli unlock

say "What the engine is doing"
"$PY" -m leadengine.cli status
command -v termux-wake-lock >/dev/null && termux-wake-lock
echo
echo "If the app still won't load: Settings > Battery > App launch > Termux > Manage manually (all on),"
echo "and keep the tablet charging. A flat or nearly flat battery stops the engine."
