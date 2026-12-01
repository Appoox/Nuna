"""
What the "Background jobs" screen shows, worked out in Python so the
template stays simple (docs/spec.md, section 4c).

All of it is read from Django-Q2's own records:

  the worker     its live status, which it writes to the shared "worker"
                 cache every half second and which expires after three
                 seconds: no entry means it is not running
  schedules      Django-Q2's Schedule rows, made by migrations
  waiting        the queue (OrmQ rows): tasks handed to the worker
  finished       the last 100 finished tasks (Task rows), successful and
                 failed. Django-Q2 keeps the last 250 successful ones
                 (`save_limit`) and every failure; schedules that do not
                 record a successful run (the Wayback job's) are left out
                 of it unless they fail.

And the two things the screen can do: run a schedule's job now, and try a
failed task again. Both hand a new task to the worker; neither changes the
schedule or removes the failure's record.
"""

import ast

from django.utils import timezone
from django_q.humanhash import humanize
from django_q.models import OrmQ, Schedule, Task
from django_q.status import Stat
from django_q.tasks import async_task

# How many finished tasks the screen lists.
RECENT_LIMIT = 100
# How many waiting tasks it lists (the count covers all of them).
WAITING_LIMIT = 100


def worker_status():
    """
    One entry per running worker (Django-Q2 calls it a cluster), newest
    heartbeat first; an empty list when none is running.
    """
    clusters = []
    for stat in Stat.get_all():
        clusters.append(
            {
                "name": humanize(stat.cluster_id.hex),
                "host": stat.host,
                "status": str(stat.status),
                "processes": len(stat.workers),
                "since": stat.tob,
                "seen": stat.timestamp,
                "restarts": stat.reincarnations,
            }
        )
    clusters.sort(key=lambda cluster: cluster["seen"], reverse=True)
    return clusters


def how_often(schedule):
    """A schedule's interval in words, for example "Every minute" or "Daily"."""
    if schedule.schedule_type == Schedule.MINUTES:
        minutes = schedule.minutes or 1
        return "Every minute" if minutes == 1 else f"Every {minutes} minutes"
    if schedule.schedule_type == Schedule.CRON:
        return f"Cron: {schedule.cron}"
    return schedule.get_schedule_type_display()


def schedule_options(schedule):
    """
    A schedule's arguments and keyword arguments, read the way Django-Q2's
    scheduler reads them (django_q/scheduler.py), so "Run now" runs exactly
    what the schedule would.
    """
    args = ()
    kwargs = {}
    if schedule.args:
        try:
            args = ast.literal_eval(schedule.args)
        except (SyntaxError, ValueError):
            args = ()
        # A single value is not read as a tuple.
        if not isinstance(args, tuple):
            args = (args,)
    if schedule.kwargs:
        try:
            parsed = ast.parse(f"f({schedule.kwargs})").body[0].value.keywords
            kwargs = {keyword.arg: ast.literal_eval(keyword.value) for keyword in parsed}
        except (SyntaxError, ValueError, AttributeError, IndexError):
            kwargs = {}
    return args, kwargs


def records_successes(schedule):
    """False for a schedule whose successful runs are not recorded (q_options save=False)."""
    _args, kwargs = schedule_options(schedule)
    return kwargs.get("q_options", {}).get("save", True) is not False


def schedules():
    """Every schedule, with how often it runs, its next run and its last recorded run."""
    rows = []
    for schedule in Schedule.objects.order_by("name"):
        # Django-Q2 notes the id of the last task it made from the schedule;
        # the task's record exists only if it was kept.
        last = Task.objects.filter(id=schedule.task).first() if schedule.task else None
        rows.append(
            {
                "pk": schedule.pk,
                "name": schedule.name or schedule.func,
                "func": schedule.func,
                "how_often": how_often(schedule),
                "next_run": schedule.next_run,
                "last": last,
                "records_successes": records_successes(schedule),
            }
        )
    return rows


def waiting():
    """(how many tasks are waiting, the first WAITING_LIMIT of them with when each was queued)."""
    rows = []
    for item in OrmQ.objects.order_by("id")[:WAITING_LIMIT]:
        task = item.task
        rows.append(
            {
                "name": task.get("name") or "",
                "func": item.func(),
                "group": task.get("group") or "",
                "queued": task.get("started"),
                # Set while a worker process has taken it.
                "taken": item.lock,
            }
        )
    return OrmQ.objects.count(), rows


def recent_tasks():
    """The last RECENT_LIMIT finished tasks, newest first."""
    return list(Task.objects.order_by("-stopped")[:RECENT_LIMIT])


def run_now(schedule):
    """Hand the schedule's job to the worker now, without moving its next run."""
    args, kwargs = schedule_options(schedule)
    q_options = dict(kwargs.pop("q_options", {}))
    q_options.setdefault("group", schedule.name or schedule.func)
    return async_task(schedule.func, *args, q_options=q_options, **kwargs)


def try_again(task):
    """Hand a failed task to the worker again, as Django-Q2's own "resubmit" does."""
    q_options = {"group": task.group}
    if task.hook:
        q_options["hook"] = task.hook
    return async_task(task.func, *(task.args or ()), q_options=q_options, **(task.kwargs or {}))


def now():
    """The time the screen was drawn (kept here so tests can rely on one clock)."""
    return timezone.now()
