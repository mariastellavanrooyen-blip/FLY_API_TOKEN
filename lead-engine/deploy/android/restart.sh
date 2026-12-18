#!/data/data/com.termux/files/usr/bin/bash
# Stops the Seamwise Lead Engine and starts it again (after changing settings or updating).
DIR="$(cd "$(dirname "$0")" && pwd)"
bash "$DIR/stop.sh" >/dev/null
nohup bash "$DIR/run.sh" >/dev/null 2>&1 &
echo "Restarted. Open http://localhost:8000 in Chrome (or tap your Seamwise Leads icon)."
