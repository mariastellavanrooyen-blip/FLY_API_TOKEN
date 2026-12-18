#!/usr/bin/env bash
# One-time (and re-runnable) install on a fresh Google Cloud e2-micro running Debian 12.
# Run from the lead-engine folder:  sudo bash deploy/setup.sh leads.seamwise.co.za
set -euo pipefail
DOMAIN="${1:?Usage: sudo bash deploy/setup.sh your.domain}"
APP=/opt/seamwise-leads
DATA=/var/lib/seamwise-leads
ENVF=/etc/seamwise-leads.env

echo "== Packages"
apt-get update -q
apt-get install -y -q python3-venv python3-pip caddy rclone rsync sqlite3 unattended-upgrades
dpkg-reconfigure -f noninteractive unattended-upgrades   # automatic security updates

echo "== Swap (the free server has 1 GB of memory)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi

echo "== App user and folders"
id seamwise &>/dev/null || useradd --system --home "$DATA" --shell /usr/sbin/nologin seamwise
mkdir -p "$APP" "$DATA"
rsync -a --delete --exclude data --exclude venv --exclude tests ./ "$APP/"
chown -R root:root "$APP"
chown -R seamwise:seamwise "$DATA" && chmod 700 "$DATA"

echo "== Python environment"
[ -d "$APP/venv" ] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --upgrade pip
"$APP/venv/bin/pip" install -q -r "$APP/requirements.txt"

echo "== Settings file"
if [ ! -f "$ENVF" ]; then
  cp .env.example "$ENVF"
  echo ">> Edit $ENVF now: add your Google key and a backup passphrase."
fi
chown root:seamwise "$ENVF" && chmod 640 "$ENVF"

echo "== Services"
cp deploy/seamwise-*.service deploy/seamwise-*.timer /etc/systemd/system/
sed "s/leads.seamwise.co.za/$DOMAIN/" deploy/Caddyfile > /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable --now seamwise-api seamwise-worker seamwise-backup.timer seamwise-digest.timer
systemctl restart seamwise-api seamwise-worker caddy

echo
echo "Done. Next:"
echo "  1. sudo nano $ENVF            (Google key, backup passphrase), then"
echo "     sudo systemctl restart seamwise-api seamwise-worker"
echo "  2. Create your login:"
echo "     sudo -u seamwise bash -c 'set -a; . $ENVF; cd $APP && venv/bin/python -m leadengine.cli create-user'"
echo "  3. Open https://$DOMAIN"
