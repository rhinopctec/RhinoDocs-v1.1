# RhinoDocs Installation Guide

[Español](INSTALACION.md)

Anything in `<angle brackets>` is a value you replace with your own.

## Before you start

| What you need | How to check |
|---|---|
| A Linux server with Docker (Ubuntu or Debian recommended, 2 GB RAM, 5 GB free disk) | `docker compose version` prints v2 or newer |
| git | `git --version` prints a version |
| Root access, or a user in the `docker` group | `docker info` runs without an error |
| Port 8890 free | `ss -tlnp \| grep 8890` prints nothing |

To install what's missing: `curl -fsSL https://get.docker.com | sh` for Docker, and `apt update && apt install -y git` for git.

## Step 1: Install

```bash
curl -fsSL https://raw.githubusercontent.com/rhinopctec/RhinoDocs-v1.1/main/install.sh | bash
```

If port 8890 is taken, end the command with `| RHINODOCS_PORT=8891 bash`, and use that port below.

RhinoDocs is installed in `~/docker/rhinodocs`. For root, that is `/root/docker/rhinodocs`. Run every command below from that folder.

## Step 2: Save the vault key

The vault key encrypts every password stored in RhinoDocs. **If you lose it, those passwords are gone for good.**

```bash
grep SECRET_KEY .env
```

Save it in your password manager, and keep a second copy offline.

## Step 3: Create the admin account

Do this right away. Until you do, anyone who can reach the page can create it.

1. Open `http://<server-ip>:8890`.
2. Enter your name, email and a password of at least 10 characters.
3. Create your own company as an organization with type **Internal**, then each client with type **Client**.

Add other technicians under **Administration → Users**. Editors can see passwords; viewers cannot. The **Client** role gives a customer read-only access to their own organization.

To also require a code from your phone at sign-in, go to **Account → Authenticator app** and select **Set up authenticator**. Save the recovery codes it gives you.

To sign in with Microsoft Entra ID or Keycloak, see [Single sign-on](../README.md#single-sign-on).

## Step 4: Publish through Cloudflare Zero Trust (optional)

1. In the Zero Trust dashboard, add a public hostname to your tunnel: type `HTTP`, URL `<server-ip>:8890`.
2. Add a self-hosted Access application for that hostname, and allow only your team's email addresses, plus any clients who use the portal. Don't skip this.
3. Set `RHINODOCS_COOKIE_SECURE=true` in `.env`, then run `docker compose up -d`.

From then on, sign in through the HTTPS address. The plain `http://` address no longer keeps you signed in.

## Step 5: Nightly backups

Test a backup, then create a folder for the copies:

```bash
docker compose exec rhinodocs python -m app.backup
mkdir -p /root/rhinodocs-backups
```

Run `crontab -e` and add this as one line:

```cron
15 2 * * * cd /root/docker/rhinodocs && docker compose exec -T rhinodocs python -m app.backup && docker cp rhinodocs:/data/backups/. /root/rhinodocs-backups/
```

Include `/root/rhinodocs-backups` in your offsite backup. These backups don't contain the vault key from `.env`, so a restore also needs the copy you saved in Step 2.

## Step 6: Snipe-IT and TacticalRMM (optional)

1. Create an API key in each system. For TacticalRMM, use the **API** address, not the web address.
2. Fill in `SNIPEIT_URL`, `SNIPEIT_TOKEN`, `TRMM_URL` and `TRMM_API_KEY` in `.env`.
3. Run `docker compose up -d`.
4. Go to **Administration → Integrations** and select **Sync now**.

For Microsoft 365, Proxmox, UniFi, Wazuh and the other services, see the [Integrations Guide](INTEGRATIONS.md).

## Everyday commands

| Task | Command |
|---|---|
| Check that it's running | `docker compose ps` |
| Read the log | `docker compose logs --tail 50` |
| Apply changes to `.env` | `docker compose up -d` |
| Stop (keeps data) | `docker compose down` |
| Update | Run the install command from Step 1 again. For a zip install, see [below](#updating-an-install-made-from-the-zip-file). |

`docker compose down -v` **permanently erases all data**, including every saved password.

## Updating an install made from the zip file

The install command only updates copies made with git. Convert a zip install once, from its folder (usually `/root/docker/rhinodocs`):

```bash
docker compose exec rhinodocs python -m app.backup
git init -b main
git remote add origin https://github.com/rhinopctec/RhinoDocs-v1.1.git
git fetch origin
git reset --hard origin/main
git branch -u origin/main
docker compose up -d --build
```

Your data and `.env` are kept, but changes you made to `docker-compose.yml` are replaced. The port becomes 8890. To use another one, set `RHINODOCS_PORT` in `.env` before the last command. If you use a Cloudflare tunnel, update its port too.

From then on, use the install command from Step 1.

## Reset a forgotten admin password

Another admin can set a new one under **Administration → Users**. If you are the only admin, run this with your email. It asks for the new password, which must have at least 10 characters:

```bash
docker compose exec rhinodocs python -c "import sys, getpass; from app.core import SessionLocal, User, hash_pw; db = SessionLocal(); u = db.query(User).filter_by(email=sys.argv[1].lower()).first() or sys.exit('No user with that email'); p = getpass.getpass('New password: '); len(p) >= 10 or sys.exit('Use at least 10 characters'); u.pw_hash = hash_pw(p); db.commit(); print('Password changed')" <your-email>
```

## Troubleshooting

| Problem | Fix |
|---|---|
| The container keeps restarting | Check the log. It is often a typo in `.env`, such as spaces around `=`. |
| The page won't open from another PC | Allow the port in the server's firewall, e.g. `ufw allow 8890/tcp`. |
| Sign-in returns to the sign-in page | `RHINODOCS_COOKIE_SECURE=true` needs HTTPS. Use the HTTPS address, or set it to `false`. |
| "permission denied" for `docker.sock` | Run `sudo -i`, go back to the RhinoDocs folder and try again. |
| The build stops with a pip or download error | The server can't reach the internet. Test with `ping -c 3 pypi.org`, then fix DNS or the proxy. |
| "Too many failed attempts" | Wait 15 minutes. |
| Authenticator codes are always rejected | The server clock is probably wrong. Check it with `timedatectl`. |
| Lost phone and recovery codes | Ask an admin to reset it under Administration → Users. If you are the only admin, run `docker compose exec rhinodocs python -m app.reset_authenticator <your-email>`. |
| Passwords show "cannot decrypt" | The vault key changed. Put the original back in `.env`, then run `docker compose up -d`. |
| Sync reports HTTP 401 or 403 | The API key is wrong or lacks permission. Create a new one. |
| Sync reports a certificate error | For a self-signed certificate, set `SNIPEIT_VERIFY_TLS=false` or `TRMM_VERIFY_TLS=false`. |
