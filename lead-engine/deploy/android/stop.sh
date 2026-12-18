#!/data/data/com.termux/files/usr/bin/bash
# Stops the Seamwise Lead Engine until you run restart.sh or restart the tab.
pkill -f "deploy/android/run.sh" 2>/dev/null
pkill -f "leadengine.desktop" 2>/dev/null
# It finishes the firm it is working on first: wait up to a minute, then make sure.
for _ in $(seq 60); do
  pgrep -f "leadengine.desktop" >/dev/null 2>&1 || break
  sleep 1
done
pkill -9 -f "leadengine.desktop" 2>/dev/null
command -v termux-wake-unlock >/dev/null && termux-wake-unlock
echo "Stopped."
