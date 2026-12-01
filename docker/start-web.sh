#!/bin/sh
# How the web container starts in production (compose.prod.yaml). Each
# start, which is each update, does three things in order:
#
#   1. collectstatic  gathers the static files (CSS, JavaScript, fonts) into
#                     STATIC_ROOT with hashed, compressed copies, for
#                     WhiteNoise to serve (DJANGO_STATIC_MANIFEST)
#   2. migrate        applies any new migrations (decided 1 December 2026)
#   3. gunicorn       runs Django, listening on port 8000 inside Docker's
#                     network only; Caddy is the only thing that reaches it
#
# If step 1 or 2 fails, the container stops there and Docker restarts it:
# the site stays down rather than running against an unmigrated database.
# `docker compose -f compose.prod.yaml logs web` shows why.

# Stop at the first command that fails.
set -e

python manage.py collectstatic --noinput
python manage.py migrate --noinput

# exec: gunicorn takes over this shell's process, so Docker's stop signal
# reaches it and it shuts down cleanly.
#   --workers                 processes answering requests (GUNICORN_WORKERS
#                             in .env, 3 by default)
#   --worker-class gthread    each process answers several requests at once
#     --threads 4             with threads, and keeps reporting that it is
#                             alive while a long upload (up to 500 MB) comes in
#   --timeout 120             a process silent for two minutes is restarted
#   --forwarded-allow-ips *   trust Caddy's X-Forwarded-* headers: only Caddy
#                             can reach gunicorn (compose.prod.yaml)
#   --no-control-socket       gunicorn's control interface is not used
# No access log (decided 1 December 2026): a log of requests would record
# visitors' IP addresses, which this site never keeps.
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --worker-class gthread \
    --threads 4 \
    --timeout 120 \
    --forwarded-allow-ips "*" \
    --no-control-socket
