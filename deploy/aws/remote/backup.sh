#!/bin/bash
# A compressed dump of the portal's database to s3://<ops bucket>/backups/ (deploy.sh backup; the timer every 15 minutes).
set -euo pipefail
cd /opt/kpp
# shellcheck source=/dev/null
source /opt/kpp/bootstrap.env
export AWS_REGION
label="${1:-scheduled}"
name="kpp-$(date -u +%Y%m%dT%H%M%SZ)-$label.dump"
docker compose --env-file compose.env exec -T db pg_dump -U postgres -d kpp -Fc > "/tmp/$name"
aws s3 cp --quiet --sse AES256 "/tmp/$name" "s3://$OPS_BUCKET/backups/$name"
rm -f "/tmp/$name"
echo "Backed up to s3://$OPS_BUCKET/backups/$name"
