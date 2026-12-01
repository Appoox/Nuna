# Creates the worker's schedule for the Wayback job (docs/spec.md, rule 8),
# so every environment has it after `migrate`:
#
#   wayback: captures   every minute: send the copies waiting to be sent
#                       and check the ones in progress (evidence/wayback.py)
#
# A run that succeeds is not recorded (q_options save=False, decided
# 1 December 2026), so the "Background jobs" screen is not filled with a
# run a minute; a run that fails is. Saving a source also starts a run at
# once, so the schedule is only the safety net and the clock for retries.
#
# Created only if missing, by name. The reverse removes it. Written by hand,
# as analytics/0002 is.

from django.db import migrations
from django.utils import timezone

# The schedule's name, as Django-Q2 lists it.
NAME = "wayback: captures"


def create(apps, schema_editor):
    """Add the schedule, first running at once."""
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.get_or_create(
        name=NAME,
        defaults={
            "func": "evidence.wayback.run",
            # Read by Django-Q2 as keyword arguments: options for the task
            # itself, here "do not record a successful run".
            "kwargs": "q_options={'save': False}",
            # "I": every `minutes` minutes; -1 repeats: for ever.
            "schedule_type": "I",
            "minutes": 1,
            "repeats": -1,
            "next_run": timezone.now(),
        },
    )


def remove(apps, schema_editor):
    """Undo: remove the schedule."""
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.filter(name=NAME).delete()


class Migration(migrations.Migration):

    # Django-Q2's own tables, the schedule's included, must exist first.
    dependencies = [
        ("evidence", "0004_wayback_job"),
        ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more"),
    ]

    operations = [migrations.RunPython(create, remove)]
