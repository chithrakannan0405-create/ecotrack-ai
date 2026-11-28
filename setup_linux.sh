#!/usr/bin/env bash
set -euo pipefail

# EcoTrack AI - Linux Setup Script (Ubuntu / Debian)
echo "=== EcoTrack AI Linux Installation ==="

if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y python3 python3-venv python3-pip mysql-server libmysqlclient-dev
fi

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
  sed -i "s|change-this-to-a-long-random-secret-key|$SECRET|" .env
  echo "Created .env from .env.example. Update MYSQL_PASSWORD before starting."
fi

echo "Next steps:"
echo "  1. Create MySQL database & user (see README.md)."
echo "  2. Run: mysql -u ecotrack_user -p ecotrack_db < database/schema.sql"
echo "  3. Seed sample data: mysql -u ecotrack_user -p ecotrack_db < database/seed.sql"
echo "  4. Start server: source .venv/bin/activate && gunicorn -w 4 -b 0.0.0.0:5000 run:app"
