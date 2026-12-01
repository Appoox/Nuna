# നുണയുഗം (Nunayugam)

A tracker of false, misleading and unsupported statements by a government,
with the evidence behind each one, in English and Malayalam. Built with
Django 5.2 and Wagtail 7.4 on PostgreSQL 18.

So far it holds the project scaffold, the first two lists (speakers and
topics), sources with their saved copies, fact sheets and actions with their
citations, corrections and public IDs, and the public website: the home page,
a page for every fact sheet and action, the lists with search and filters,
and the editable pages. Fact sheets, actions, sources, speakers and topics
can each have a cover image and video. The site measures its own readers
(no cookie, no IP address) and shows the figures in the admin under
Analytics, for superusers. A background worker runs the nightly analytics
job and saves each source's page to the Wayback Machine; its work is shown
under Background jobs, for superusers. The production setup is in
`compose.prod.yaml`, explained in [docs/production.md](docs/production.md).
The public API arrives in a later change.

## Requirements

- Docker with Docker Compose
- [uv](https://docs.astral.sh/uv/), only when you change dependencies

## First run

```sh
cp .env.example .env                                           # local settings
docker compose build                                           # build the image
docker compose run --rm web python manage.py migrate           # create the tables
docker compose run --rm web python manage.py createsuperuser   # your admin login
docker compose up                                              # start Postgres, Django and the worker
```

Then open <http://localhost:8000/admin/> and log in. The public site is at
<http://localhost:8000/>.

Saving a source asks the Wayback Machine for a copy only when the Internet
Archive's two keys are in `.env` (`WAYBACK_ACCESS_KEY`, `WAYBACK_SECRET_KEY`,
from <https://archive.org/account/s3.php>). Without them, everything else
works and no copy is asked for.

## Everyday commands

```sh
docker compose up                                        # start (Ctrl+C stops)
docker compose down                                      # stop and remove the containers
docker compose run --rm web python manage.py test        # run the tests
docker compose run --rm web python manage.py migrate     # apply new migrations
docker compose logs -f web                               # follow Django's output
docker compose logs -f worker                            # follow the background worker's output
```

Code edits reload the development server automatically. Rebuild the image
(`docker compose build`) only after `pyproject.toml` or `uv.lock` change.

## Layout

| Path | What it is |
| --- | --- |
| `config/` | Project settings, URL routes and the server entry point |
| `entries/` | Speakers, topics, fact sheets, actions, corrections, covers and the public ID letters |
| `evidence/` | Sources, their saved copies (and the job that asks the Wayback Machine for them), and citations |
| `website/` | The public site: its pages, templates, styles, fonts and interface words |
| `analytics/` | The site's own analytics: what is recorded, the nightly job, and the dashboard in the admin |
| `jobs/` | The background worker's "Background jobs" screen in the admin, and the shared cache it reads |
| `manage.py` | Django's command-line tool |
| `pyproject.toml`, `uv.lock` | Dependencies and their exact pinned versions |
| `Dockerfile`, `compose.yaml` | The development environment (the Dockerfile also builds the production image) |
| `compose.prod.yaml`, `docker/`, `.env.production.example` | The production setup: gunicorn, Caddy, the worker and nightly backups; see `docs/production.md` |
| `.env.example` | Every setting the project reads, with development values |
| `docs/spec.md` | The agreed specification: data model, rules and open questions |
| `docs/production.md` | Running the site on the server: first start, updates, backups, restoring |
| `CLAUDE.md` | Working rules and build plan for Claude Code |

## Changing dependencies

Edit `pyproject.toml`, run `uv lock`, then `docker compose build`.
Commit `pyproject.toml` and `uv.lock` together.

## Data

The database and uploaded files live in Docker volumes, so they survive
`docker compose down`. To wipe them and start again: `docker compose down -v`.
