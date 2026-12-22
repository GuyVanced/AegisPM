# Human Gate HG-005 — Production Host Provisioning & First Deploy Pre-Flight Pack

## 1. Cross-Platform Deployment Parity (`HG-002` Override)
Both **Ubuntu/Linux** (`.sh`) and **Windows Docker Engine/Desktop + Compose v2** (`.ps1`) production hosts are fully supported:
- **Deploy:** `./scripts/deploy.sh --first-run` (Linux) | `pwsh -File .\scripts\deploy.ps1 -FirstRun` (Windows)
- **Verify Only:** `./scripts/deploy.sh --verify-only` | `pwsh -File .\scripts\deploy.ps1 -VerifyOnly`
- **Backup:** `./scripts/backup.sh --label nightly` | `pwsh -File .\scripts\backup.ps1 -Label nightly`
- **Restore Drill:** `./scripts/restore-verify.sh` | `pwsh -File .\scripts\restore-verify.ps1`
- **Rollback:** `./scripts/rollback.sh --to-previous` | `pwsh -File .\scripts\rollback.ps1 -ToPrevious`
- **Scheduled Automation:** `sudo ./scripts/install-host-timers.sh` (systemd) | `pwsh -File .\scripts\install-host-tasks.ps1` (Windows Scheduled Tasks)

## 2. Offline `age` Backup Key Setup
Generate an `age` keypair on an admin workstation (`age-keygen -o aegis-backup.key`):
- Store the **private key** offline in the company password vault (NEVER commit or leave on the server).
- Set `BACKUP_AGE_PUBLIC_KEY=age1...` in `.env.prod` on the production host.

## 3. LAN Root CA Trust Distribution (`infra/certs/aegis-root-ca.crt`)
- **Windows:** `certutil -addstore -f "Root" infra\certs\aegis-root-ca.crt`
- **macOS:** `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain infra/certs/aegis-root-ca.crt`
- **Ubuntu/Debian:** `sudo cp infra/certs/aegis-root-ca.crt /usr/local/share/ca-certificates/aegispm-root-ca.crt && sudo update-ca-certificates`

## 4. Minimum Human Action to Sign `HG-005`
1. Supply `PROD_HOST` (LAN IP / internal DNS e.g. `pm.office.local`) and SSH deploy access (or copy repo/release bundle to the host and run `deploy.sh --first-run` / `deploy.ps1 -FirstRun`).
2. Store the `age` private decryption key offline in the company password vault.
3. Distribute `aegis-root-ca.crt` to pilot workstations (or supply an IT-signed internal cert).
4. Reply `"Approve HG-005 prod deploy"`.
