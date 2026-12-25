<img src="../app/static/letterhead.png" alt="RhinoPCTec: IT support, computer repair, security" width="360">

# RhinoDocs User Manual

How to use RhinoDocs day to day: documenting clients, storing passwords, running projects, onboarding and offboarding, and sharing with customers. Written for version 1.8.

**[Download this manual as a PDF](RhinoDocs-User-Manual.pdf)** · [Español](MANUAL-DE-USUARIO.md)

To install or update RhinoDocs, see the [Installation Guide](INSTALL.md). To connect other services, see the [Integrations Guide](INTEGRATIONS.md).

## Contents

1. [Quick start](#1-quick-start)
2. [Sign in and get around](#2-sign-in-and-get-around)
3. [Organizations](#3-organizations)
4. [Assets](#4-assets)
5. [Passwords](#5-passwords)
6. [Documents and the Knowledge Base](#6-documents-and-the-knowledge-base)
7. [Files, links and the network diagram](#7-files-links-and-the-network-diagram)
8. [Onboard a client](#8-onboard-a-client)
9. [Offboard a client](#9-offboard-a-client)
10. [Letters, forms and your branding](#10-letters-forms-and-your-branding)
11. [Projects](#11-projects)
12. [The client portal](#12-the-client-portal)
13. [Your account](#13-your-account)
14. [Administration](#14-administration)
15. [Routine checks](#15-routine-checks)
16. [Fix common problems](#16-fix-common-problems)

## 1. Quick start

Do these once, in this order, as an admin.

1. **Create your own company.** Select **Organizations → New organization**, enter your company name and set the type to **Internal**.
2. **Add your company details.** Go to **On & offboarding → Document templates** and fill in **Your company details**. Your letters use them.
3. **Check your logo.** On the same page, see the preview in the **Branding** box and change the logo or color if you need to.
4. **Add your team.** Go to **Administration → Users → Add user**.
5. **Protect your account.** Select your name at the top right, then **Set up authenticator**.
6. **Add your first client.** Select **On & offboarding → Start onboarding**. This creates the client and a checklist that walks you through the rest.

## 2. Sign in and get around

Open the address your administrator gave you and enter your email and password. If you use an authenticator app, enter its 6-digit code next. If your company set up single sign-on, you can use that button instead.

After 8 failed tries, wait 15 minutes before you try again. You are signed out after 12 hours, unless your administrator changed that.

![The dashboard](manual/dashboard.png)

**The menu on the left**

| Menu item | What it's for |
|---|---|
| **Dashboard** | What needs attention across all clients |
| **Organizations** | Every client, plus your own company |
| **Knowledge Base** | Your team's own procedures, not tied to a client |
| **Passwords** | Saved passwords for all organizations |
| **Projects** | Jobs for clients, your own tasks and project templates |
| **On & offboarding** | Checklists and letters for clients joining or leaving |
| **Asset types** | One kind of item across all clients, such as every domain |
| **Administration** | Users, integrations, alerts and settings (admins only) |

**Search:** Press **Ctrl+K** anywhere and type a name, IP address, serial number, user name or any other text. Use the arrow keys and **Enter** to open a result.

**Dark mode:** Select the moon or sun at the top right.

### What each role can do

| | Admin | Editor | Viewer | Client |
|---|---|---|---|---|
| See all organizations | Yes | Yes | Yes | Only their own, in the portal |
| Add and change things | Yes | Yes | No | No |
| See saved passwords | Yes | Yes | No | No |
| Run projects, onboarding and offboarding | Yes | Yes | Read only | No |
| Delete a project | Yes | No | No | No |
| Delete an organization | Yes | No | No | No |
| Change templates and branding | Yes | No | No | No |
| Use Administration | Yes | No | No | No |

If a button in this manual isn't on your screen, your role probably doesn't include it.

## 3. Organizations

An organization is a client, your own company, a vendor or a partner. Everything else belongs to one.

**To add one:** Select **Organizations → New organization**, enter the name, and choose a type and status. If a new client needs a checklist, start an onboarding instead. It creates the organization for you.

**Quick notes** appear at the top of the client's page. Use them for what a technician needs first: the after-hours number, VIP users and known quirks.

![An organization's overview page](manual/organization.png)

### The tabs

- **Overview:** the health score, what to fix, renewals and open tickets
- **On & offboarding:** this client's checklists
- **Projects:** this client's projects
- **Configurations, Contacts, Locations and so on:** this client's assets
- **Passwords, Documents, Files:** everything saved for this client
- **Network diagram:** drawn from the links between items

### The health score

The score runs from 0 to 100 and shows how complete a client's documentation is. It is made up of:

| Part | Share |
|---|---|
| Required fields are filled in | 30 |
| The core areas are covered: contacts, locations, networks, configurations, backups and internet | 25 |
| Documents have been reviewed | 15 |
| Passwords aren't overdue for rotation | 15 |
| Nothing has expired | 15 |

Work through the **Action item** list under the score. Select an item to go straight to it.

### Export the handbook

**Export handbook** downloads the client's documentation as one Markdown file. It lists account names, but never passwords.

> **Check it before you share it.** The handbook includes quick notes, all other notes, and alarm and access instructions.

## 4. Assets

Assets are the things you look after. These types are built in:

| Type | Use it for |
|---|---|
| **Configurations** | Servers, computers, firewalls, switches, printers and other devices |
| **Contacts** | People at the client |
| **Locations** | Offices and sites |
| **Networks** | Subnets and VLANs |
| **Internet / WAN** | Internet connections |
| **Domains** | Domain names |
| **SSL Certificates** | Certificates and where they are installed |
| **Applications & Licensing** | Software, seats and renewals |
| **Backups** | What is backed up, where and how often |
| **Vendors** | Suppliers and their support details |

**To add an asset:** Open the client, choose the tab for the type, and select **Add**. Fields marked *required* count toward the health score.

![A device's page](manual/asset.png)

**Good habits**

- **Add locations and contacts first.** You can then choose them on devices.
- **Tick Primary Contact** on the client's main person. Letters are addressed to them.
- **Fill in expiry dates** for warranties, domains, certificates, licenses and contracts. They appear on the dashboard and in alerts.
- **Archive old items instead of deleting them.** Select **Edit** and tick **Archived**. The item leaves the lists and the health score but keeps its history. **Show archived** brings the list back.

**To find an asset in a long list:** Type in the **Filter** box above it.

## 5. Passwords

Saved passwords are encrypted. Every time someone views or copies one, it is recorded in the audit log. Viewers and clients can't see them.

**To save one:** Open the client, choose **Passwords**, and select **Add password**. The dice button makes a strong random password.

![A client's passwords](manual/passwords.png)

**To use one:**

- **Copy button:** copies the password without showing it.
- **Eye button:** shows it for 20 seconds.

**To set a reminder to change it:** Enter the number of days under **Rotate every**. When it's due, it appears on the dashboard and in alerts. Entering a new password starts the count again. RhinoDocs doesn't change the password on the device or service itself.

> **Keep passwords only here.** Don't put them in quick notes, documents, task notes or asset notes, where more people can read them.

## 6. Documents and the Knowledge Base

- **A client's documents** are under the **Documents** tab on the client's page.
- **The Knowledge Base** is for your own team: standards, how-tos and procedures that apply to every client. Clients can't see it.

**To write one:** Select **New document**. Start from a template if one fits, such as **Network overview**, **Backup and restore** or **Server runbook**. A preview appears next to the text as you type.

Documents use Markdown, a simple way to format text:

| Type this | To get |
|---|---|
| `## Heading` | A heading |
| `**bold**` | **bold** |
| `- item` | A bulleted list |
| `1. item` | A numbered list |
| `- [ ] task` | A checkbox |
| `[text](https://example.com)` | A link |

**On a document's page you can:**

- **Edit** it. Each change is kept, and **History** shows the earlier versions.
- **Mark reviewed** to confirm it's still right. Documents are due for review after 180 days, unless you or your administrator set a different number.
- **Share with client** to show it in the client portal.
- **Add letterhead** to put your logo and details at the top.
- **Print or save as PDF.** In the print window, choose **Save as PDF** as the printer.

## 7. Files, links and the network diagram

**Files:** Select **Add files** on an asset, a document or the client's **Files** tab. Use it for diagrams, contracts and photos of racks. Each file can be up to 25 MB, unless your administrator changed that. Clients see a file only if you select the eye next to it.

**Links between items:** On an asset, password or document, find **Related items** and select **Link**. For example, link a server to its admin password, its backup and its runbook. The link shows on both items, so you can get from one to the other.

**Network diagram:** This tab on the client's page draws itself from those links. To add a connection, select **Connect items**, choose the two items and add a label such as "port 24". The dot on a device shows its status from monitoring, if you connected a monitoring service.

## 8. Onboard a client

1. Go to **On & offboarding** and select **Start onboarding**.
2. Choose the client, or leave **New client…** selected and type the name.
3. Enter the **go-live date**, the day you take over support. Due dates are set around it.
4. Choose who leads it, then select **Start onboarding**.

The client's status becomes **Onboarding**.

![An onboarding checklist](manual/checklist.png)

**Work through the checklist**

- **Tick the box** when a task is done. RhinoDocs records who did it and when.
- **Select the pencil** to change the due date, assign the task, add notes or mark it **Not needed**.
- **Select Add task** for anything specific to this client.
- **If the go-live date moves,** select **Edit** at the top. The due dates of open tasks move with it.

**Documentation so far** on the right lists what is still missing for this client.

**Generate** makes a welcome letter, plan or form for this client. See [Letters, forms and your branding](#10-letters-forms-and-your-branding).

**When every task is done or marked as not needed,** select **Finish onboarding**. The client's status becomes **Active**.

## 9. Offboard a client

1. Go to **On & offboarding** and select **Start offboarding**.
2. Choose the client and the **last day of service**.
3. Work through the checklist as you do for an onboarding.
4. Generate the confirmation letter, the handover document and the sign-off.
5. Select **Finish offboarding**. The client's status becomes **Offboarded**.

**Still open in RhinoDocs** on the right lists portal users, integrations, shared documents and saved passwords that remain.

> **Finishing doesn't remove these for you.** Before you finish, disable the client's portal users, remove their integrations, and stop sharing their documents. Delete saved passwords once you no longer need to keep them.

If you finished too early, open the checklist under **Finished** and select **Reopen**.

## 10. Letters, forms and your branding

### Create a document

1. Open the client's onboarding or offboarding.
2. In the **Documents** box, select **Generate**.
3. Choose a document and select **Generate**.

| Onboarding | Offboarding |
|---|---|
| Welcome letter | Offboarding confirmation letter |
| Onboarding plan | Handover document |
| Information request form | Access removal record |
| Authorization letter to the previous provider | Handover receipt and sign-off |
| Onboarding sign-off | |

![A generated welcome letter](manual/letter.png)

The document is filled in with the client's details and saved under the client's documents. **Before you send it:**

- **Look for [brackets].** They mark details that are missing. Add them on the client's page and generate the document again, or select **Edit** and type them in.
- **Read it through.** The built-in documents are general starting points. Have a lawyer check any you rely on as an agreement.
- **Turn off Headers and footers** in the print window when you save the PDF. Otherwise the browser adds its own date and web address.

Saved passwords are never put into a document. Hand them over separately, by a secure method.

### Set your branding (admins)

Go to **On & offboarding → Document templates**.

1. **Your company details:** enter your name, address, phone, email and website, then select **Save details**.
2. **Branding:** choose a logo and an accent color, then select **Save branding**. A wide logo on a white or transparent background looks best. It can be up to 1 MB.

![Company details and branding](manual/branding.png)

Generated documents get the letterhead automatically, except the authorization letter, which comes from the client. To add it to any other document, open the document and select **Add letterhead**.

> **Branding changes also apply to documents you already have.** Save a PDF of anything you need to keep exactly as you sent it.

### Change the wording and the tasks (admins)

- **Document templates:** select **Edit** next to a document. Words in double braces, such as `{{client}}`, are filled in for you. **Placeholders you can use** lists them all.
- **Task lists:** each line is `days | task | details`. Days count from the go-live date or last day, so `-7` is a week before. Lines that start with `#` are section headings.

Changes apply to checklists and documents you create from then on. You can always go back to the built-in version.

## 11. Projects

Use a project for any job with several steps, such as a migration, a server replacement or an office move. For your own internal work, choose your own company as the client.

### Start a project

1. Go to **Projects** and select **New project**. You can also do it from the **Projects** tab on a client's page.
2. Choose the client and a template, or leave **Empty project** selected to add your own tasks.
3. Enter the **start date**. The template's due dates count from it.
4. Leave the **due date** empty to use the last task's date, or enter the date you agreed with the client.
5. Choose who leads it, then select **Create project**.

Templates included: Microsoft 365 migration, server replacement, firewall or network upgrade, computer refresh and office move. Check the dates and tasks against what you agreed with the client.

![A project](manual/project.png)

### Work on it

- **Tick the box** when a task is done. **Select the pencil** to change its date, assign it, add notes or mark it **Not needed**.
- **If the start date moves,** select **Edit**. The due dates of open tasks move with it. The project's own due date doesn't, so change it there too if you need to.

**Change the status** on the right:

| Status | Use it when |
|---|---|
| **Planned** | It's agreed but hasn't started |
| **In progress** | You're working on it. These also appear on the dashboard |
| **On hold** | You're waiting for something. No overdue warnings are shown or sent |
| **Completed** | Every task is done or marked as not needed |
| **Cancelled** | It won't be finished, but you want to keep a record |

Completed and cancelled projects move to **Closed** and can't be changed. Open one and select **Reopen** to continue.

**My tasks** lists every open task assigned to you, from projects, onboarding and offboarding. A task with nobody assigned belongs to whoever leads the project. Projects on hold are left out.

Clients don't see projects in the portal.

### Project templates (admins)

- **Change or add one:** go to **Projects → Templates**. Each line is `days | task | details`. Days count from the start date, so `7` is a week after it.
- **Reuse a project:** open it and select **Save as template**. Notes and owners are left out. Check the tasks for client names first.

## 12. The client portal

The portal gives a customer read-only access to their own organization. They can't see other clients or change anything.

**To give someone access (admins):**

1. Go to **Administration → Users → Add user**.
2. Set the role to **Client (portal only)** and choose their organization.
3. Send them the address and their password separately. Ask them to change the password under **Account**.

**What they see**

| They can see | They never see |
|---|---|
| The asset types you allow | Passwords, tickets and the Knowledge Base |
| Documents and files you mark as shared | Notes, quick notes and tags |
| The network diagram of those assets | Monitoring status and remote access IDs |

**To check before you invite them:** Open the client and select **Preview portal**.

**To choose which asset types all clients can see (admins):** Go to **Administration → Sign-in and portal**.

## 13. Your account

Select your name at the top right.

- **Change password:** at least 10 characters.
- **Authenticator app:** select **Set up authenticator**, scan the code with your phone, and enter the 6 digits. **Save the recovery codes** in your password manager. Each one works once if you lose your phone.
- **Language:** choose English or Spanish for your screens on that device.
- **API keys:** for scripts and automation. Copy a new key right away, because it's shown only once.

## 14. Administration

Only admins see this menu.

| Tab | What you do there |
|---|---|
| **Users** | Add people, change roles, disable accounts, reset a lost authenticator |
| **Asset types** | Add your own types, such as cameras or phone systems |
| **Integrations** | Connect services such as Microsoft 365, monitoring and backup |
| **Alerts** | Set up a daily email, Teams or Slack message |
| **Sign-in and portal** | Set up single sign-on, choose what clients can see, and set the default language |
| **API keys** | See and revoke everyone's keys |
| **Audit log** | See who signed in, viewed a password or changed something |
| **Backup** | Download an export, and see how to schedule backups |

**When someone leaves your team:**

1. Go to **Users**, select **Edit** next to their name, and untick **Account active**. This also signs them out and stops their API keys.
2. Check the **Audit log** for the passwords they viewed, and change those.

**To set up alerts:** Choose what to send and when, enter your mail server or webhook, and select **Save alerts**. Then select **Send test message** to check it arrives.

**Integrations** only read from other services and never change them. A sync never overwrites something you typed. For the steps for each service, see the [Integrations Guide](INTEGRATIONS.md).

**Backups:** Schedule them on the server as described in the [Installation Guide](INSTALL.md). Keep the vault key somewhere separate. Without it, saved passwords in a backup can't be read.

## 15. Routine checks

| How often | What to do |
|---|---|
| **Daily** | Check **Projects → My tasks**, and the dashboard for overdue tasks and renewals |
| **Weekly** | Move open projects, onboardings and offboardings forward |
| **Monthly** | Work on the clients with the lowest health scores, and change overdue passwords |
| **Quarterly** | Review documents, test a restore from backup, and check who has access under **Users** |

## 16. Fix common problems

| Problem | What to do |
|---|---|
| **A new feature is missing after an update** | Press **Ctrl+F5**. Check the version at the bottom of the menu |
| **A button is missing** | Your role may not allow it. Ask an admin |
| **I'm locked out after too many tries** | Wait 15 minutes, then try again |
| **I forgot my password** | Ask an admin to set a new one under **Administration → Users** |
| **I lost my phone** | Sign in with a recovery code, or ask an admin to select **Reset authenticator** |
| **My authenticator code is refused** | Check that your phone sets its time automatically. An admin can check the server's clock |
| **I can't finish a checklist** | Tasks are still open. Do them, or mark them **Not needed** |
| **A letter has [brackets]** | Details are missing. Add them to the client or your company details, then generate it again |
| **A letter shows the wrong logo** | An admin can change it under **On & offboarding → Document templates → Branding** |
| **The client can't see a document** | Open it and select **Share with client**. Check it with **Preview portal** |
| **An integration shows Failed** | Read the message beside it, then see the [Integrations Guide](INTEGRATIONS.md) |

---

RhinoDocs by RhinoPCTec
