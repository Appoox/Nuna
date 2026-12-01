"""
The nightly job (analytics/tasks.py), its schedule (migration 0002) and the
dashboard's permission (migration 0001).
"""

from datetime import date, datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.utils import timezone
from django_q.models import Schedule

from analytics import tasks
from analytics.models import DailyTotal, Event, EventKind, PageView, ServerHit


class TaskTests(TestCase):
    """The roll-up into daily totals, and the deletion of old rows."""

    def test_months_ago_clamps_to_the_month(self):
        """Thirteen months before 31 March is the last day of February."""
        tz = ZoneInfo("Asia/Kolkata")
        self.assertEqual(tasks.months_ago(datetime(2027, 3, 31, tzinfo=tz), 13).date(), date(2026, 2, 28))
        self.assertEqual(tasks.months_ago(datetime(2026, 1, 15, tzinfo=tz), 1).date(), date(2025, 12, 15))

    def test_nightly_rolls_up_then_purges(self):
        """Totals are written for every finished day, then rows past 13 months go."""
        now = timezone.now()
        old = now - timedelta(days=500)
        PageView.objects.create(created=old, path="/old/", script_ran=True)
        recent = PageView.objects.create(
            created=now - timedelta(days=2),
            path="/statements/",
            script_ran=True,
            is_visit=True,
            referrer_domain="facebook.com",
        )
        Event.objects.create(page_view=recent, created=recent.created, kind=EventKind.WHATSAPP)
        ServerHit.objects.create(created=old, path="/old/", status=200, duration_ms=5)

        result = tasks.nightly()

        self.assertFalse(PageView.objects.filter(path="/old/").exists())
        self.assertFalse(ServerHit.objects.exists())
        self.assertTrue(PageView.objects.filter(path="/statements/").exists())
        day = timezone.localtime(recent.created).date()
        totals = dict(DailyTotal.objects.filter(date=day).values_list("metric", "count"))
        self.assertEqual(totals["pageviews"], 1)
        self.assertEqual(totals["visits.confirmed"], 1)
        self.assertTrue(DailyTotal.objects.filter(date=day, metric="source", key="facebook.com").exists())
        self.assertTrue(DailyTotal.objects.filter(date=day, metric="event", key="whatsapp").exists())
        # The old day's totals were written before its rows went, and stay.
        self.assertTrue(DailyTotal.objects.filter(date=timezone.localtime(old).date()).exists())
        # What was deleted, counted.
        self.assertEqual(result["deleted"], {"page views": 1, "clicks": 0, "server hits": 1})
        # Idempotent: nothing more to roll up.
        self.assertTrue(result["days"])
        self.assertEqual(tasks.nightly()["days"], [])

    def test_a_day_cut_off_half_way_leaves_nothing_behind(self):
        """
        A run interrupted inside a day must not mark the day done, or its
        other totals would never be written.
        """
        PageView.objects.create(created=timezone.now() - timedelta(days=2), path="/", script_ran=True)
        real = DailyTotal.objects.update_or_create
        calls = []

        def flaky(**kwargs):
            """Fail on the third total, as a worker stopped mid-way would."""
            calls.append(kwargs)
            if len(calls) == 3:
                raise RuntimeError("worker stopped")
            return real(**kwargs)

        with mock.patch.object(DailyTotal.objects, "update_or_create", side_effect=flaky):
            with self.assertRaises(RuntimeError):
                tasks.nightly()
        self.assertFalse(DailyTotal.objects.exists())
        tasks.nightly()
        self.assertTrue(DailyTotal.objects.filter(metric="page").exists())


class ScheduleAndPermissionTests(TestCase):
    """What the migrations set up."""

    def test_the_worker_has_the_nightly_schedule(self):
        """One schedule, daily, for the nightly job, next due at 03:30 India time."""
        schedule = Schedule.objects.get(name="analytics: nightly")
        self.assertEqual(
            (schedule.func, schedule.schedule_type, schedule.repeats), ("analytics.tasks.nightly", "D", -1)
        )
        due = schedule.next_run.astimezone(ZoneInfo("Asia/Kolkata"))
        self.assertEqual((due.hour, due.minute), (3, 30))
        # No other analytics job is scheduled: Simple Law's monthly downloads
        # are not used. (The Wayback job has a schedule of its own, made by
        # evidence/0005.)
        self.assertEqual(Schedule.objects.filter(func__startswith="analytics.").count(), 1)

    def test_the_dashboard_permission_is_given_to_no_group(self):
        """Only superusers see the dashboard: its permission exists, and no group has it."""
        permission = Permission.objects.get(codename="view_dashboard", content_type__app_label="analytics")
        self.assertFalse(Group.objects.filter(permissions=permission).exists())
