# Runbook

Procedures for the people who run the lab server. Written from what was actually done (Phase 1 step 10.6): each page
below is filled in during the first real installation, then followed once by someone who did not write it.

| Page | Status |
|---|---|
| install.md: a fresh Ubuntu 24.04 server to a running portal | to write during the installation; the steps are in `deploy/bootstrap.sh` and deployment.md §3 |
| update.md: how releases reach staging and production | to write; see deployment.md §5 and `kpp help` |
| rollback.md: `kpp rollback`, held releases | to write; see deployment.md §5.4 |
| freeze.md: scoring days | to write; `kpp freeze on --reason "..."` |
| backup-restore.md: backups, `kpp restore-drill`, restoring one table | to write; deployment.md §6 and §10 |
| rebuild.md: the machine is gone | to write after the DR rehearsal (Phase 5 step 7) |

Until then, the source of truth is `kpp help` on the server and docs/plan/deployment.md.
