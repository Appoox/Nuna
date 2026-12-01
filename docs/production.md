# Running the site in production

How നുണയുഗം runs on the server: the first start, the update command,
backups, restoring them, and everyday tasks. Development on your own machine
is in the README. What was decided and why is in `docs/spec.md`, section 4d.

Everything runs in Docker Compose from `compose.prod.yaml`, in the folder
the repository was cloned into (`~/Nuna` below; use your own path):

| Service | What it does |
| --- | --- |
| `caddy` | The web server on ports 80 and 443. Gets and renews the HTTPS certificates by itself, sends `http://` and `www.` to `https://nunayugam.com`, and serves uploaded files. Writes no access log. |
| `web` | Django under gunicorn. At each start it collects the static files and applies new migrations. Only Caddy can reach it. |
| `worker` | The background worker: analytics' nightly job and the Wayback captures. |
| `db` | PostgreSQL 18. Only the other services can reach it. |
| `backup` | Every night at 02:30 India time: the database and the uploaded files to your Google Drive. |

**Never run the development setup on the server** (`docker compose up`
without `-f compose.prod.yaml`): it would put Django's development server on
port 8000, open to the internet, because the server has no firewall in front
of it (decided 1 December 2026 to skip one for now).

## Before the first start

- **DNS.** In Cloudflare, `nunayugam.com` and `www.nunayugam.com` each have
  an A record (the server's IPv4 address) and an AAAA record (its IPv6
  address), all set to **DNS only** (grey cloud), not proxied.
- **Docker** with Docker Compose is installed on the server.
- Ports **80 and 443** are free: nothing else on the server listens on them.

## First start

From the cloned repository on the server:

```sh
cd ~/Nuna
git pull

# Keep your current .env (it has the Wayback keys) outside the repository,
# then start a new one from the production template.
cp .env ~/env-before-production
cp .env.production.example .env

# Make the two secrets here on the server; they never leave it.
sed -i "s|^DJANGO_SECRET_KEY=$|DJANGO_SECRET_KEY=$(openssl rand -hex 40)|" .env
sed -i "s|^POSTGRES_PASSWORD=$|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" .env

# Put in the two Wayback keys from ~/env-before-production (and check the rest).
nano .env

# Build and start everything.
docker compose -f compose.prod.yaml up -d --build

# Your admin login.
docker compose -f compose.prod.yaml exec web python manage.py createsuperuser
```

The first start takes a few minutes (building the image), and Caddy needs up
to a minute more for the first certificates. Then:

1. Open <https://nunayugam.com/> and <https://nunayugam.com/admin/>.
2. In the admin, **Settings › Sites**: edit the site and set **Hostname** to
   `nunayugam.com` and **Port** to `443`. Wagtail uses it for the admin's
   "View live" links, which otherwise point at `localhost`.
3. **Background jobs** should say the worker is running.

The database starts empty: what you entered on your own machine is not
copied across.

## Updating

After you apply and push a new patch, update the server with one command.
It fetches the new code, rebuilds the image, and restarts what changed; the
web container applies new migrations as it starts:

```sh
cd ~/Nuna && git pull && docker compose -f compose.prod.yaml up -d --build
```

While `web` restarts (a few seconds), visitors get an error page from
Caddy.

## Backups to Google Drive

Every night at 02:30 India time the `backup` service copies to your Google
Drive, in the folder `nunayugam-backups`:

- `database/`: a dump of the whole database, named by date. Dumps older than
  30 days are removed (`BACKUP_KEEP_DAYS` in `.env`).
- `media/`: the uploaded files. Only new files are sent, and nothing is ever
  removed there.

`.env` itself is not backed up, as it holds the secrets: keep a copy of it
somewhere safe yourself (a password manager, for example).

### Connecting Google Drive (once)

rclone, the tool that copies to Google Drive, needs your permission once.
The server has no browser, so the Google sign-in happens on your own
computer:

1. On your own computer, install rclone from <https://rclone.org/downloads/>.
2. On the server, start rclone's setup inside the backup container:
   ```sh
   docker compose -f compose.prod.yaml run --rm backup rclone config
   ```
   Answer: `n` (new remote); name `gdrive`; storage type `drive` (Google
   Drive); leave client_id and client_secret empty; scope
   **`drive.file`** (rclone can then see only the files it creates, not the
   rest of your Drive); leave service_account_file empty; advanced config
   `n`; **auto config `n`**.
3. rclone then prints a command beginning `rclone authorize "drive"`. Run
   that whole command on your own computer: a browser opens, you sign in to
   Google and allow access, and your computer prints a token.
4. Paste the token back into the server's rclone prompt. Shared drive: `n`.
   Keep the remote: `y`. Quit: `q`.
5. Try a backup now:
   ```sh
   docker compose -f compose.prod.yaml run --rm backup now
   ```
   It ends with `Backup …: done`, and the folder `nunayugam-backups`
   appears in your Google Drive.

The connection is kept on the `rclone-config` volume on the server.

### Checking that backups run

```sh
docker compose -f compose.prod.yaml logs --tail 20 backup
```

shows when the next backup is due and how the last one went. A failed night
prints `Backup FAILED`, and the next night tries again.

## Restoring a backup

**The database.** Copy the dump you want from Google Drive into the backup
container and restore it over the current database. This replaces
everything in the database.

```sh
docker compose -f compose.prod.yaml stop web worker
docker compose -f compose.prod.yaml run --rm --entrypoint sh backup -c '
  rclone copy "$BACKUP_REMOTE/database/nunayugam-2026-12-01_0230.dump" /tmp/ &&
  PGPASSWORD="$POSTGRES_PASSWORD" pg_restore --host db --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" --clean --if-exists --no-owner /tmp/nunayugam-2026-12-01_0230.dump'
docker compose -f compose.prod.yaml start web worker
```

(Use the dump's real name: `rclone ls "$BACKUP_REMOTE/database"` inside the
same container lists them.)

**The uploaded files.** The backup service sees them read-only, so the
volume is mounted a second time, writable, at `/restore`, for this one run:

```sh
docker compose -f compose.prod.yaml run --rm --no-deps \
  -v nunayugam_media-data:/restore --entrypoint sh backup -c \
  'rclone copy "$BACKUP_REMOTE/media" /restore'
```

## Everyday tasks

```sh
# What is running, and is it healthy?
docker compose -f compose.prod.yaml ps

# The last lines of a service's output (web, worker, caddy, backup, db).
docker compose -f compose.prod.yaml logs --tail 50 web

# A forgotten admin password (the site sends no email, so there is no reset
# link): set a new one.
docker compose -f compose.prod.yaml exec web python manage.py changepassword <username>

# Wayback copies for sources entered before the keys were in .env.
docker compose -f compose.prod.yaml exec web python manage.py wayback_capture_missing

# Stop everything, or start it again. The data stays on the volumes.
docker compose -f compose.prod.yaml down
docker compose -f compose.prod.yaml up -d
```

`docker compose -f compose.prod.yaml down -v` would also delete the volumes,
which means the database and every uploaded file. Do not use `-v` on the
server.

## Things to know

- **The database password** in `.env` is used only when the database is
  first created. Changing it later in `.env` alone breaks the connection:
  change it in PostgreSQL first (`ALTER USER … PASSWORD …` in `psql`).
- **Certificates** are Caddy's business: it renews them by itself, and
  keeps them on the `caddy-data` volume. If the site shows no padlock after
  a few minutes, `docker compose -f compose.prod.yaml logs caddy` says why.
- **IPv6.** With AAAA records, Let's Encrypt may check the site over IPv6.
  Docker normally answers its published ports (80, 443) on IPv6 as well;
  `curl -6 -sI https://nunayugam.com` on the server should print a
  `HTTP/2 200` line. If it does not, and the certificate fails, remove the
  two AAAA records in Cloudflare: the site then works over IPv4 only.
- **Logs** of each service are kept to five files of 10 MB each.
- **Analytics.** Nothing on the server records a visitor's IP address:
  neither Caddy nor gunicorn writes an access log.
