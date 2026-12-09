#!/bin/bash
# First-time setup of the KIET lab server (deployment.md §3). Ubuntu Server 24.04 LTS, as root, from a checkout of this
# repository. Safe to run again: every step checks first.
#
#   sudo ./deploy/bootstrap.sh --lan-cidr 10.10.0.0/16 [--admin kppadmin] [--tunnel-token <token>]
#
# What it does (each step prints what it did):
#   1. timezone, time sync, disk-health monitoring, security updates without automatic reboots (kpp reboots in its window)
#   2. firewall: nothing inbound except SSH from the LAN; SSH by key only
#   3. Docker Engine and Compose from Docker's own repository, held at that version, logs capped
#   4. restic, rclone, jq, curl; NUT when a UPS is on USB (answer L1)
#   5. /opt/kpp (the kpp command, secrets, state) and /srv/kpp, /srv/backups
#   6. both channels' secrets (random passwords), the restic password, the systemd timers
#   7. cloudflared, when --tunnel-token is given (Cloudflare dashboard → Zero Trust → Tunnels; answer I1)
# What it leaves to a person, printed at the end: filling in the secrets files, `kpp login-registry`, the off-site store,
# the first releases and the first super admin.
set -Eeuo pipefail

LAN_CIDR="" ADMIN="kppadmin" TUNNEL_TOKEN=""
while [ $# -gt 0 ]; do
  case "$1" in
    --lan-cidr) LAN_CIDR="$2"; shift 2 ;;
    --admin) ADMIN="$2"; shift 2 ;;
    --tunnel-token) TUNNEL_TOKEN="$2"; shift 2 ;;
    *) echo "Unknown option $1" >&2; exit 2 ;;
  esac
done
[ "$(id -u)" = 0 ] || { echo "Run as root (sudo)." >&2; exit 1; }
[ -n "$LAN_CIDR" ] || { echo "Give the LAN range SSH is allowed from: --lan-cidr 10.10.0.0/16" >&2; exit 2; }
# shellcheck source=/dev/null
. /etc/os-release
if ! { [ "$ID" = ubuntu ] && [ "${VERSION_ID%%.*}" -ge 24 ]; }; then echo "This is written for Ubuntu 24.04 or later." >&2; exit 1; fi
REPO="$(cd "$(dirname "$0")/.." && pwd)"
step() { printf '\n== %s\n' "$*"; }

step "1. Time, disks, security updates"
timedatectl set-timezone Asia/Kolkata
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -yq chrony smartmontools unattended-upgrades ufw ca-certificates curl gnupg jq restic rclone openssl
systemctl enable --now chrony smartmontools >/dev/null
cat > /etc/apt/apt.conf.d/52kpp-unattended <<'EOF'
// Security updates install nightly; the reboot they may need happens in kpp's window (Sunday 03:30, not while frozen
// or while marks are being entered), never on its own.
Unattended-Upgrade::Automatic-Reboot "false";
EOF

step "2. Firewall and SSH"
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow from "$LAN_CIDR" to any port 22 proto tcp >/dev/null
ufw --force enable >/dev/null
mkdir -p /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/kpp.conf <<EOF
PasswordAuthentication no
PermitRootLogin no
AllowUsers $ADMIN
EOF
if id "$ADMIN" >/dev/null 2>&1 && [ -s "/home/$ADMIN/.ssh/authorized_keys" ]; then
  systemctl reload ssh || systemctl reload sshd || true
else
  echo "WARNING: $ADMIN has no SSH key yet. Add one to /home/$ADMIN/.ssh/authorized_keys BEFORE closing this session,"
  echo "         then run: systemctl reload ssh"
fi

step "3. Docker"
if ! command -v docker >/dev/null; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -q
  DEBIAN_FRONTEND=noninteractive apt-get install -yq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
# Upgrades of Docker are planned releases (deployment §9).
apt-mark hold docker-ce docker-ce-cli containerd.io docker-compose-plugin >/dev/null
cat > /etc/docker/daemon.json <<'EOF'
{ "log-driver": "json-file", "log-opts": { "max-size": "20m", "max-file": "5" }, "live-restore": true }
EOF
systemctl restart docker
# Docker publishes ports around ufw: every port in deploy/compose.yml is bound to 127.0.0.1 for that reason (§3.1).

step "4. UPS"
if lsusb 2>/dev/null | grep -qiE "ups|american power|cyber power|eaton"; then
  DEBIAN_FRONTEND=noninteractive apt-get install -yq nut
  echo "A UPS is on USB: configure /etc/nut/ups.conf so the server shuts down cleanly on low battery (deployment §10)."
else
  echo "No UPS found on USB. Ask the lab (question L1) and set the BIOS to power on after a power cut."
fi

step "5. Folders"
install -d -m 755 /opt/kpp/bin /opt/kpp/releases /opt/kpp/state /srv/kpp /srv/backups/dumps
install -d -m 700 /opt/kpp/secrets
install -m 755 "$REPO/deploy/bin/kpp" /opt/kpp/bin/kpp
ln -sf /opt/kpp/bin/kpp /usr/local/bin/kpp
[ -f /opt/kpp/kpp.conf ] || cat > /opt/kpp/kpp.conf <<'EOF'
# KIET Projects server settings (read by kpp). Secrets do not belong here: they are in /opt/kpp/secrets.
REGISTRY=ghcr.io/kiet/kiet-project-portal
# restic repository for the off-site copy (answer I8), e.g. rclone:kiet-drive:kpp-backups or s3:s3.amazonaws.com/bucket
OFFSITE_REPOSITORY=
# Heartbeat pinged after every backup (healthchecks.io or similar); a missed ping alerts.
HEALTHCHECK_BACKUP_URL=
# Optional alerts by Telegram, besides email.
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
EOF
chmod 600 /opt/kpp/kpp.conf

step "6. Channels, backup key, timers"
kpp init-channel staging
kpp init-channel prod
if [ ! -f /opt/kpp/secrets/restic-password ]; then
  (umask 077; openssl rand -base64 48 > /opt/kpp/secrets/restic-password)
  echo "Created the backup encryption key /opt/kpp/secrets/restic-password: copy it into KIET's password manager NOW."
  echo "Without it no backup can ever be restored."
fi
install -m 644 "$REPO"/deploy/systemd/*.service "$REPO"/deploy/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
for timer in kpp-updater kpp-backup kpp-backup-hourly kpp-alerts kpp-restore-drill kpp-reboot-window; do
  systemctl enable "$timer.timer" >/dev/null
done
echo "Timers enabled; they start working once the first releases are installed."

step "7. Cloudflare Tunnel"
if [ -n "$TUNNEL_TOKEN" ]; then
  if ! command -v cloudflared >/dev/null; then
    install -d -m 0755 /usr/share/keyrings
    curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg
    echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main" > /etc/apt/sources.list.d/cloudflared.list
    apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -yq cloudflared
  fi
  systemctl is-active --quiet cloudflared || cloudflared service install "$TUNNEL_TOKEN"
  echo "Tunnel installed. In the Cloudflare dashboard map: projects → http://localhost:8080, projects-staging → :8081, projects-ssh → ssh://localhost:22."
else
  echo "No --tunnel-token given: run this again with one once ITSS answers I1 (deployment §3.4)."
fi

cat <<EOF

Done. Next, by hand (deployment §3.5):
  1. Fill in /opt/kpp/secrets/prod.env and staging.env: GOOGLE_CLIENT_IDS, SMTP_*, LOG_ANCHOR_EMAIL, ALERT_EMAILS.
  2. kpp login-registry --user <bot account> --expires YYYY-MM-DD < token-file     (read:packages only, §5.2)
  3. Set OFFSITE_REPOSITORY in /opt/kpp/kpp.conf (and rclone config if it is a Google Drive), then: restic -r ... init
  4. kpp update --channel staging --first-run   and   kpp update --channel prod --first-run
  5. kpp admin add --email <first super admin>@kiet.edu --role super_admin --name "..."
  6. kpp backup --nightly && kpp restore-drill        (installation is done only when the drill passes)
  7. Copy /opt/kpp/secrets/* into KIET's password manager.
EOF
