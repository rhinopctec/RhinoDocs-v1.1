<img src="app/static/logo.png" alt="RhinoDocs logo" width="128">

# RhinoDocs

**IT documentation platform by RhinoPCTec** - track, find and know everything about an IT environment.
Self-hosted, single Docker container, no license fees, no outside calls.

## Quick start

On a Linux server with Docker and git, as root:

```bash
curl -fsSL https://raw.githubusercontent.com/rhinopctec/RhinoDocs-v1.1/main/install.sh | bash
```

This installs to `~/docker/rhinodocs`, creates `.env` with a new vault key, and starts RhinoDocs. Run it again to update; it backs up first and keeps your `.env`.
If port 8090 is taken, end the command with `| RHINODOCS_PORT=8091 bash`.

### Manual install

```bash
# On your Docker host (e.g. in /root/docker)
git clone https://github.com/rhinopctec/RhinoDocs-v1.1.git rhinodocs && cd rhinodocs
cp .env.example .env
openssl rand -base64 48          # paste into RHINODOCS_SECRET_KEY in .env, and save it in your password manager
docker compose up -d --build
docker compose logs -f           # wait for "Application startup complete"
```

Browse to `http://<host>:8090` and create the first admin account.

For step-by-step instructions, see the [Installation Guide (PDF)](docs/RhinoDocs-Installation-Guide.pdf). It was written for the v1.0 zip file, so use the `git clone` command above in place of its Step 1, and port 8090 wherever it says to browse to 8080.

### Publishing through Cloudflare Zero Trust

Add a public hostname to your existing tunnel, e.g. `docs.rhinopctec.com → http://rhinodocs:8080`
(or `http://<host-ip>:8090`), protect it with an Access application, then set
`RHINODOCS_COOKIE_SECURE=true` in `.env` and `docker compose up -d`.
The audit log records the real client IP from `CF-Connecting-IP`.

## What's in it

| Area | Details |
|---|---|
| **Organizations** | Clients, your own company (Internal), vendors. Quick Notes pinned at top (after-hours #, gate codes, VIPs). |
| **Structured assets** | Configurations, Contacts, Locations, Networks, Internet/WAN, Domains, SSL Certificates, Applications & Licensing, Backups, Vendors. |
| **Custom asset types** | Build your own (flexible assets) in Admin → Asset Types: text, date, select, IP, URL, link-to-other-asset, etc. |
| **Password vault** | AES (Fernet) encrypted at rest, generator, rotation policies, copy without displaying. Every reveal is audited. Viewers cannot reveal. |
| **Documents & KB** | Markdown with live preview, folders, tags, full version history, review cycles, 7 built-in templates (Network Overview, Onboarding, Offboarding, Backup & Restore, IR Contacts, Server Runbook, SOP). Org docs + global Knowledge Base. |
| **Relationships** | Link anything to anything (server ↔ admin password ↔ backup job ↔ runbook ↔ vendor). Reverse links from fields show automatically ("what lives at this location?"). |
| **Global search** | Ctrl+K from anywhere. Searches names, every field (IPs, serials, MACs, hostnames), tags, usernames, URLs, document bodies. |
| **Documentation Health score** | 0-100 per org: required fields, coverage of core areas, stale docs, overdue password rotation, expired items, with a clickable action list. |
| **Expiration tracking** | Warranties, domains, SSL, licenses, contracts - dashboard + per org. |
| **IT Environment Handbook** | One click exports an org's entire documentation to Markdown (no secrets) for handoffs, audits or offline copies. |
| **Integrations** | Snipe-IT (hardware → Configurations, Company → Org) and TacticalRMM (agents → Configurations, Client → Org). Devices found in both are merged, not duplicated. |
| **REST API** | Everything is scriptable. API keys per user; interactive docs at `/api/docs`. Works with n8n, PowerShell, Wazuh active responses. |
| **Security** | Optional authenticator app sign-in (TOTP) with recovery codes, bcrypt passwords, HttpOnly/SameSite cookies, CSRF header, login lockout (8 tries/15 min), strict CSP, roles (admin/editor/viewer), full audit log, non-root read-only container. |

## Backups

All data lives in the `rhinodocs_data` volume: the database **and** `.secret_key` (if you didn't set `RHINODOCS_SECRET_KEY`).

```bash
docker compose exec rhinodocs python -m app.backup      # keeps the newest 14 in /data/backups
```

Schedule it with cron on the host, then have Veeam / your offsite job pick up the volume:

```cron
15 2 * * * cd /root/docker/rhinodocs && docker compose exec -T rhinodocs python -m app.backup
```

> Without the vault key, vaulted passwords cannot be decrypted. Keep the key somewhere separate from the backups.

## Authenticator app

Each user can turn this on under **Account → Authenticator app**. After that, signing in needs a 6-digit code from Microsoft Authenticator, Google Authenticator, Authy or a similar app, as well as the password.

- **Recovery codes:** You get 10 single-use codes during setup. Save them in your password manager.
- **Lost phone:** Sign in with a recovery code, or ask an admin to select **Reset authenticator** in Administration → Users.
- **Only admin locked out:** On the server, run `docker compose exec rhinodocs python -m app.reset_authenticator you@example.com`.
- **API keys** keep working without a code, so revoke any you no longer need.

Codes depend on the time, so keep the server clock correct (`timedatectl` should show it as synchronized).

## Integrations setup

**Snipe-IT** - Profile → Manage API Keys → create token. In `.env`:
`SNIPEIT_URL=https://snipeit.yourdomain` and `SNIPEIT_TOKEN=...`

**TacticalRMM** - Settings → Global Settings → API Keys. Use the **API** URL (not the web UI URL):
`TRMM_URL=https://api.yourdomain` and `TRMM_API_KEY=...`

Then `docker compose up -d` and go to Admin → Integrations → **Sync now**.
Self-signed certs: set `*_VERIFY_TLS=false`.

## API example (PowerShell)

```powershell
$h = @{ "X-API-Key" = "rd_xxxxxxxx" }
Invoke-RestMethod "https://docs.example.com/api/search?q=10.0.0.10" -Headers $h
```

## Upgrading

```bash
git pull   # or unzip the new version over the folder, keeping .env
docker compose up -d --build
```

Built-in asset types update automatically on start; your data and custom types are untouched.

## Roadmap ideas

- SSO login (Keycloak / Entra ID via OIDC)
- File attachments (diagrams, PDFs, photos of racks)
- Wazuh agent sync and Veeam job status
- Client portal (read-only access for a customer's own org)
- Network diagram view built from relationships

## Credits

Icons: [Lucide](https://lucide.dev) (ISC License). Fonts: Inter and JetBrains Mono (SIL Open Font License). Markdown: marked, DOMPurify. All are bundled locally; RhinoDocs makes no external requests.

## License

[MIT](LICENSE). Bundled fonts and libraries keep their own licenses.

## Changelog

- **1.2.0** - Optional authenticator app codes at sign-in, with recovery codes and admin reset.
- **1.1.0** - New interface: light and dark themes, Lucide icon set, Inter and JetBrains Mono fonts, redesigned sign-in, dashboard, record and password pages, clearer wording throughout.
- **1.0.0** - First release.
