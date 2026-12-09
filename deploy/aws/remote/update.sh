#!/bin/bash
# Runs on the instance (deploy.sh release, through SSM): fetches the release files, backs up, pulls the images, creates
# the database and its roles on the first run, migrates, and starts everything. Safe to run again.
#
#   bash update.sh            release what the settings in the ops bucket name (deploy.sh release)
#   bash update.sh VERSION    the same settings, but the images api-VERSION and web-VERSION (deploy-aws.yml, GitHub)
#
# Never while the scoring freeze is on. If the new release does not migrate or start, the one before is started again
# (migrations only add, so the earlier code runs on the newer schema).
set -euo pipefail
cd /opt/kpp
VERSION="${1:-}"
if [ -n "$VERSION" ] && ! [[ "$VERSION" =~ ^[A-Za-z0-9._-]{1,64}$ ]]; then
  echo "Not a release version: $VERSION" >&2
  exit 2
fi
# shellcheck source=/dev/null
source /opt/kpp/bootstrap.env   # OPS_BUCKET, ECR_REPOSITORY, AWS_REGION (written at first boot)
export AWS_REGION

# First boot installs Docker and Compose; wait for it (up to 10 minutes).
for _ in $(seq 120); do docker compose version >/dev/null 2>&1 && break; sleep 5; done
docker compose version >/dev/null

dc() { docker compose --env-file compose.env "$@"; }

# No release while the scoring freeze is on (CLAUDE.md); on the first run there is no API to ask.
if [ -f compose.env ] && [ -n "$(dc ps -q api 2>/dev/null)" ]; then
  frozen=0
  dc exec -T api python -m app.cli freeze status || frozen=$?
  if [ "$frozen" = 3 ]; then
    echo "The scoring freeze is on, so nothing was released. Turn it off when marking is done, then release again." >&2
    exit 3
  fi
fi

umask 077
mkdir -p caddy
# What runs now, to go back to if the new release does not start.
for f in .env compose.env compose.yml; do if [ -f "$f" ]; then cp -p "$f" "$f.previous"; fi; done
aws s3 cp --quiet "s3://$OPS_BUCKET/release/compose.yml" compose.yml
aws s3 cp --quiet "s3://$OPS_BUCKET/release/Caddyfile" caddy/Caddyfile
aws s3 cp --quiet "s3://$OPS_BUCKET/release/backup.sh" backup.sh
aws s3 cp --quiet "s3://$OPS_BUCKET/release/server.env" .env
aws s3 cp --quiet "s3://$OPS_BUCKET/release/compose.env" compose.env
chmod 644 caddy/Caddyfile
if [ -n "$VERSION" ]; then
  sed -i -E "s#^API_IMAGE=.*#API_IMAGE=$ECR_REPOSITORY:api-$VERSION#; s#^WEB_IMAGE=.*#WEB_IMAGE=$ECR_REPOSITORY:web-$VERSION#" compose.env
  sed -i -E "s#^APP_VERSION=.*#APP_VERSION=$VERSION#" .env
fi

rollback() {
  echo "The new release did not start; starting the one that ran before." >&2
  for f in .env compose.env compose.yml; do if [ -f "$f.previous" ]; then cp -p "$f.previous" "$f"; fi; done
  dc up -d --remove-orphans --wait || true
  dc ps --format 'table {{.Service}}\t{{.Status}}' >&2 || true
}

set -a
# shellcheck source=/dev/null
source compose.env
set +a

aws ecr get-login-password | docker login --username AWS --password-stdin "${ECR_REPOSITORY%%/*}" >/dev/null
if ! dc pull --quiet; then
  echo "The new images could not be pulled; nothing was changed." >&2
  for f in .env compose.env compose.yml; do if [ -f "$f.previous" ]; then cp -p "$f.previous" "$f"; fi; done
  exit 1
fi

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

if ! { dc run --rm --no-deps -T api alembic upgrade head && dc up -d --remove-orphans --wait --wait-timeout 180 api && dc up -d --remove-orphans --wait --wait-timeout 180; }; then
  rollback
  exit 1
fi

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
