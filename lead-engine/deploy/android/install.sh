#!/data/data/com.termux/files/usr/bin/bash
# Seamwise Lead Engine: one-time setup on an Android tablet, inside the Termux app.
# Run:  bash ~/FLY_API_TOKEN/lead-engine/deploy/android/install.sh
# Safe to run again: it skips what is already done.
set -e
APP="$(cd "$(dirname "$0")/../.." && pwd)"
DIR="$APP/deploy/android"
SETTINGS="$HOME/seamwise-settings.env"
VENV="$HOME/seamwise-venv"
DATA="$HOME/seamwise-data"
say() { printf '\n\033[1;34m== %s ==\033[0m\n' "$1"; }

if [ -z "$PREFIX" ] || [ ! -d /data/data/com.termux ]; then
  echo "This installer is for the Termux app on Android."; exit 1
fi

say "1/6 Allow access to the tab's storage (for backups and moving your leads)"
if [ ! -d "$HOME/storage/shared" ]; then
  echo "Tap ALLOW when Android asks."
  termux-setup-storage || true
  sleep 5
fi

say "2/6 Installing Python and tools (10-20 minutes the first time; keep the tab plugged in)"
yes | pkg upgrade -y >/dev/null 2>&1 || true
# cmake and ninja: the password library builds with CMake; without the ready-made one pip tries
# to compile CMake itself, which fails on Android.
pkg install -y python python-cryptography rust clang make cmake ninja libffi openssl binutils termux-api git procps

say "3/6 Installing the Lead Engine's parts (can take another 15-30 minutes; it's quiet while it builds)"
[ -d "$VENV" ] || python -m venv --system-site-packages "$VENV"
export ANDROID_API_LEVEL="$(getprop ro.build.version.sdk)"  # needed to build the web framework's Rust part
REQ="$(mktemp)"
grep -v -e '^cryptography' -e '^uvicorn' "$APP/requirements.txt" > "$REQ"
echo 'uvicorn==0.32.*' >> "$REQ"  # plain uvicorn: the "standard" extras don't build on Android
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -r "$REQ"
rm -f "$REQ"
"$VENV/bin/python" -c "import fastapi, argon2, cryptography, uvicorn; print('All parts installed.')"

say "4/6 Your settings"
mkdir -p "$DATA"
if [ ! -f "$SETTINGS" ]; then
  sed "s|__HOME__|$HOME|g" "$DIR/settings.example.env" > "$SETTINGS"
  chmod 600 "$SETTINGS"
  echo "The settings file opens next. Fill in BACKUP_PASSPHRASE (a long sentence only you know)"
  echo "and your name under OUTREACH_SENDER_NAME. Save with Ctrl+O then Enter, close with Ctrl+X."
  read -r -p "Press Enter to open it... " _
  pkg install -y nano >/dev/null 2>&1 || true
  nano "$SETTINGS"
fi
export LEAD_SETTINGS_FILE="$SETTINGS"

say "5/6 Your leads and login"
if [ ! -f "$DATA/leads.db" ] && [ -f "$HOME/storage/downloads/leads.db" ]; then
  read -r -p "Found leads.db in Downloads (from Cloud Shell). Bring those leads and your login over? [Y/n] " a
  if [ "${a:-Y}" != "n" ] && [ "${a:-Y}" != "N" ]; then
    cp "$HOME/storage/downloads/leads.db" "$DATA/leads.db"
    echo "Leads copied. Log in with the same username, password and phone codes as before."
  fi
fi
cd "$APP"
USERS="$("$VENV/bin/python" -c "
from leadengine import db
c = db.connect(); db.init(c)
print(c.execute('SELECT COUNT(*) FROM users').fetchone()[0])")"
if [ "$USERS" = "0" ]; then
  echo "Create your dashboard login. The password stays invisible while you type: paste it from your password manager."
  "$VENV/bin/python" -m leadengine.cli create-user
else
  echo "Your login is already set up."
fi

say "6/6 Starting the engine, now and whenever the tab switches on"
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/seamwise-leads" <<BOOT
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
exec bash "$DIR/run.sh"
BOOT
chmod +x "$HOME/.termux/boot/seamwise-leads" "$DIR"/*.sh
bash "$DIR/restart.sh" >/dev/null
sleep 8
if pgrep -f leadengine.desktop >/dev/null; then
  echo "The Lead Engine is running."
else
  echo "It didn't start. Send a screenshot of:  tail -30 $DATA/console.log"
fi
cat <<DONE

All done. Next:
 1. Open Chrome and go to  http://localhost:8000  then log in.
 2. Chrome menu (three dots) > Add to home screen > Install. That's your Seamwise Leads app.
 3. So Android doesn't stop it: Settings > Apps > Termux > Battery > allow background activity
    (on Honor: App launch > Termux > Manage manually, all three switches on).
 4. To start it when the tab switches on, install "Termux:Boot" from F-Droid and open it once.
DONE
