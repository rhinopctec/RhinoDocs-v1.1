# RhinoDocs Integrations Guide

[Español](INTEGRACIONES.md)

How to connect each service, step by step. RhinoDocs only reads from these services and never changes them.

Menu names come from each vendor's documentation and can differ slightly between versions.

| Cloud and tickets | Monitoring and security | Servers and network | Backup | Remote access | One-time import |
|---|---|---|---|---|---|
| [Microsoft 365](#microsoft-365) | [Zabbix](#zabbix) | [Proxmox VE](#proxmox-ve) | [Veeam](#veeam) | [RhinoConnect](#rhinoconnect) | [IT Glue](#it-glue) |
| [Zammad](#zammad) | [Uptime Kuma](#uptime-kuma) | [VMware vCenter](#vmware-vcenter) | [Datto BCDR](#datto-bcdr) | [TeamViewer](#teamviewer) | [Hudu](#hudu) |
| | [Checkmk](#checkmk) | [UniFi](#unifi) | | [AnyDesk](#anydesk) | [Vaultwarden or Bitwarden](#vaultwarden-or-bitwarden) |
| | [Wazuh](#wazuh) | | | [AnyViewer](#anyviewer) | |

Also here: [Snipe-IT and TacticalRMM](#snipe-it-and-tacticalrmm), [Alerts](#alerts) and [Troubleshooting](#troubleshooting).

## Connect any service

1. Create the key or account in the service, using its section below. Make a separate one for RhinoDocs, so you can revoke it without breaking anything else.
2. In RhinoDocs, sign in as an admin and go to **Administration → Integrations → Add integration**.
3. Choose the service and fill in the form:

   | Field | What to choose |
   |---|---|
   | Name | Any name. Include the client's name if you'll add the service more than once. |
   | Organization | The client everything belongs to. For services that cover several clients, leave it on **Match by name**. |
   | Sync | How often to check. The suggested value suits most cases. |
   | Add items that aren't in RhinoDocs yet | On: creates missing records. Off: only adds status to records you already have. |
   | Create organizations that don't exist yet | On: creates a client for each unknown name. Leave it off for the first sync. |
   | Check the server's certificate | Keep it on. Turn it off only for a self-signed certificate on a network you trust. |

4. Select **Connect**. The first sync starts right away.
5. Check **Last sync**:
   - **OK** shows how many items were added, updated, unchanged or skipped. *Skipped* means there was no matching device or organization here, or you deleted that record.
   - **Failed** shows the reason. See [Troubleshooting](#troubleshooting).

Devices are matched by serial number, then by name. When **Add items** is off, they can also match by IP address. Status appears on the device's page under **Connected services**.

Self-hosted services must be reachable from the RhinoDocs server, not just from your PC. Cloud services need outbound HTTPS.

## Microsoft 365

**Brings in:** licensed users, license counts and Intune devices. Add it once per client tenant.

**You need:** a Global Administrator or Privileged Role Administrator in the client's tenant, to grant consent.

1. Sign in to [entra.microsoft.com](https://entra.microsoft.com) in the client's tenant.
2. Open **App registrations → New registration**. Enter a name, choose **single tenant**, leave the redirect address empty, and register it.
3. On the overview page, copy the **Application (client) ID** and the **Directory (tenant) ID**.
4. Open **API permissions → Add a permission → Microsoft Graph → Application permissions**, and add:

   | Permission | For |
   |---|---|
   | `User.Read.All` | Users |
   | `Organization.Read.All` | Licenses |
   | `DeviceManagementManagedDevices.Read.All` | Intune devices. Skip it if the client has no Intune. |

5. Select **Grant admin consent**. Every permission should then show as granted.
6. Open **Certificates & secrets → New client secret**. Copy the **Value**, not the Secret ID. It is shown only once.
7. In RhinoDocs, choose the client under **Organization**, then enter the tenant ID, client ID and client secret.

**Check:** users appear under Contacts, licenses under Applications & Licensing and devices under Configurations.

**Good to know:**
- Choose *Application* permissions. *Delegated* ones don't work here.
- Client secrets expire. Note the date, then use **Edit** to enter the new one.
- "Users skipped", "Licenses skipped" or "Intune devices skipped" means that permission is missing or not consented. The rest still syncs.

## Zammad

**Brings in:** open tickets, shown on each organization's page.

**You need:** an agent account that can read the groups whose tickets you want.

1. Sign in to Zammad with that account and open **Profile → Token Access**.
2. Create a token with the **ticket.agent** permission (shown as *Agent tickets*), and copy it. It is shown only once.
3. In RhinoDocs, enter the address, such as `https://zammad.example.com`, and the token.

**Check:** open an organization that has a ticket in Zammad.

**Good to know:**
- The organization name must be the same in Zammad and RhinoDocs. Tickets without a match are skipped.
- If **Token Access** is missing, an admin must turn on API token access in Zammad's system settings, and the role needs the access token permission.

## Zabbix

**Brings in:** current problems, shown on each matching device.

**You need:** a Zabbix user who can read the host groups. Version 5.4 or later, for API tokens.

1. Create a user group with **Read** permission on the host groups you want, and a user in that group. The user's role must allow API access.
2. Open **Users → API tokens → Create API token** (under Administration in older versions). Choose that user and copy the token. It is shown only once.
3. In RhinoDocs, enter the token and the address you open Zabbix with. Include the folder if there is one, such as `https://server.example.com/zabbix`.

**Check:** open a device that Zabbix monitors.

**Good to know:** a sync that says OK but finds nothing usually means the user can't read any host group.

## Uptime Kuma

**Brings in:** whether each device or site is up.

**You need:** Uptime Kuma 1.21 or later.

> Adding the first API key permanently turns off user name and password access to Uptime Kuma's `/metrics` page. If Prometheus or another tool reads that page, give it an API key too.

1. In Uptime Kuma, open **Settings → API Keys** and add a key.
2. Choose an expiry date or no expiry, then copy the key. It is shown only once.
3. In RhinoDocs, enter the address and the key.

**Check:** open a device whose name, host name or IP address matches a monitor.

## Checkmk

**Brings in:** whether each host is up, and its number of problems.

**You need:** a Checkmk admin account, to create the automation user.

1. In Checkmk, open **Setup → Users → Add user**.
2. Under authentication, choose **automation secret**, and copy the secret before saving.
3. Give the user a read-only role that can see all hosts, such as **Guest user**, then activate the changes.
4. In RhinoDocs, enter the user name, the secret and the address **including the site name**, such as `https://checkmk.example.com/mysite`.

**Check:** open a device that Checkmk monitors.

**Good to know:** leave `/check_mk` off the address. An HTTP 404 error nearly always means the site name is missing or wrong.

## Wazuh

**Brings in:** each agent's status, operating system and version.

**You need:** admin access to the Wazuh server API, usually on port 55000. RhinoDocs must be able to reach that port.

This has to be a **server API user**. A user created for signing in to the Wazuh dashboard doesn't work. Run these on the Wazuh server, entering your own admin user for `wazuh`:

1. Sign in. You're asked for that user's password:

   ```bash
   TOKEN=$(curl -sk -u wazuh -X POST "https://localhost:55000/security/user/authenticate?raw=true")
   ```

2. Choose a password of 8 or more characters with upper and lower case, a number and a symbol. Avoid `"` and `\`, which break the next command. It isn't shown as you type:

   ```bash
   read -rsp "New password: " PW; echo
   ```

3. Create the user:

   ```bash
   curl -sk -X POST "https://localhost:55000/security/users" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "{\"username\":\"rhinodocs\",\"password\":\"$PW\"}"
   ```

   Note the `id` in the answer.

4. Find the role's `id`:

   ```bash
   curl -sk "https://localhost:55000/security/roles?search=agents_readonly" -H "Authorization: Bearer $TOKEN"
   ```

5. Give the user that role:

   ```bash
   curl -sk -X POST "https://localhost:55000/security/users/<user-id>/roles?role_ids=<role-id>" -H "Authorization: Bearer $TOKEN"
   ```

6. In RhinoDocs, enter `https://wazuh.example.com:55000`, the user `rhinodocs` and its password. Wazuh's own certificate is self-signed, so certificate checking usually has to be off.

**Check:** open a device that has a Wazuh agent.

**Good to know:** the first agent group other than `default` can be matched to an organization, so name groups after clients.

## Proxmox VE

**Brings in:** hosts, virtual machines and containers.

**You need:** root or administrator access to Proxmox.

Run these in a Proxmox shell. The last command prints the token secret, which is shown only once:

```bash
pveum user add docs@pve
pveum acl modify / --users docs@pve --roles PVEAuditor
pveum user token add docs@pve readonly --privsep 0
```

With `--privsep 0`, the token has the same read-only rights as its user. If you create the token in the web interface with **Privilege Separation** on, give PVEAuditor on `/` to both the user and the token.

In RhinoDocs, choose the organization, then enter:

- **Address:** `https://proxmox.example.com:8006`
- **Token ID:** `docs@pve!readonly`
- **Token secret:** the value that was printed

**Check:** hosts and virtual machines appear under Configurations.

**Good to know:**
- One address covers a whole cluster.
- An empty result, or "can't see the hosts' details", means PVEAuditor isn't set on `/`.

## VMware vCenter

**Brings in:** ESXi hosts and virtual machines.

**You need:** vCenter 7.0 Update 2 or later. Standalone ESXi hosts don't offer this API.

1. In the vSphere Client, open **Administration → Single Sign On → Users and Groups** and add a user, such as `docs`, in the `vsphere.local` domain.
2. In the inventory, select the vCenter server at the top, then open **Permissions → Add**.
3. Choose the user and the **Read-only** role, and turn on **Propagate to children**.
4. In RhinoDocs, choose the organization, then enter the vCenter address, `docs@vsphere.local` and the password.

**Check:** hosts and virtual machines appear under Configurations.

**Good to know:**
- IP addresses and operating systems need VMware Tools running in the virtual machine.
- A sync that says OK but finds nothing usually means **Propagate to children** is off.

## UniFi

**Brings in:** gateways, switches and access points from every console in UniFi Site Manager.

**You need:** the Ubiquiti account that can see the consoles, with remote access turned on for each one.

1. Sign in at [unifi.ui.com](https://unifi.ui.com).
2. Open **Settings → API Keys**. In some versions this is **API** in the left menu.
3. Create a key and copy it. It is shown only once.
4. In RhinoDocs, enter the key. To sort by client, leave **Organization** on **Match by name** and name each console after the client.

**Check:** devices appear under Configurations.

**Good to know:** use a Site Manager key. A key created on a local console doesn't work here.

## Veeam

**Brings in:** backup jobs and their last result.

**You need:** Veeam Backup & Replication 12 or later. RhinoDocs must be able to reach port 9419 on the backup server.

1. On the backup server, create a Windows account for RhinoDocs.
2. In the Veeam console, open the main menu, then **Users and Roles**. Add the account with the **Veeam Backup Viewer** role.
3. If Veeam requires multi-factor sign-in, turn it off for this account only, by marking it as a service account. The API can't answer a multi-factor prompt.
4. In RhinoDocs, choose the organization, then enter the address with the port, such as `https://veeam.example.com:9419`, the user name as `SERVER\user` or `DOMAIN\user`, and the password. Veeam's own certificate is self-signed, so certificate checking usually has to be off.

**Check:** jobs appear under Backups with their last result.

**Good to know:** if the sign-in works but RhinoDocs reports HTTP 403, your version doesn't allow this role to read jobs through the API. Check Veeam's role documentation for your version before giving the account more rights.

## Datto BCDR

**Brings in:** backup appliances and the last backup of each protected system. This is the backup product, not Datto RMM.

**You need:** admin access to the Datto Partner Portal, with at least one device registered.

1. In the Partner Portal, open **Admin → Integrations → API Keys**.
2. Select **Create API Key**, name it, and create it.
3. Open the key's three-dot menu and choose **View keys**.
4. In RhinoDocs, enter the public key as **Public key** and the private key as **Secret key**.

**Check:** appliances appear under Configurations and protected systems under Backups.

**Good to know:** devices are sorted by the client name in the Partner Portal, which must match the organization's name here.

## RhinoConnect

**Brings in:** online status, and a **Connect** button that opens the device in RhinoConnect.

**You need:** an organization administrator account in RhinoConnect.

1. In RhinoConnect, open **API Keys**.
2. Enter a name, such as `RhinoDocs`, and select **Create**.
3. Copy the **Key Secret** at the top, which is shown only once, and the **ID** from the list.
4. In RhinoDocs, enter the RhinoConnect address, the key ID and the secret.

**Check:** open a device that has the RhinoConnect agent.

**Good to know:** RhinoConnect has no read-only keys. This key can do more than RhinoDocs uses, so don't share it, and delete it if you remove the integration.

## TeamViewer

**Brings in:** device IDs, online status and a **Connect** button.

**You need:** a TeamViewer license that lets API tokens read Computers & Contacts.

1. Sign in to the [TeamViewer Management Console](https://login.teamviewer.com) with an account that can see the devices.
2. Open your profile menu, then **Edit profile → Apps → Create script token**. In some versions this is under **Admin settings**.
3. Allow only viewing: **Computers & Contacts → View entries**, and **Group management → View groups** if it's listed.
4. Create the token and copy it.
5. In RhinoDocs, enter the token. Groups named after clients are matched to organizations.

**Check:** open a device. Its **Remote access** card shows the TeamViewer ID.

**Good to know:**
- A device is matched by its TeamViewer alias, so use the same name as in RhinoDocs.
- If TeamViewer says your license doesn't support access to computers and contacts, this integration can't work on that license. You can still type the ID into the device's configuration.
- If **Connect** doesn't open TeamViewer, use the copy button beside the ID.

## AnyDesk

**Brings in:** device IDs, online status and a **Connect** button.

**You need:** an AnyDesk license that includes the REST API. The RhinoDocs server needs outbound access to `v1.api.anydesk.com` on port 8081.

1. Contact AnyDesk support with your customer number and ask for REST API credentials.
2. In RhinoDocs, enter the **License ID** and **API password** they give you.

**Check:** open a device. Its **Remote access** card shows the AnyDesk ID.

**Good to know:**
- A device is matched by its AnyDesk comment or alias.
- The **Connect** button needs AnyDesk installed on the PC you're using.

## AnyViewer

AnyViewer has no public API, so there's nothing to connect. Edit a device's configuration and type its AnyViewer ID. The ID then appears on the device's page with a copy button.

## IT Glue

**Imports:** organizations, configurations, contacts, locations, domains, flexible assets and passwords. Documents aren't included, so export those from IT Glue yourself.

**You need:** an IT Glue administrator, and a plan that includes API access.

1. In IT Glue, open **Admin → Settings → API Keys** (under **Account** in older versions).
2. Create a custom API key and copy it. It is shown only once.
3. Turn on **password access** for the key if you want passwords.
4. Back up RhinoDocs first: `docker compose exec rhinodocs python -m app.backup`
5. In RhinoDocs, enter the key, choose your region (US, EU or AU), keep **Create organizations** on, and select **Save and run import**.

**Check:** compare the number of organizations, then open a few records and passwords.

**When you're done:** revoke the key in IT Glue, because it can read every password. Then **Remove** the integration. Everything it imported stays.

Running the import again before you remove it only adds what's new.

## Hudu

**Imports:** companies, assets, articles and passwords.

**You need:** a Hudu administrator.

1. In Hudu, open **Admin → API Keys → New API Key**.
2. Turn on **password access** if you want passwords. If the key has an IP allow list, add the RhinoDocs server.
3. Back up RhinoDocs first: `docker compose exec rhinodocs python -m app.backup`
4. In RhinoDocs, enter the Hudu address and the key, keep **Create organizations** on, and select **Save and run import**.

**Check:** compare the number of organizations, then open a few records and passwords.

**When you're done:** delete the key in Hudu, then **Remove** the integration. Everything it imported stays. Images in articles are still loaded from Hudu, so save any you need before shutting it down.

## Vaultwarden or Bitwarden

**Imports:** logins and secure notes from an export file. Cards and identities are skipped.

> The export file holds every password in readable form. Don't email it or save it in a synced folder.

1. In RhinoDocs, create an organization for each client first.
2. In the Vaultwarden web vault, open **Tools → Export vault** and choose the plain **.json** format, not the encrypted one. To export a shared vault, choose that organization.
3. In RhinoDocs, go to **Administration → Integrations → Import from Vaultwarden**.
4. Choose the file, and the organization for anything that doesn't match.
5. Delete the export file and empty the recycle bin.

Collections or folders named after an organization go to that organization. Admins and editors can see imported passwords.

## Snipe-IT and TacticalRMM

These two are set up in `.env` on the server, not in the form.

1. Create a key:
   - **Snipe-IT:** your profile → **Manage API Keys** → create a token.
   - **TacticalRMM:** **Settings → Global Settings → API Keys**.
2. In the RhinoDocs folder on the server, add the ones you use to `.env`:

   ```ini
   SNIPEIT_URL=https://snipeit.example.com
   SNIPEIT_TOKEN=<token>
   TRMM_URL=https://api.example.com
   TRMM_API_KEY=<key>
   ```

   For TacticalRMM, use the **API** address, not the web address.
3. Run `docker compose up -d`.
4. Go to **Administration → Integrations**, select **Sync now**, and choose a schedule.

For a self-signed certificate, add `SNIPEIT_VERIFY_TLS=false` or `TRMM_VERIFY_TLS=false`.

## Alerts

Go to **Administration → Alerts**. Set up one or more channels, turn on **Send alerts**, select **Save alerts**, then **Send test message**.

- **Email:** enter your mail server, port, security type, user name and password.
- **Teams:** open the channel's **More options (...) → Workflows**, choose **Send webhook alerts to a channel**, save it, and paste the link it gives you. The workflow belongs to the person who created it, so use an account that will stay.
- **Slack:** create an incoming webhook for the channel and paste its address.

You get at most one message a day, and only when something new needs attention.

## Troubleshooting

| Message | What to do |
|---|---|
| Refused the key or password (HTTP 401) | Copy the key again. Check that it hasn't expired, and that you used the secret and not its ID. |
| Isn't allowed to read this (HTTP 403) | The key works but lacks a permission. Check the service's section above, and any IP allow list. |
| Doesn't have that page (HTTP 404) | The address is wrong. Check the port, and the site name or folder. |
| Answered with a web page instead of data | The address points to a sign-in page or a proxy such as Cloudflare Access. Use the service's direct address. |
| Sent a redirect | Use `https://` and the final address. |
| Certificate isn't trusted | Install a trusted certificate, or turn off certificate checking for that integration. |
| Could not connect | Test from the server: `curl -vk <address>`. Check the firewall, port and DNS. |
| Is limiting requests (HTTP 429) | Sync less often. |
| The address changed, so enter the key again | This is a safety check, so a saved key is never sent to a different server. |
| The vault key changed | Put the original vault key back in `.env`, or edit the integration and enter the key again. |
| OK, but everything was skipped | Names don't match, or **Add items** is off. Compare the spelling, or choose an organization for the connection. |

For more detail, run `docker compose logs --tail 50` on the server.
