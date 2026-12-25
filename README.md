<img src="app/static/logo.png" alt="RhinoDocs logo" width="128">

# RhinoDocs

[Español](README.es.md)

**IT documentation platform by RhinoPCTec** - track, find and know everything about an IT environment.
Self-hosted, single Docker container, no license fees. It makes no outside calls unless you turn on an integration, alerts or single sign-on.

## Quick start

On a Linux server with Docker and git, as root:

```bash
curl -fsSL https://raw.githubusercontent.com/rhinopctec/RhinoDocs-v1.1/main/install.sh | bash
```

This installs to `~/docker/rhinodocs`, creates `.env` with a new vault key, and starts RhinoDocs. Run it again to update; it backs up first and keeps your `.env`.
If port 8890 is taken, end the command with `| RHINODOCS_PORT=8891 bash`.

### Manual install

```bash
# On your Docker host (e.g. in /root/docker)
git clone https://github.com/rhinopctec/RhinoDocs-v1.1.git rhinodocs && cd rhinodocs
cp .env.example .env
openssl rand -base64 48          # paste into RHINODOCS_SECRET_KEY in .env, and save it in your password manager
docker compose up -d --build
docker compose logs -f           # wait for "Application startup complete"
```

Browse to `http://<host>:8890` and create the first admin account.

For step-by-step instructions, see the [Installation Guide](docs/INSTALL.md).

To learn how to use it, see the **[User Manual](docs/USER-MANUAL.md)**, also available as a [PDF](docs/RhinoDocs-User-Manual.pdf).

### Publishing through Cloudflare Zero Trust

Add a public hostname to your existing tunnel, e.g. `docs.rhinopctec.com → http://rhinodocs:8080`
(or `http://<host-ip>:8890`), protect it with an Access application, then set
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
| **Files** | Attach diagrams, PDFs and photos to assets, documents and organizations. |
| **Network diagram** | Drawn for each organization from the links between its items, with monitoring status. |
| **Projects** | Jobs for each client with tasks, owners, due dates and a status, five ready-made templates, and a list of your own tasks. |
| **Client onboarding and offboarding** | Checklists with due dates and owners, and a generator for letters, handover documents and sign-offs. |
| **Client portal** | Read-only access for a customer to their own organization. |
| **Global search** | Ctrl+K from anywhere. Searches names, every field (IPs, serials, MACs, hostnames), tags, usernames, URLs, document bodies. |
| **Documentation Health score** | 0-100 per org: required fields, coverage of core areas, stale docs, overdue password rotation, expired items, with a clickable action list. |
| **Expiration tracking** | Warranties, domains, SSL, licenses, contracts - dashboard + per org. |
| **IT Environment Handbook** | One click exports an org's entire documentation to Markdown (no secrets) for handoffs, audits or offline copies. |
| **Integrations** | Read-only and scheduled: Microsoft 365, Zammad, Zabbix, Uptime Kuma, Checkmk, Wazuh, Proxmox, VMware, UniFi, Veeam, Datto, RhinoConnect, TeamViewer, AnyDesk, Snipe-IT and TacticalRMM. A device found in several services stays one record. |
| **One-time imports** | IT Glue, Hudu and Vaultwarden / Bitwarden. |
| **Alerts** | Daily email, Teams or Slack message for expiring items, password rotations, failed backups, overdue projects and tasks, and integrations that stop syncing. |
| **REST API** | Everything is scriptable. API keys per user; interactive docs at `/api/docs`. Works with n8n, PowerShell, Wazuh active responses. |
| **Security** | Optional single sign-on (Entra ID, Keycloak, other OpenID Connect), optional authenticator app sign-in (TOTP) with recovery codes, bcrypt passwords, HttpOnly/SameSite cookies, CSRF header, login lockout (8 tries/15 min), strict CSP, roles (admin/editor/viewer/client), full audit log, non-root read-only container. |

## Backups

All data lives in the `rhinodocs_data` volume: the database, attached files **and** `.secret_key` (if you didn't set `RHINODOCS_SECRET_KEY`).

```bash
docker compose exec rhinodocs python -m app.backup      # keeps the newest 14 in /data/backups
```

Schedule it with cron on the host, then have Veeam / your offsite job pick up the volume:

```cron
15 2 * * * cd /root/docker/rhinodocs && docker compose exec -T rhinodocs python -m app.backup
```

Attached files are kept once in `/data/backups/files`, next to the archives. To restore them, copy that folder back to `/data/files`. Deleted files stay in it for 30 days.

> Without the vault key, vaulted passwords cannot be decrypted. Keep the key somewhere separate from the backups.

## Authenticator app

Each user can turn this on under **Account → Authenticator app**. After that, signing in needs a 6-digit code from Microsoft Authenticator, Google Authenticator, Authy or a similar app, as well as the password.

- **Recovery codes:** You get 10 single-use codes during setup. Save them in your password manager.
- **Lost phone:** Sign in with a recovery code, or ask an admin to select **Reset authenticator** in Administration → Users.
- **Only admin locked out:** On the server, run `docker compose exec rhinodocs python -m app.reset_authenticator you@example.com`.
- **API keys** keep working without a code, so revoke any you no longer need.

Codes depend on the time, so keep the server clock correct (`timedatectl` should show it as synchronized).

## Single sign-on

Set this up under **Administration → Sign-in and portal**. Passwords keep working too, so you can't lock yourself out.

1. Copy the **redirect address** shown there. It must use the address people open RhinoDocs with.
2. Create an app at your provider, and paste the redirect address into it:
   - **Microsoft Entra ID:** App registrations → New registration, platform **Web**, single tenant. Create a client secret under Certificates & secrets, and copy its **value**. The issuer address is `https://login.microsoftonline.com/<tenant-id>/v2.0`.
   - **Keycloak:** Create an OpenID Connect client with **Client authentication** on. The issuer address is `https://<keycloak>/realms/<realm>`. Users need a verified email.
3. Enter the issuer address, client ID and client secret, and turn it on.

Good to know:

- **Who can sign in:** People who already have an account here with the same email. For Entra ID, that is the sign-in name (UPN). You can let RhinoDocs create accounts instead, but new viewers and editors see every organization, so restrict the app to the right people at the provider first.
- **Multi-factor:** Single sign-on doesn't ask for a RhinoDocs authenticator code. Require multi-factor sign-in at the provider.
- **Leavers:** Disabling someone at the provider doesn't disable their RhinoDocs password or an open session. Disable them here too.

## Client portal

Add a user with the **Client** role and choose their organization. They can see only that organization, and can't change anything.

| Shown | Never shown |
|---|---|
| The asset types you allow under **Administration → Sign-in and portal** | Passwords, tickets and the knowledge base |
| Documents and files you mark as shared | Notes and other long text fields, quick notes and tags |
| The network diagram of those assets | Monitoring status, management links and remote access IDs |

Select **Preview portal** on an organization to see what its clients see. Before going back to a version older than 1.4.0, disable client users, because older versions don't know the role.

## Projects

Open **Projects** in the menu, or the tab with that name on a client, and select **New project**.

- **Templates:** Microsoft 365 migration, server replacement, firewall or network upgrade, computer refresh and office move. Due dates count from the start date. Admins can change them under **Projects → Templates**, or save any project as a new template.
- **Status:** Planned, in progress, on hold, completed or cancelled. Projects on hold don't show or send overdue warnings.
- **My tasks:** Everything assigned to you in projects, onboarding and offboarding.

Editors run projects, viewers can read them, and only admins can delete them. Clients don't see them in the portal.

## Client onboarding and offboarding

Open **On & offboarding** in the menu, or the tab with that name on a client.

1. Select **Start onboarding** or **Start offboarding**, then choose the client and the go-live date or last day. Onboarding can create the client for you.
2. Work through the checklist. Each task has a due date, and you can assign it, add notes or mark it as not needed. If the main date changes, open tasks move with it.
3. Select **Finish** when nothing is left. The client's status becomes Active, or Offboarded.

An offboarding also shows what is still open in RhinoDocs: portal users, integrations, shared documents and saved passwords. Finishing doesn't remove these for you.

**Documents:** On a checklist, select **Generate** to create a document filled in with the client's details:

| Onboarding | Offboarding |
|---|---|
| Welcome letter | Offboarding confirmation letter |
| Onboarding plan | Handover document |
| Information request form | Access removal record |
| Authorization letter to the previous provider | Handover receipt and sign-off |
| Onboarding sign-off | |

Each one is saved under the client's documents, where you can edit it, share it in the portal, or print it and save it as PDF. Anything missing appears in [brackets]. Passwords are never included. These are starting points, so read each one before you send it, and have a lawyer check any you rely on as an agreement.

**Make them yours:** Admins can change both task lists and every document under **On & offboarding → Task lists** and **Document templates**. Enter your company details there first, because the letters use them.

**Your branding:** Generated documents get a letterhead with your logo, accent color and company details, on screen, in the client portal and in the PDF. It comes with the RhinoPCTec logo. To use another, go to **On & offboarding → Document templates → Branding** and choose a PNG, JPEG, GIF or WebP image of up to 1 MB. A wide logo on a white or transparent background looks best. Changes also apply to documents you already have, so save a PDF of anything you need to keep as it was sent.

To add the letterhead to any other document, open it and select **Add letterhead**. The authorization letter doesn't get one, because it comes from the client.

## Languages

RhinoDocs is available in English and Spanish.

- **For everyone:** Choose the default under **Administration → Sign-in and portal → Default language**, or set `RHINODOCS_LANGUAGE=es` in `.env`. The choice in the app takes priority. It covers the sign-in page, letters, checklists, the handbook and alerts.
- **For one person:** Choose a language under **Account**, or at the bottom of the sign-in page.

What you typed is never translated, and existing documents and checklists keep their language. Templates and task lists you changed also stay as they are. API responses are in English.

## Integrations

Go to **Administration → Integrations → Add integration**. **For step-by-step instructions for each service, see the [Integrations Guide](docs/INTEGRATIONS.md).** Each form says where to find the key it needs and which read-only role to use. Saved keys are encrypted with your vault key.

| Service | What it brings in |
|---|---|
| Microsoft 365 | Licensed users, license counts and Intune devices, one tenant per connection |
| Zammad | Open tickets on each organization's page |
| Zabbix, Uptime Kuma, Checkmk, Wazuh | Current status on each matching device |
| Proxmox, VMware vCenter, UniFi | Hosts, virtual machines, switches, gateways and access points |
| Veeam, Datto BCDR | Backup jobs or protected systems with their last result |
| RhinoConnect, TeamViewer, AnyDesk | Online status and a **Connect** button on each device |

How syncing works:

- **Matching:** Devices are matched by serial number, then name. Status from monitoring can also match by IP address.
- **Your edits win:** A sync never overwrites a value you typed, never deletes a record, and doesn't bring back one you deleted.
- **Clients:** Choose an organization for the connection, or let services that know your clients match them by name.
- **Schedule:** Every 15 minutes to once a day, or only when you choose **Sync now**.

**AnyViewer** has no public API. Type the device's AnyViewer ID into its configuration to get a copy button on its page.

### One-time imports

- **IT Glue and Hudu:** Add them like any other integration. Running the import again only adds what's new. The IT Glue import doesn't include documents, and images in Hudu articles stay on your Hudu server.
- **Vaultwarden or Bitwarden:** Export your vault as plain `.json`, then choose **Import from Vaultwarden**. Delete the export file afterward, because its passwords are readable.

### Alerts

Go to **Administration → Alerts** and set up email, a Teams workflow webhook or a Slack webhook. You get at most one message a day, and only when something new needs attention.

### Snipe-IT and TacticalRMM

These two are set up in `.env`.

**Snipe-IT** - Profile → Manage API Keys → create token. In `.env`:
`SNIPEIT_URL=https://snipeit.yourdomain` and `SNIPEIT_TOKEN=...`

**TacticalRMM** - Settings → Global Settings → API Keys. Use the **API** URL (not the web UI URL):
`TRMM_URL=https://api.yourdomain` and `TRMM_API_KEY=...`

Then `docker compose up -d` and go to Administration → Integrations. Choose **Sync now**, or pick a schedule there.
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

## Credits

Icons: [Lucide](https://lucide.dev) (ISC License). Fonts: Inter and JetBrains Mono (SIL Open Font License). Markdown: marked, DOMPurify. All are bundled locally; RhinoDocs contacts other services only for the integrations, alerts and single sign-on you turn on.

## License

[MIT](LICENSE). Bundled fonts and libraries keep their own licenses.

## Changelog

- **1.8.0** - Projects with tasks, owners, due dates and templates, and a list of your own tasks.
- **1.7.0** - Spanish: screens, letters, checklists, alerts and handbook.
- **1.6.1** - Browsers load the new version right after an update.
- **1.6.0** - Your logo, color and contact details on generated documents.
- **1.5.0** - Client onboarding and offboarding checklists, with a document generator.
- **1.4.0** - Single sign-on, file attachments, client portal and network diagram.
- **1.3.0** - Scheduled integrations, IT Glue / Hudu / Vaultwarden imports, and email, Teams and Slack alerts.
- **1.2.0** - Optional authenticator app codes at sign-in, with recovery codes and admin reset.
- **1.1.0** - New interface: light and dark themes, Lucide icon set, Inter and JetBrains Mono fonts, redesigned sign-in, dashboard, record and password pages, clearer wording throughout.
- **1.0.0** - First release.
