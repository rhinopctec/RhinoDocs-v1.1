#!/usr/bin/env bash
# RhinoDocs quick installer for a Linux Docker host. Safe to run again: it updates
# the install and never changes an existing vault key.
#
#   curl -fsSL https://raw.githubusercontent.com/rhinopctec/RhinoDocs-v1.1/main/install.sh | bash
#
# Optional settings:
#   RHINODOCS_DIR    install folder (default: ~/docker/rhinodocs)
#   RHINODOCS_PORT   port to browse to (default: 8890)
#   RHINODOCS_LANGUAGE   en or es, for a new install (default: en)
#   e.g.  curl -fsSL <url> | RHINODOCS_PORT=8891 bash
#   Para instalar en español:  curl -fsSL <url> | RHINODOCS_LANGUAGE=es bash
set -euo pipefail

REPO_URL="https://github.com/rhinopctec/RhinoDocs-v1.1.git"

say()  { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
die()  { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# Print the value of a setting in .env (empty if it is not set)
env_value() { sed -n "s/^$1=//p" .env | tail -n 1 | tr -d '\r'; }

main() {
  local dir="${RHINODOCS_DIR:-$HOME/docker/rhinodocs}" port="${RHINODOCS_PORT:-}" lang="${RHINODOCS_LANGUAGE:-}"
  local running="" owner="" host_ip="" healthy="" self=""

  # --- Checks -------------------------------------------------------------
  [ "$(uname -s)" = "Linux" ] || die "Run this on your Linux Docker host."
  command -v docker >/dev/null || die "Docker is not installed. Install it, then run this again:
  curl -fsSL https://get.docker.com | sh"
  docker info >/dev/null 2>&1 || die "Can't reach Docker. Run this as root (sudo -i), and check that Docker is running."
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is missing. Install the docker-compose-plugin package."
  if [ -n "$port" ]; then
    [[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] && [ "$port" -le 65535 ] || die "RHINODOCS_PORT must be a number from 1 to 65535."
  fi
  case "$lang" in ""|en|es) ;; *) die "RHINODOCS_LANGUAGE must be en or es." ;; esac

  # Run from inside a copy of the project: install that copy
  self="${BASH_SOURCE[0]:-}"
  if [ -z "${RHINODOCS_DIR:-}" ] && [ -f "$self" ]; then
    self="$(cd "$(dirname "$self")" && pwd -P)"
    if [ -f "$self/docker-compose.yml" ] && [ -f "$self/app/main.py" ]; then dir="$self"; else self=""; fi
  else
    self=""
  fi

  # The container name is fixed, so a second install elsewhere would collide
  if docker container inspect rhinodocs >/dev/null 2>&1; then
    owner="$(docker container inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' rhinodocs)"
    if [ "$owner" != "$(realpath -m "$dir")" ]; then
      die "RhinoDocs is already installed from: ${owner:-an unknown folder}
To update a git install, run this again with RHINODOCS_DIR set to that folder."
    fi
    running="$(docker container inspect -f '{{.State.Running}}' rhinodocs)"
  fi

  # --- Back up, then get the code -------------------------------------------
  if [ "$running" = "true" ]; then
    say "Backing up the current install"
    docker exec rhinodocs python -m app.backup </dev/null || die "Backup failed, so nothing was changed."
  fi

  if [ -n "$self" ]; then
    say "Using the copy in $dir"
  elif [ -d "$dir/.git" ]; then
    command -v git >/dev/null || die "git is not installed. On Debian or Ubuntu: apt update && apt install -y git"
    say "Updating $dir"
    git -C "$dir" pull --ff-only || die "Could not update $dir. Check for local changes with: git -C $dir status"
  elif [ -d "$dir" ] && [ -n "$(ls -A "$dir")" ]; then
    die "$dir already has files in it and is not a git copy. Set RHINODOCS_DIR to another folder."
  else
    command -v git >/dev/null || die "git is not installed. On Debian or Ubuntu: apt update && apt install -y git"
    say "Downloading RhinoDocs to $dir"
    mkdir -p "$(dirname "$dir")"
    git clone --depth 1 "$REPO_URL" "$dir"
  fi
  cd "$dir"

  # --- Settings -------------------------------------------------------------
  if [ ! -f .env ]; then
    # A new key cannot decrypt passwords saved with an old one
    if [ -n "$(docker volume ls -q --filter label=com.docker.compose.volume=rhinodocs_data)" ]; then
      die "Found existing RhinoDocs data, but no .env file in $dir.
Put your original .env (with its vault key) back in that folder, then run this again."
    fi
    say "Creating .env with a new vault key"
    (
      umask 077
      { grep -v '^RHINODOCS_SECRET_KEY=' .env.example
        printf '\nRHINODOCS_SECRET_KEY=%s\n' "$(head -c 48 /dev/urandom | base64 | tr -d '\n')"
      } > .env.new
    )
    mv .env.new .env
  else
    say "Keeping your existing .env"
    [ -n "$(env_value RHINODOCS_SECRET_KEY)" ] || warn "No vault key in .env, so RhinoDocs uses the one in its data volume. Leave it that way."
  fi
  chmod 600 .env

  if [ -n "$port" ]; then
    if grep -q '^RHINODOCS_PORT=' .env; then
      sed -i "s/^RHINODOCS_PORT=.*/RHINODOCS_PORT=$port/" .env
    else
      printf '\nRHINODOCS_PORT=%s\n' "$port" >> .env
    fi
  fi
  if [ -n "$lang" ]; then
    if grep -q '^RHINODOCS_LANGUAGE=' .env; then
      sed -i "s/^RHINODOCS_LANGUAGE=.*/RHINODOCS_LANGUAGE=$lang/" .env
    else
      printf '\nRHINODOCS_LANGUAGE=%s\n' "$lang" >> .env
    fi
  fi
  port="$(env_value RHINODOCS_PORT)"
  port="${port:-8890}"

  if [ "$running" != "true" ] && command -v ss >/dev/null && [ -n "$(ss -Hltn "sport = :$port")" ]; then
    die "Port $port is already in use. Run this again with another one, e.g. RHINODOCS_PORT=8891"
  fi

  # --- Start ----------------------------------------------------------------
  say "Building and starting RhinoDocs (the first build takes a few minutes)"
  RHINODOCS_PORT="$port" docker compose up -d --build </dev/null

  say "Waiting for RhinoDocs to answer"
  for _ in $(seq 1 30); do
    if docker exec rhinodocs python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/health', timeout=3)" </dev/null >/dev/null 2>&1; then
      healthy=1
      break
    fi
    sleep 2
  done
  if [ -z "$healthy" ]; then
    docker compose logs --tail 50 </dev/null || true
    die "RhinoDocs did not start properly. The log above should show why."
  fi

  host_ip="$(hostname -I 2>/dev/null | awk '{print $1}')" || true
  say "RhinoDocs is running: http://${host_ip:-<server-ip>}:$port"
  # Remind until the admin account exists, even if an earlier run stopped partway
  if docker exec rhinodocs python -c "import json, sys, urllib.request as u; sys.exit(not json.load(u.urlopen('http://127.0.0.1:8080/api/setup', timeout=5))['needs_setup'])" </dev/null >/dev/null 2>&1; then
    cat <<EOF

Do these two things now:
  1. Open that address and create the admin account. Until you do, anyone who
     can reach the page can create it.
  2. Save the vault key in your password manager. Without it, saved passwords
     can't be recovered. To see it:
       grep SECRET_KEY $dir/.env
EOF
  fi
}

# Everything is in main() so a partly downloaded script does nothing
main "$@"
