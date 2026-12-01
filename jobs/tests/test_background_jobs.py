"""
Tests for the "Background jobs" screen (jobs/views.py, jobs/status.py):
who may see it, what it shows of the worker, its schedules, the waiting and
finished tasks, and its two buttons. No worker runs during the tests: its
live status is put in the shared cache by hand, or replaced.
"""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import caches
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django_q.models import OrmQ, Schedule, Task
from django_q.status import Status
from django_q.tasks import async_task

from jobs import status

User = get_user_model()

SCREEN = "jobs_background_jobs"


def finished_task(success, name, func="analytics.tasks.nightly", result=None, group="analytics: nightly"):
    """A finished task's record, as the worker leaves it."""
    started = timezone.now() - timedelta(minutes=5)
    return Task.objects.create(
        id=uuid4().hex,
        name=name,
        func=func,
        args=(),
        kwargs={},
        result=result,
        group=group,
        started=started,
        stopped=started + timedelta(seconds=2),
        success=success,
    )


class AccessTests(TestCase):
    """For superusers only (decided 1 December 2026)."""

    def test_only_superusers_see_it_and_its_menu_item(self):
        """Signed out: to the login page. An editor: refused, and no menu item."""
        self.assertEqual(self.client.get(reverse(SCREEN)).status_code, 302)
        editor = User.objects.create_user("editor", password="not-a-real-password")
        editor.groups.add(Group.objects.get(name="Editors"))
        self.client.force_login(editor)
        self.assertNotEqual(self.client.get(reverse(SCREEN)).status_code, 200)
        self.assertNotContains(self.client.get(reverse("wagtailadmin_home")), reverse(SCREEN))
        superuser = User.objects.create_superuser("root", "root@example.com", "not-a-real-password")
        self.client.force_login(superuser)
        self.assertEqual(self.client.get(reverse(SCREEN)).status_code, 200)
        self.assertContains(self.client.get(reverse("wagtailadmin_home")), reverse(SCREEN))


class ScreenTests(TestCase):
    """What the screen shows, and its buttons."""

    def setUp(self):
        """Log in as a superuser."""
        self.client.force_login(User.objects.create_superuser("root", "root@example.com", "not-a-real-password"))

    def test_a_stopped_worker_is_said_to_be_stopped(self):
        """No live status in the shared cache: "Not running"."""
        html = self.client.get(reverse(SCREEN)).content.decode()
        self.assertIn('data-worker-status="stopped"', html)
        self.assertIn("Not running.", html)

    def test_a_running_worker_is_read_from_the_shared_cache(self):
        """The status the worker writes to the "worker" cache reaches the screen."""
        from django_q.brokers import get_broker
        from django_q.signing import SignedPackage

        stat = Status(pid=1, cluster_id=uuid4())
        stat.workers = [11, 12]
        stat.tob = timezone.now() - timedelta(hours=1)
        stat.status = "Idle"
        key = f"{status.Stat.get_key(stat.cluster_id)}"
        broker = get_broker()
        broker.set_stat(key, SignedPackage.dumps(stat, True), 3)
        self.addCleanup(caches["worker"].clear)
        html = self.client.get(reverse(SCREEN)).content.decode()
        self.assertIn('data-worker-status="running"', html)
        self.assertIn("2 processes", html)

    def test_the_cache_is_shared_through_the_database(self):
        """The "worker" cache is Django's database cache, in the table migration 0001 made."""
        cache = caches["worker"]
        self.assertEqual(type(cache).__name__, "DatabaseCache")
        cache.set("jobs-test", "shared", 5)
        self.addCleanup(cache.delete, "jobs-test")
        self.assertEqual(cache.get("jobs-test"), "shared")

    def test_both_schedules_are_listed(self):
        """Analytics' nightly job and the Wayback job, with how often each runs."""
        html = self.client.get(reverse(SCREEN)).content.decode()
        for text in ("analytics: nightly", "Daily", "wayback: captures", "Every minute"):
            with self.subTest(text=text):
                self.assertIn(text, html)
        # The Wayback job does not record its successful runs.
        self.assertIn("Successful runs are not recorded", html)

    def test_run_now_hands_the_job_over_without_moving_the_schedule(self):
        """A task is queued; the schedule's next run stays where it was."""
        schedule = Schedule.objects.get(name="analytics: nightly")
        before = schedule.next_run
        response = self.client.post(reverse("jobs_run_schedule", args=[schedule.pk]))
        self.assertRedirects(response, reverse(SCREEN))
        self.assertEqual(OrmQ.objects.count(), 1)
        queued = OrmQ.objects.get()
        self.assertEqual((queued.func(), queued.group()), ("analytics.tasks.nightly", "analytics: nightly"))
        schedule.refresh_from_db()
        self.assertEqual(schedule.next_run, before)

    def test_run_now_keeps_the_schedules_own_options(self):
        """The Wayback job, run now, still does not record a success."""
        schedule = Schedule.objects.get(name="wayback: captures")
        self.client.post(reverse("jobs_run_schedule", args=[schedule.pk]))
        self.assertEqual(OrmQ.objects.get().task.get("save"), False)

    def test_waiting_tasks_are_listed(self):
        """A queued task shows with its count."""
        async_task("analytics.tasks.nightly", task_name="queued-for-the-test")
        html = self.client.get(reverse(SCREEN)).content.decode()
        self.assertIn("Waiting (1)", html)
        self.assertIn("queued-for-the-test", html)

    def test_finished_tasks_with_try_again_on_failures(self):
        """Successes and failures are listed; only a failure has "Try again"."""
        finished_task(True, "finished-well", result="rolled up 1 day")
        failed = finished_task(False, "finished-badly", result="Traceback: something broke")
        html = self.client.get(reverse(SCREEN)).content.decode()
        self.assertIn("finished-well", html)
        self.assertIn("Traceback: something broke", html)
        self.assertEqual(html.count("Try again"), 1)
        self.assertIn(reverse("jobs_retry_task", args=[failed.id]), html)

    def test_try_again_queues_the_same_job_and_keeps_the_failure(self):
        """The failed task's job is queued again; its record stays."""
        failed = finished_task(False, "finished-badly", result="Traceback")
        response = self.client.post(reverse("jobs_retry_task", args=[failed.id]))
        self.assertRedirects(response, reverse(SCREEN))
        self.assertEqual(OrmQ.objects.get().func(), "analytics.tasks.nightly")
        self.assertTrue(Task.objects.filter(id=failed.id).exists())

    def test_the_buttons_only_answer_a_post(self):
        """Following a link cannot start a job."""
        schedule = Schedule.objects.get(name="analytics: nightly")
        self.assertEqual(self.client.get(reverse("jobs_run_schedule", args=[schedule.pk])).status_code, 405)
        failed = finished_task(False, "finished-badly")
        self.assertEqual(self.client.get(reverse("jobs_retry_task", args=[failed.id])).status_code, 405)
        # A successful task cannot be "tried again".
        done = finished_task(True, "finished-well")
        self.assertEqual(self.client.post(reverse("jobs_retry_task", args=[done.id])).status_code, 404)


class StatusHelperTests(TestCase):
    """The small helpers behind the screen."""

    def test_how_often_in_words(self):
        """Minutes, daily and cron schedules in words."""
        self.assertEqual(status.how_often(Schedule(schedule_type=Schedule.MINUTES, minutes=1)), "Every minute")
        self.assertEqual(status.how_often(Schedule(schedule_type=Schedule.MINUTES, minutes=5)), "Every 5 minutes")
        self.assertEqual(status.how_often(Schedule(schedule_type=Schedule.DAILY)), "Daily")
        self.assertEqual(status.how_often(Schedule(schedule_type=Schedule.CRON, cron="0 3 * * *")), "Cron: 0 3 * * *")

    def test_schedule_options_are_read_as_django_q2_reads_them(self):
        """Arguments and keyword arguments, and nothing for text that is not Python."""
        schedule = Schedule(args="1, 'two'", kwargs="q_options={'save': False}, size=3")
        self.assertEqual(status.schedule_options(schedule), ((1, "two"), {"q_options": {"save": False}, "size": 3}))
        self.assertEqual(status.schedule_options(Schedule(args="(", kwargs="=")), ((), {}))

    def test_worker_status_is_empty_without_a_worker(self):
        """No live status: no worker."""
        with mock.patch.object(status.Stat, "get_all", return_value=[]):
            self.assertEqual(status.worker_status(), [])
