#!/usr/bin/env bash
# Install systemd timers for nightly encrypted backup (02:00) & monthly restore-verify drill (Ubuntu/Linux).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="/etc/systemd/system"

cat <<EOF > "${UNIT_DIR}/aegispm-backup.service"
[Unit]
Description=AegisPM Nightly Encrypted Backup
After=docker.service

[Service]
Type=oneshot
WorkingDirectory=${REPO_ROOT}
ExecStart=${REPO_ROOT}/scripts/backup.sh --label nightly
EOF

cat <<EOF > "${UNIT_DIR}/aegispm-backup.timer"
[Unit]
Description=Run AegisPM Nightly Encrypted Backup at 02:00

[Timer]
OnCalendar=*-*-* 02:00:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

cat <<EOF > "${UNIT_DIR}/aegispm-restore-verify.service"
[Unit]
Description=AegisPM Monthly Ephemeral Restore Verification Drill
After=docker.service

[Service]
Type=oneshot
WorkingDirectory=${REPO_ROOT}
ExecStart=${REPO_ROOT}/scripts/restore-verify.sh
EOF

cat <<EOF > "${UNIT_DIR}/aegispm-restore-verify.timer"
[Unit]
Description=Run AegisPM Restore Verification Drill on the 1st of each month at 03:30

[Timer]
OnCalendar=*-*-01 03:30:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now aegispm-backup.timer aegispm-restore-verify.timer
echo "HOST_TIMERS_INSTALLED=OK"
