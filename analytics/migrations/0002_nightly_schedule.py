# Creates the worker's analytics schedule (docs/spec.md, section 4b), so that
# every environment has it after `migrate` with nothing to remember on the
# server:
#
#   analytics: nightly   daily, 03:30 India time: the daily totals, then
#                        the deletion of rows past 13 months
#                        (analytics/tasks.py)
#
# Created only if missing, by name, so a time changed later is kept. The
# reverse removes it. Nothing runs unless the worker does: the `worker`
# service in compose.yaml.
#
# Written by hand, after the Simple Law website's analytics migration 0003,
# without its monthly location database download, which Nuna does not use.

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import migrations
from django.utils import timezone

# The schedule's name, as Django-Q2 lists it.
NIGHTLY = "analytics: nightly"


def create(apps, schema_editor):
    """Add the nightly schedule, first running at the next 03:30 India time."""
    Schedule = apps.get_model("django_q", "Schedule")
    india = ZoneInfo("Asia/Kolkata")
    now = timezone.now().astimezone(india)
    next_night = datetime.combine(now.date(), time(3, 30), tzinfo=india)
    if next_night <= now:
        next_night += timedelta(days=1)
    Schedule.objects.get_or_create(
        name=NIGHTLY,
        defaults={
            "func": "analytics.tasks.nightly",
            # "D": daily; -1 repeats: for ever.
            "schedule_type": "D",
            "repeats": -1,
            "next_run": next_night,
        },
    )


def remove(apps, schema_editor):
    """Undo: remove the schedule."""
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.filter(name=NIGHTLY).delete()


class Migration(migrations.Migration):

    # Django-Q2's own tables, the schedule's included, must exist first.
    dependencies = [
        ("analytics", "0001_analytics_records"),
        ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more"),
    ]

    operations = [migrations.RunPython(create, remove)]
