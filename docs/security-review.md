# Security review (Phase 5 step 5)

Based on OWASP ASVS level 2. Each row says what the portal does, the test or file that proves it, and what is still
open. This file is updated in the same change as any fix it lists. Last reviewed: 6 December 2026, before release 1.0.

**Status words:** *done* (in place and tested), *partly* (in place, with a gap named), *open* (not done yet), *KIET*
(needs a decision or action from KIET, not code).

## Authentication and sessions
| Check | Status | How |
|---|---|---|
| Only KIET Google accounts | done | Google ID token verified, `hd` claim must be `kiet.edu` and the address must end in it (`app/auth.py`); tests in `test_auth.py` |
| Session expiry | done | Students 30 days, staff 8 hours, refreshed on use (`config.py`); developer console 1 hour with its own audience (`routers/console.py`) |
| Logout and revocation | done | **Fixed in this review:** sign-out only logged the event, so a copied token kept working for up to 30 days. Sign-out now raises `session_version`, ending every session of that person on every device (`test_auth.py`). A revoked role or a deactivated person stops working on the next request, since roles and status are read per request |
| Brute force on sign-in | done | `limits.hit` on the sign-in endpoint |
| Developer console access | done | `DEVELOPER_EMAILS` in config (never the database) **and** a KIET sign-in **and**, in production, the Cloudflare Access email header must be the same person (`services/console.check_access`) |
| Outside Google accounts | done | Only the exact addresses in `EXTERNAL_SIGN_IN_EMAILS` (server settings, never the database), for the development team named in the IT department's authorization of 8 Dec 2026. They must be verified Google accounts, must already be people in the portal (roles given by `kpp admin add`, logged), cannot self-register, and every sign-in is logged as `google_external` (`test_auth.py`) |
| Console without Cloudflare | done | `CONSOLE_REQUIRES_CLOUDFLARE_ACCESS=false` only while the site is not behind Cloudflare (AWS); then a developer's own sign-in is the check. Every console query, fix and job action is still in the activity log |

## Access control
| Check | Status | How |
|---|---|---|
| One place for decisions | done | `app/permissions.py`; the role matrix in `roles-and-permissions.md` is tested row by row (`test_permissions.py`) |
| Students cannot reach other teams | done | `test_access_sweep.py` asks for every team-scoped page of another team as a student in the same section and in another department (403/404 for all 13), with a member as the positive control |
| Files | done | Downloads go through `/api/files/{id}` with the team check; never served from disk by Caddy |
| Contact details | done | Only own team and mentor for students; every view logged once a day |
| Judges | done | Only teams in their panels while marking is open (`services/marking.may_mark`) |

## Input, files and output
| Check | Status | How |
|---|---|---|
| SQL | done | ORM and bound parameters throughout; the console is the only raw SQL, isolated on `kpp_console_ro`/`kpp_console_rw` with refusals for DDL, several statements, the activity log, catalogues and role assignments |
| Upload type | done | Checked by the file's first bytes, not its name (`services/submissions.py`); size capped by `MAX_UPLOAD_MB` and Caddy's `max_size` |
| Downloads | done | `attachment` disposition with an ASCII name and the real name per RFC 5987 (`app/downloads.py`), so names in Hindi or with quotes neither break the header nor inject into it; `nosniff` on every API response |
| HTML injection | done | React escapes everything; the app never renders HTML from user input |
| Malware scan of uploads | open, optional | ClamAV container if KIET wants it; uploads are never executed or served inline |

## Headers (Caddy, `deploy/caddy/Caddyfile`)
| Header | Status | Value and reason |
|---|---|---|
| HSTS | done | `max-age=31536000; includeSubDomains`, no preload (a decision for all of kiet.edu) |
| CSP | partly | `default-src 'self'`; Google Identity Services is the only outside source; `frame-ancestors 'none'`, `object-src 'none'`. Scripts keep `'unsafe-inline'` because the Next.js static export puts page-specific inline scripts in every page; hashing them would mean hundreds of hashes per header. Accepted while no user HTML is ever rendered |
| Permissions-Policy | done | Camera and location for this origin only (the judges' geocam), everything else off. **Fixed in this review:** the policy blocked camera and location everywhere, which would have broken geocam in production; it cannot be per page because navigation inside the app keeps the first page's policy |
| X-Frame-Options, Referrer-Policy, nosniff, COOP | done | `DENY`, `strict-origin-when-cross-origin`, `nosniff`, `same-origin-allow-popups` (Google sign-in popup) |
| Caching | done | API `no-store`; pages `no-cache`; hashed assets immutable |

## Dependencies and images
| Check | Status | How |
|---|---|---|
| Python packages | done | `pip-audit` in CI (fails on any known vulnerability); clean on 6 Dec 2026 |
| npm packages | done | `npm audit --omit=dev --audit-level=high` in CI. **Fixed in this review:** Next.js 16.3.6 had critical advisories, almost all for the Next server, image optimisation or `use cache` (none used by a static export) plus one in the dev server; upgraded to 16.5.0, now clean |
| Weekly updates | done | `.github/dependabot.yml` (pip, npm, Actions, Docker), grouped per ecosystem; every update goes through CI |
| Container image scan | open | Trivy on the built images in `build.yml` |

## Logging and privacy
| Check | Status | How |
|---|---|---|
| Activity log | done | Hash-chained, append-only (trigger refuses UPDATE/DELETE/TRUNCATE for every role), daily anchors sent off the server, verified by `kpp verify-log` and the console |
| No secrets in app logs | done | Tokens are never logged; the `log` email backend (development, or production until SMTP is ready) logs the recipient and body, and must be chosen explicitly in production |
| Rate limits beyond sign-in | open | Uploads and mark saves rely on Cloudflare's limits; add per-person limits if the load test shows abuse is possible |
| DPDP consent text | KIET | Draft in the privacy notice; KIET to approve |
| Data retention and per-person export/delete | KIET | Waits on C17 (open-questions.md) |

## Server (lab machine)
| Check | Status | How |
|---|---|---|
| SSH keys only, ufw, nothing listening publicly, automatic security updates | KIET | `bootstrap.sh` sets these up; check with `ss -tulpn` and `ufw status` once ITSS gives the machine |
