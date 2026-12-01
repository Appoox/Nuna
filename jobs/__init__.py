"""
The background worker in the admin (docs/spec.md, section 4c).

"Background jobs", for superusers: whether the worker is running, its
schedules (with "Run now"), the tasks waiting, and the last 100 finished
tasks (with "Try again" on a failed one). The worker itself, Django-Q2, is
configured in config/settings.py (Q_CLUSTER) and runs as the `worker`
service in compose.yaml. This app also creates the shared cache table
where the worker writes its live status (migration 0001).

Added on 1 December 2026, on the owner's request. It imports from none of
the other apps.
"""
