#!/usr/bin/env bash
# Offline test environment: creates config.php (test mode), fills demo data and starts PHP's built-in server.
#   bash seamwise-portal/dev/start.sh        then open http://localhost:8000
set -e
cd "$(dirname "$0")/.."
[ -f config.php ] || cp config.sample.php config.php
php dev/seed.php
echo "Portal running at http://localhost:8000  (Ctrl+C to stop)"
php -S localhost:8000
