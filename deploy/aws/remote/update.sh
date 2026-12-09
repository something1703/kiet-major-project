#!/bin/bash
# Runs on the instance (deploy.sh release, through SSM): fetches the release files, backs up, pulls the images, creates
# the database and its roles on the first run, migrates, and starts everything. Safe to run again.
set -euo pipefail
cd /opt/kpp
# shellcheck source=/dev/null
source /opt/kpp/bootstrap.env   # OPS_BUCKET, ECR_REPOSITORY, AWS_REGION (written at first boot)
export AWS_REGION

# First boot installs Docker and Compose; wait for it (up to 10 minutes).
for _ in $(seq 120); do docker compose version >/dev/null 2>&1 && break; sleep 5; done
docker compose version >/dev/null

umask 077
mkdir -p caddy
aws s3 cp --quiet "s3://$OPS_BUCKET/release/compose.yml" compose.yml
aws s3 cp --quiet "s3://$OPS_BUCKET/release/Caddyfile" caddy/Caddyfile
aws s3 cp --quiet "s3://$OPS_BUCKET/release/backup.sh" backup.sh
aws s3 cp --quiet "s3://$OPS_BUCKET/release/server.env" .env
aws s3 cp --quiet "s3://$OPS_BUCKET/release/compose.env" compose.env
chmod 644 caddy/Caddyfile
dc() { docker compose --env-file compose.env "$@"; }
set -a
# shellcheck source=/dev/null
source compose.env
set +a

aws ecr get-login-password | docker login --username AWS --password-stdin "${ECR_REPOSITORY%%/*}" >/dev/null
dc pull --quiet

# A dump before anything changes, when there is a database to dump.
if [ -n "$(dc ps -q db 2>/dev/null)" ]; then bash /opt/kpp/backup.sh pre-release; fi

dc up -d --wait db
psql() { dc exec -T db psql -v ON_ERROR_STOP=1 -U postgres "$@"; }
# Roles as on the lab server (architecture §5): kpp_owner owns the schema, the API connects as kpp_app.
psql -d postgres <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'kpp_owner') THEN CREATE ROLE kpp_owner LOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'kpp_app') THEN CREATE ROLE kpp_app LOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'kpp_console_ro') THEN CREATE ROLE kpp_console_ro NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'kpp_console_rw') THEN CREATE ROLE kpp_console_rw NOLOGIN; END IF;
END \$\$;
ALTER ROLE kpp_owner PASSWORD '$DB_OWNER_PASSWORD';
ALTER ROLE kpp_app PASSWORD '$DB_APP_PASSWORD';
SQL
if [ "$(psql -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = 'kpp'")" != 1 ]; then
  psql -d postgres -c "CREATE DATABASE kpp OWNER kpp_owner"
  psql -d kpp -c "ALTER SCHEMA public OWNER TO kpp_owner; REVOKE CREATE ON SCHEMA public FROM PUBLIC;"
fi

dc run --rm --no-deps -T api alembic upgrade head
dc up -d --remove-orphans --wait api
dc up -d --remove-orphans

# Database dumps to S3 every 15 minutes (kept 30 days by the bucket's lifecycle rule), on top of daily disk snapshots.
cat > /etc/systemd/system/kpp-backup.service <<UNIT
[Unit]
Description=KIET Projects database dump to S3
[Service]
Type=oneshot
ExecStart=/bin/bash /opt/kpp/backup.sh
UNIT
cat > /etc/systemd/system/kpp-backup.timer <<UNIT
[Unit]
Description=KIET Projects database dump every 15 minutes
[Timer]
OnCalendar=*:0/15
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now kpp-backup.timer >/dev/null 2>&1
docker image prune -f >/dev/null
dc ps --format 'table {{.Service}}\t{{.Status}}'
