# CLAUDE.md

Instructions for Claude Code in this repository. They carry over decisions the
owner made while the project was designed in a chat.

**Read `docs/spec.md` before changing any model, admin screen, rule or API.**
It is the agreed specification. It also lists what is parked, what is still
undecided, and what must be asked before each remaining step.

## The project

- A fact-check tracker: statements by the current Kerala government that are
  false, misleading or unsupported, the evidence for each, and government
  actions that contradict a statement. A personal project.
- The site's name is നുണയുഗം (Nunayugam), decided on 29 November 2026. The
  site writes it in Malayalam letters (`website/labels.py`). Invent no other
  names.
- The public front end follows the owner's mock-up (v4). It was built in
  patch 0007 as the `website` app, on the owner's request of 29 November
  2026.
- The site's own analytics, taken from the Simple Law website at its first
  level only (no consent banner, no cookie, the IP address never read), and
  the Django-Q2 worker came in patch 0008 as the `analytics` app, on the
  owner's request of 29 November 2026.
- The automatic Wayback capture of sources, and the admin's "Background
  jobs" screen (the `jobs` app), came in patch 0009 (decided 29 November to
  1 December 2026). There is no sample-data step (decided 1 December 2026).
- The production setup came in patch 0010, before the API, on the owner's
  request of 1 December 2026: the site is to run at https://nunayugam.com on
  the owner's Hetzner server (`compose.prod.yaml`, `docs/production.md`).
  The API is the one step left.

## Working rules (the owner's standing decisions)

1. **Never assume.** If something is undecided or ambiguous, ask, and let the
   owner decide. Give a recommendation when asked or when it helps, but do not
   act on it until it is chosen. This applies to design, tooling and naming.
2. **Never commit and never push.** A cloud session normally ends by pushing
   a branch to GitHub: do not do that here, and do not open pull requests.
   Deliver every change as a `.patch` file attached to your chat reply
   (procedure below). The owner downloads it, applies it, tests, commits and
   pushes.
3. **One step at a time.** After delivering a patch, stop. Start the next step
   only when the owner says the previous patch is applied and has passed.
4. **Every patch comes with a test checklist** the owner can tick off: exact
   commands, and what to look for in the admin. Make it interactive: publish
   it as a private Artifact page with a tick box for each step, a copy button
   for each command, and the ticks remembered in the owner's browser. Give
   its link in the chat reply, with a short summary of the steps. If the
   session cannot publish an Artifact, put the checklist in the chat reply as
   a Markdown task list (`- [ ]`) and say so.
5. **Comment all code**, including configuration files, migrations and tests.
   **Never remove existing comments**; update them when the code changes.
6. **Report honestly.** Say what you verified and what you could not. List
   every choice you made that the owner did not decide.
7. **Earlier decisions are open to challenge.** When reviewing a plan or a
   design, raise concerns about any decision, old or new, then let the owner
   decide. Never silently work around a decision.
8. **Wording.** Fields and exports say "statement". Never "lie", never
   "claim". The ratings are False, Misleading and Unsupported.

## Delivering a patch

The owner runs Claude Code in the browser. The session works in its own
clone of the GitHub repository, so nothing here touches the owner's machine.

The owner pushes to GitHub before each new chat, not between patches. So:

- **At the start of a chat** the clone is the owner's latest work. The first
  patch of the chat is the difference from `HEAD`.
- **Within a chat, patches are progressive.** Each patch builds on the one
  before it and holds only what is new since that patch. Never build a later
  patch against the untouched repository, and never reset the clone between
  patches: the owner applies them in order on their own machine.

Steps for every patch:

1. Make the change and run the tests in the session (see Commands).
2. Stage everything: `git add -A`.
3. Write the patch to a file outside the repository:
   `git diff --cached --binary <baseline> > /tmp/NNNN-short-name.patch`.
   `<baseline>` is `HEAD` for the first patch of the chat. For every later
   patch it is the tree id recorded in step 6 for the previous patch.
4. Check the patch the way the owner will use it. Keep one clean copy per
   chat, made once with `git worktree add --detach /tmp/check HEAD`.
   `git -C /tmp/check apply --check <patch>` must print nothing. Then apply
   the patch there, so the copy always matches what the owner has after
   applying every patch of this chat in order.
5. Attach the `.patch` file to your reply, so the owner can download it from
   the chat. If the session has no way to attach a file, stop and tell the
   owner. Never push a branch, open a pull request or add the patch to the
   repository as a substitute. Publish the interactive test checklist
   (working rule 4) and link it in the same reply.
6. Record the new baseline: `git write-tree` prints the id of the staged
   tree. It marks "everything delivered so far" without making a commit.
7. Number patches in order, continuing across chats from the last one listed
   under Build plan.
8. If the owner reports a problem with a delivered patch, ask whether to
   reissue that patch or to send a follow-up patch on top of it.

## Commands

Development runs entirely in Docker Compose. There is no Caddy locally.
Cloud sessions have Docker and Docker Compose, so the same commands run
there, with PostgreSQL 18 from `compose.yaml`, once the start-up steps
under "Cloud session start-up" below have been done.

```sh
cp .env.example .env                                     # first time only
docker compose build                                     # after dependency changes
docker compose run --rm web python manage.py migrate     # apply migrations
docker compose run --rm web python manage.py test        # run the tests
docker compose run --rm web python manage.py makemigrations --check --dry-run
docker compose up                                        # http://localhost:8000/admin/, and the worker
docker compose logs -f worker                            # the background worker's output
docker compose run --rm web python manage.py analytics_nightly   # analytics' nightly job, by hand
docker compose run --rm web python manage.py wayback_capture_missing   # Wayback copies for older sources
```

Production has its own Compose file and instructions: `compose.prod.yaml`
and `docs/production.md`. Never run `compose.yaml` on the server. To try the
production setup in a cloud session, build it with the same kind of
override (`web` and `worker` on the session's base image) and set
`SITE_DOMAIN=localhost`: Caddy then uses its own test certificates.

The Wayback job needs the Internet Archive's keys in `.env`
(`WAYBACK_ACCESS_KEY`, `WAYBACK_SECRET_KEY`). Never put real keys in the
chat, in `.env.example` or in a patch. Tests never call the Archive.

Dependencies are managed with uv: edit `pyproject.toml`, run `uv lock`,
rebuild the image, and include both files in the patch. Run `uv lock` with
the uv in the image (`docker compose run --rm web uv lock`): an older uv
writes an older lock format.

### Cloud session start-up

A cloud session needs two things before the commands above work. Docker is
installed but its daemon is not running, and programs inside a container do
not trust the session's network certificate, so the image build fails at
`pip install uv`. Run this once at the start of a chat, from the repository.
Nothing here changes the repository, and none of it belongs in a patch.

```sh
S=/tmp/session-docker    # helper files, kept outside the repository
mkdir -p "$S"

# 1. Start the Docker daemon, unless it is already answering. The daemon
#    stops whenever the session's worker restarts: run this line again then.
#    The old process-ID files have to go first, or it refuses to start.
docker info >/dev/null 2>&1 || { rm -f /var/run/docker.pid /var/run/docker/containerd/containerd.pid; (nohup dockerd > "$S/dockerd.log" 2>&1 &); }
# Wait until `docker info` answers (a few seconds) before going on.

# 2. Make a base image that trusts the session's certificate.
cp /root/.ccr/ca-bundle.crt "$S/"
cat > "$S/Dockerfile" <<'EOF'
FROM python:3.13-slim
COPY ca-bundle.crt /etc/ssl/certs/session-ca-bundle.crt
ENV SSL_CERT_FILE=/etc/ssl/certs/session-ca-bundle.crt \
    PIP_CERT=/etc/ssl/certs/session-ca-bundle.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/session-ca-bundle.crt
EOF
docker build -t session-python-ca:3.13-slim "$S"

# 3. Build the project's unchanged Dockerfile on that base image, through a
#    Compose override that also stays outside the repository. Both services
#    that build the image, `web` and the worker, need it.
cat > "$S/compose.yaml" <<'EOF'
services:
  web:
    build:
      additional_contexts:
        - python:3.13-slim=docker-image://session-python-ca:3.13-slim
  worker:
    build:
      additional_contexts:
        - python:3.13-slim=docker-image://session-python-ca:3.13-slim
EOF
cp -n .env.example .env
docker compose -f compose.yaml -f "$S/compose.yaml" build
```

After that the plain commands work: `docker compose run --rm web ...`. Use
the two `-f` options again whenever the image has to be rebuilt.

## Stack (decided)

- Python 3.13, Django 5.2 LTS, Wagtail 7.4 LTS, PostgreSQL 18.
- uv with `pyproject.toml` and `uv.lock`.
- One settings file, `config/settings.py`, driven by environment variables.
- Apps beside `config`: `entries`, `evidence`, `website` (the public site,
  added on 29 November 2026), `analytics` (added the same day), `jobs` (the
  "Background jobs" screen, added on 1 December 2026) and `api` (still to
  come).
- Django-Q2 for the background worker, with its queue in PostgreSQL. It runs
  as the `worker` service in `compose.yaml` (set up in patch 0008); its
  schedules are created by migrations. Its live status is kept in the shared
  "worker" cache, a database table (`CACHES` in `config/settings.py`), so
  the admin can show it.
- Django REST Framework for the read-only API.
- Production (patch 0010): Caddy in front with automatic HTTPS, Django
  under gunicorn, static files through WhiteNoise, nightly backups to the
  owner's Google Drive with rclone. Its switches are set in
  `compose.prod.yaml`, never in `.env`.
- Tests use Django's own test runner.
- Uploaded files stay on the server's disk for now.
- `evidence` imports from `entries` (its citations will point at fact sheets
  and actions). `entries` never imports from `evidence`.
- `website` imports from both; neither imports from it. The admin's preview
  of an entry finds its public page through `entries/previews.py`, where the
  website registers it at start-up.
- `analytics` imports from none of the other apps. The website's base
  template loads its tag (`{% analytics_script language=ui_lang %}`).
- `jobs` imports from none of the other apps: it reads Django-Q2's records.
- The public site is Django templates drawn on the server, one hand-written
  CSS file and a little plain JavaScript, with no build step and no npm. Its
  fonts are served from the site itself (decided 29 November 2026).

## Conventions already in the code

- Models are split into modules inside `<app>/models/` and re-exported from
  `<app>/models/__init__.py`.
- Wagtail admin screens are `SnippetViewSet` classes in `<app>/wagtail_hooks.py`
  with `add_to_admin_menu = True`. Every model gets its own main-menu item.
  Menu order: Fact sheets 110, Actions 120, Sources 130, Speakers 140, Topics 150,
  Public IDs 160 (a Wagtail setting, moved from the Settings menu),
  Analytics 170 (the dashboard, not a model), Background jobs 180 (the
  worker's screen, not a model). Wagtail pages stay under "Pages".
- Bilingual text is a pair of fields, `<name>_en` and `<name>_ml`.
  `entries.models.lookups.BilingualName` shows the pattern for names.
- Tests live in `<app>/tests/test_*.py`. Admin screens are tested through the
  Django test client as a superuser.
- Generated migrations get a short comment at the top saying what they do.
- Settings are read with the `env`, `env_bool` and `env_list` helpers, and
  every variable is documented in `.env.example`.
- Choice lists used by more than one app (`Language`, `DatePrecision`) are in
  `entries/choices.py`. A date with a precision is stored as typed and written
  out with `format_partial_date` from the same module.
- Inline children (`Orderable` with a `ParentalKey`) list their form fields
  in their own `panels`; the parent only names the `InlinePanel`.
- Tests that upload files send them to a temporary folder: see
  `TemporaryMediaMixin` in `evidence/tests/test_sources.py` (and its copy in
  `entries/tests/utils.py`, as `entries` never imports from `evidence`, tests
  included).
- Covers: a model gets the optional cover by inheriting
  `entries.models.covers.Cover` and adding `cover_panel()` as the last item
  of its `panels`.
- Entries (`entries.models.Entry`) are snippets with drafts, versions and
  preview. Their publishing rules live in `publishing_errors()`, which the
  admin's `EntryChecksMixin` (in `entries/wagtail_hooks.py`) runs when
  Publish is pressed. Rules that hold for every save live in `clean()`, or in
  `saving_errors()` when they involve the inline rows, which the same mixin
  runs on every save. Deletion and unpublishing are refused in
  `entries/protection.py`, the model and the admin hooks.
- Tests that need both apps, such as fact sheets with their citations, live
  in `evidence/tests/`.
- Public site (`website`): the pages of entries, the lists, search and the
  language switch are Django views (`website/views.py`, addresses in
  `website/urls.py`). What a page shows is worked out in Python
  (`entry_pages.py`, `presenters.py`, `home.py`, `queries.py`), so the
  templates stay simple. The home page, "How we check", "About this site"
  and "Corrections" are Wagtail pages (`website/models/pages.py`), created
  with their text by migration `website/0002`.
- Every word of the public interface is in `website/labels.py`, as
  (English, Malayalam). Malayalam the owner has not supplied stays `None`
  and English is shown instead: never write Malayalam for it. Templates use
  `{% t "key" %}` (see `website/templatetags/website.py`).
- The admin's preview of a fact sheet or an action opens on the public page;
  its "Plain record" view is the older plain preview (`?mode=plain`).
- Website tests make their entries with `website/tests/utils.py`.
- Analytics (`analytics`): a public page is counted when its template renders
  `{% analytics_script %}`, which `website/base.html` does for every page.
  The app never reads the IP address (a test fails if its code names the
  headers that carry it) and sets no cookie. Its dashboard is for superusers
  only. `analytics/README.md` says what was taken from Simple Law and what was
  left out; "Dnnn" numbers in its CSS, JavaScript and README files are Simple
  Law's decisions, not Nuna's.
- The Wayback job (`evidence/wayback.py`): an automatic saved copy is marked
  by a non-empty `requested_url`. The worker only ever updates such a copy
  or adds a new one; on the source's form an automatic copy's own fields are
  read-only (`evidence/panels.py`), so a form opened before the worker
  finished cannot undo its work. Tests replace the Archive with a fake
  (`evidence/tests/test_wayback.py`).

## Build plan

Delivered so far:

- `0001` project scaffold
- `0002` speakers and topics
- `0003` this handoff
- `0004` sources and saved copies (`evidence` app)
- `0005` fact sheets with their citations and corrections, public IDs, and
  covers on fact sheets, sources, speakers and topics
- `0006` actions with their citations, corrections and cover
- `0007` the public website (front end) from the mock-up, the site's name,
  and the chart on fact sheets
- `0008` analytics (Simple Law's, first level only) and the Django-Q2 worker
- `0009` the Wayback capture job, the "Background jobs" screen (`jobs` app),
  and the project renamed `nunayugam` in `pyproject.toml`
- `0010` production setup (step 11, built before step 10 on the owner's
  request): `compose.prod.yaml`, Caddy, gunicorn, WhiteNoise, backups,
  `docs/production.md`

Remaining. One patch. Ask the questions listed for the step in
`docs/spec.md` before building it.

10. The public API and bulk downloads (`api` app); then the site's download
    links ("Download the data", "Download this list") can be added

(The front end took number 7 and analytics number 8, so the later steps
moved up by two; sample data was dropped on 1 December 2026; production
came before the API.)
