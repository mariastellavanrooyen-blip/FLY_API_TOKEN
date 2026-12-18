#!/data/data/com.termux/files/usr/bin/bash
# Keeps the Seamwise Lead Engine running on the tab: restarts it if it ever stops.
# Started by install.sh, by Termux:Boot when the tab switches on, and by restart.sh.
APP="$(cd "$(dirname "$0")/../.." && pwd)"
export LEAD_SETTINGS_FILE="$HOME/seamwise-settings.env"
if pgrep -f "leadengine.desktop" >/dev/null 2>&1; then
  exit 0  # already running
fi
command -v termux-wake-lock >/dev/null && termux-wake-lock  # keep searching while the screen is off
mkdir -p "$HOME/seamwise-data"
cd "$APP" || exit 1
while true; do
  "$HOME/seamwise-venv/bin/python" -m leadengine.desktop >>"$HOME/seamwise-data/console.log" 2>&1
  sleep 30
done
