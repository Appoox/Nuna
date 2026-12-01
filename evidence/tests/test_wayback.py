"""
Tests for the automatic Wayback capture (evidence/wayback.py, docs/spec.md
rule 8): which saves queue a copy, how the worker sends and checks it, how
errors are retried or fail, and the admin's part (read-only automatic
copies, the "Save and make a new Wayback copy" action, the filter, the home
page panel, the command).

No test talks to the Internet Archive: a fake stands in for its answers
(FakeArchive), and one class checks the HTTP request itself with Python's
own URL opener replaced.
"""

import io
import urllib.error
from datetime import UTC, datetime, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django_q.models import Schedule
from wagtail.test.utils.form_data import inline_formset, nested_form_data

from evidence import wayback
from evidence.models import Capture, Source

# A plainly fictional page, and what the fake Archive answers about it.
ARTICLE_URL = "https://news.example.org/budget-speech"
OTHER_URL = "https://news.example.org/budget-speech-updated"
JOB_ID = "spn2-0123456789abcdef"
TIMESTAMP = "20261201083015"
SNAPSHOT = f"https://web.archive.org/web/{TIMESTAMP}/{ARTICLE_URL}"
SCREENSHOT_HTTP = f"http://web.archive.org/screenshot/{ARTICLE_URL}"
SCREENSHOT = f"https://web.archive.org/screenshot/{ARTICLE_URL}"

# Keys for the tests: obviously not real ones.
KEYS = {"WAYBACK_ACCESS_KEY": "test-access", "WAYBACK_SECRET_KEY": "test-secret"}


def make_source(**fields):
    """Create a source, a news article unless told otherwise."""
    fields.setdefault("kind", Source.Kind.NEWS_ARTICLE)
    fields.setdefault("title", "Budget speech report")
    return Source.objects.create(**fields)


def automatic_copy(source, **fields):
    """An automatic Wayback copy of the source, pending and not yet sent unless told otherwise."""
    values = {
        "method": Capture.Method.WAYBACK,
        "status": Capture.Status.PENDING,
        "requested_url": source.original_url or ARTICLE_URL,
        # Last among the source's copies, as the job places its own.
        "sort_order": source.captures.count(),
    }
    values.update(fields)
    return Capture.objects.create(source=source, **values)


class FakeArchive:
    """
    Stands in for evidence.wayback._request: answers each request with the
    next answer in its list (a dict, or an ArchiveError to raise), and
    remembers what was asked.
    """

    def __init__(self, *answers):
        """Keep the answers to give, in order."""
        self.answers = list(answers)
        self.requests = []

    def __call__(self, url, data=None):
        """Record the request and give the next answer."""
        self.requests.append((url, data))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@override_settings(**KEYS)
class QueueingTests(TestCase):
    """Which saves of a source add a pending Wayback copy (decided 1 December 2026, answer 5 C)."""

    def setUp(self):
        """Do not hand anything to a real worker."""
        patcher = mock.patch.object(wayback, "start_run")
        self.start_run = patcher.start()
        self.addCleanup(patcher.stop)

    def save(self, source):
        """Save the source and run what waits for the save to be committed."""
        with self.captureOnCommitCallbacks(execute=True):
            source.save()
        return source

    def test_a_new_source_with_a_url_gets_a_pending_copy(self):
        """The copy is a pending Wayback copy of the original URL, and the worker is started."""
        source = self.save(Source(kind="news_article", title="Report", original_url=ARTICLE_URL))
        capture = source.captures.get()
        self.assertEqual(
            (capture.method, capture.status, capture.requested_url, capture.job_id, capture.url),
            (Capture.Method.WAYBACK, Capture.Status.PENDING, ARTICLE_URL, "", ""),
        )
        self.assertTrue(capture.is_automatic)
        self.start_run.assert_called_once()

    @override_settings(WAYBACK_ACCESS_KEY="", WAYBACK_SECRET_KEY="")
    def test_nothing_is_queued_without_the_keys(self):
        """Without both keys, saving asks for nothing."""
        source = self.save(Source(kind="news_article", title="Report", original_url=ARTICLE_URL))
        self.assertFalse(source.captures.exists())

    def test_nothing_is_queued_without_a_url(self):
        """A source that was never online gets no copy."""
        source = self.save(Source(kind="news_article", title="Report"))
        self.assertFalse(source.captures.exists())

    def test_saving_again_asks_only_once(self):
        """While a copy is pending, another save adds nothing."""
        source = self.save(Source(kind="news_article", title="Report", original_url=ARTICLE_URL))
        source.title = "Report, corrected"
        self.save(source)
        self.assertEqual(source.captures.count(), 1)

    def test_a_wayback_link_added_by_hand_is_enough(self):
        """A saved Wayback copy, even one added by hand, means no automatic one."""
        # Made without running what waits for the save (outside self.save).
        source = make_source(original_url=ARTICLE_URL)
        Capture.objects.create(source=source, method="wayback", url=SNAPSHOT)
        self.save(source)
        self.assertEqual(source.captures.count(), 1)

    def test_a_failed_copy_does_not_count(self):
        """A source whose only Wayback copy failed gets a new one at its next save."""
        source = make_source(original_url=ARTICLE_URL)
        automatic_copy(source, status=Capture.Status.FAILED, error="the page was not found (404)")
        self.save(source)
        self.assertEqual(source.captures.filter(status=Capture.Status.PENDING).count(), 1)

    def test_a_changed_url_gets_its_own_copy(self):
        """Changing the original URL asks for a copy of the new one, even beside a saved copy."""
        source = make_source(original_url=ARTICLE_URL)
        automatic_copy(source, status=Capture.Status.OK, url=SNAPSHOT, job_id=JOB_ID)
        source.original_url = OTHER_URL
        self.save(source)
        self.assertEqual(source.captures.get(status=Capture.Status.PENDING).requested_url, OTHER_URL)

    def test_queue_reuses_a_copy_still_waiting_to_be_sent(self):
        """Asking twice before the worker sends anything gives one copy."""
        source = make_source(original_url=ARTICLE_URL)
        first = wayback.queue(source, start=False)
        self.assertEqual(wayback.queue(source, start=False), first)
        # Once it has been sent, a new request is a new copy.
        Capture.objects.filter(pk=first.pk).update(job_id=JOB_ID)
        self.assertNotEqual(wayback.queue(source, start=False), first)

    def test_the_new_copy_comes_last(self):
        """The pending copy is placed after the copies the source already has."""
        source = make_source(original_url=ARTICLE_URL)
        Capture.objects.create(source=source, method="archive_today", url="https://archive.ph/AbCdE", sort_order=4)
        capture = wayback.queue(source, start=False)
        self.assertEqual(capture.sort_order, 5)


@override_settings(**KEYS)
class SendAndCheckTests(TestCase):
    """The worker's side: sending, pacing, checking, saving, retrying and failing."""

    def setUp(self):
        """A source with a copy waiting to be sent, and a fixed clock."""
        self.source = make_source(original_url=ARTICLE_URL)
        self.capture = automatic_copy(self.source)
        self.now = datetime(2026, 12, 1, 8, 30, tzinfo=UTC)

    def archive(self, *answers):
        """Put a fake Archive in place for this test, and return it."""
        fake = FakeArchive(*answers)
        patcher = mock.patch.object(wayback, "_request", fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return fake

    def refresh(self):
        """The copy as now stored."""
        self.capture.refresh_from_db()
        return self.capture

    def test_sending_asks_for_the_page_and_a_screenshot(self):
        """The request names the address and asks for a screenshot; the job ID is kept."""
        fake = self.archive({"url": ARTICLE_URL, "job_id": JOB_ID})
        self.assertTrue(wayback.send_next(self.now))
        self.assertEqual(fake.requests, [(wayback.SAVE_URL, {"url": ARTICLE_URL, "capture_screenshot": "1"})])
        capture = self.refresh()
        self.assertEqual((capture.job_id, capture.attempts, capture.requested_at), (JOB_ID, 1, self.now))
        self.assertEqual(capture.status, Capture.Status.PENDING)

    def test_one_request_every_ten_seconds(self):
        """A second copy waits until ten seconds after the last request."""
        self.archive({"job_id": JOB_ID}, {"job_id": "second-job"})
        second = automatic_copy(self.source)
        wayback.send_next(self.now)
        self.assertFalse(wayback.send_next(self.now + timedelta(seconds=9)))
        self.assertTrue(wayback.send_next(self.now + timedelta(seconds=10)))
        second.refresh_from_db()
        self.assertEqual(second.job_id, "second-job")

    def test_success_fills_in_the_link_the_time_and_adds_the_screenshot(self):
        """The link is the Archive's snapshot address; the time is the Archive's; the screenshot follows."""
        self.archive(
            {"job_id": JOB_ID},
            {
                "status": "success",
                "job_id": JOB_ID,
                "original_url": ARTICLE_URL,
                "timestamp": TIMESTAMP,
                "screenshot": SCREENSHOT_HTTP,
            },
        )
        wayback.send_next(self.now)
        self.assertEqual(wayback.check_due(self.now + timedelta(seconds=30)), 1)
        capture = self.refresh()
        self.assertEqual((capture.status, capture.url), (Capture.Status.OK, SNAPSHOT))
        self.assertEqual(capture.captured_at, datetime(2026, 12, 1, 8, 30, 15, tzinfo=UTC))
        capture.full_clean()
        screenshot = self.source.captures.get(method=Capture.Method.WAYBACK_SCREENSHOT)
        self.assertEqual((screenshot.url, screenshot.status, screenshot.job_id), (SCREENSHOT, "ok", JOB_ID))
        self.assertGreater(screenshot.sort_order, capture.sort_order)
        screenshot.full_clean()

    def test_success_without_a_screenshot_adds_none(self):
        """If the Archive made no screenshot, the page copy is saved alone."""
        self.archive(
            {"job_id": JOB_ID},
            {"status": "success", "original_url": ARTICLE_URL + "/", "timestamp": TIMESTAMP},
        )
        wayback.send_next(self.now)
        wayback.check_due(self.now + timedelta(seconds=30))
        # The address after redirects, as the Archive reports it.
        self.assertEqual(self.refresh().url, f"https://web.archive.org/web/{TIMESTAMP}/{ARTICLE_URL}/")
        self.assertFalse(self.source.captures.filter(method=Capture.Method.WAYBACK_SCREENSHOT).exists())

    def test_results_are_asked_for_every_thirty_seconds(self):
        """A job is not asked about until 30 seconds after the request or the last check."""
        self.archive({"job_id": JOB_ID}, {"status": "pending"})
        wayback.send_next(self.now)
        self.assertEqual(wayback.check_due(self.now + timedelta(seconds=29)), 0)
        self.assertEqual(wayback.check_due(self.now + timedelta(seconds=30)), 1)
        self.assertEqual(self.refresh().checked_at, self.now + timedelta(seconds=30))
        self.assertEqual(wayback.check_due(self.now + timedelta(seconds=59)), 0)

    def test_no_result_within_ten_minutes_is_tried_again(self):
        """A job still pending after 10 minutes counts as a temporary error."""
        self.archive({"job_id": JOB_ID}, {"status": "pending"})
        wayback.send_next(self.now)
        wayback.check(self.refresh(), self.now + timedelta(minutes=10, seconds=1))
        capture = self.refresh()
        self.assertEqual((capture.status, capture.job_id), (Capture.Status.PENDING, ""))
        self.assertEqual(capture.next_attempt_at, self.now + timedelta(minutes=20, seconds=1))
        self.assertIn("within 10 minutes", capture.error)

    def test_a_permanent_error_fails_at_once_in_plain_words(self):
        """A "not found" error is not tried again."""
        self.archive({"job_id": JOB_ID}, {"status": "error", "status_ext": "error:not-found", "message": "404"})
        wayback.send_next(self.now)
        wayback.check_due(self.now + timedelta(seconds=30))
        capture = self.refresh()
        self.assertEqual(capture.status, Capture.Status.FAILED)
        self.assertEqual(capture.error, "the page was not found (404) (error:not-found)")
        capture.full_clean()

    def test_temporary_errors_are_tried_three_more_times_then_fail(self):
        """10 minutes, 1 hour and 6 hours apart; the fourth temporary error fails the copy."""
        busy = {"status": "error", "status_ext": "error:service-unavailable"}
        self.archive(*([{"job_id": JOB_ID}, busy] * 4))
        now = self.now
        waits = []
        for _attempt in range(4):
            self.assertTrue(wayback.send_next(now))
            wayback.check(self.refresh(), now + timedelta(seconds=30))
            capture = self.refresh()
            if capture.status == Capture.Status.PENDING:
                waits.append(capture.next_attempt_at - (now + timedelta(seconds=30)))
                # Not sent again before its time.
                self.assertFalse(wayback.send_next(capture.next_attempt_at - timedelta(seconds=1)))
                now = capture.next_attempt_at
        self.assertEqual(waits, [timedelta(minutes=10), timedelta(hours=1), timedelta(hours=6)])
        capture = self.refresh()
        self.assertEqual((capture.status, capture.attempts), (Capture.Status.FAILED, 4))
        self.assertIn("busy", capture.error)

    def test_an_unknown_error_code_is_treated_as_temporary(self):
        """A code in neither list is tried again."""
        self.archive({"job_id": JOB_ID}, {"status": "error", "status_ext": "error:something-new", "message": "New."})
        wayback.send_next(self.now)
        wayback.check_due(self.now + timedelta(seconds=30))
        capture = self.refresh()
        self.assertEqual(capture.status, Capture.Status.PENDING)
        self.assertEqual(capture.error, "New. (error:something-new)")

    def test_an_error_when_sending_counts_as_a_try(self):
        """The Archive refusing the request itself is handled like a job's error."""
        self.archive({"status": "error", "status_ext": "error:invalid-url-syntax", "message": "Bad URL"})
        wayback.send_next(self.now)
        capture = self.refresh()
        self.assertEqual((capture.status, capture.attempts), (Capture.Status.FAILED, 1))

    def test_refused_keys_fail_at_once(self):
        """Wrong keys are not tried again: the message says what to check."""
        self.archive(wayback.ArchiveError("the Wayback Machine refused the keys (HTTP 401)", temporary=False))
        wayback.send_next(self.now)
        capture = self.refresh()
        self.assertEqual(capture.status, Capture.Status.FAILED)
        self.assertIn("refused the keys", capture.error)

    def test_a_check_that_cannot_reach_the_archive_just_waits(self):
        """A network error while asking about a job changes nothing but the time of the check."""
        self.archive({"job_id": JOB_ID}, wayback.ArchiveError("the Wayback Machine could not be reached"))
        wayback.send_next(self.now)
        wayback.check_due(self.now + timedelta(seconds=30))
        capture = self.refresh()
        self.assertEqual((capture.status, capture.job_id, capture.error), (Capture.Status.PENDING, JOB_ID, ""))

    def test_time_until_the_next_work(self):
        """None with nothing pending; otherwise the seconds until the next check or request."""
        self.archive({"job_id": JOB_ID})
        self.assertEqual(wayback.seconds_until_next_work(self.now), 0)
        wayback.send_next(self.now)
        self.assertEqual(wayback.seconds_until_next_work(self.now + timedelta(seconds=5)), 25)
        Capture.objects.update(status=Capture.Status.OK)
        self.assertIsNone(wayback.seconds_until_next_work(self.now))


@override_settings(**KEYS)
class RunTests(TestCase):
    """One run of the worker's job."""

    def test_a_run_sends_what_is_waiting(self):
        """With no time left after the first pass, a run sends one copy and stops."""
        source = make_source(original_url=ARTICLE_URL)
        capture = automatic_copy(source)
        with mock.patch.object(wayback, "_request", FakeArchive({"job_id": JOB_ID})):
            self.assertEqual(wayback.run(seconds=0), "sent 1, checked 0")
        capture.refresh_from_db()
        self.assertEqual(capture.job_id, JOB_ID)

    def test_only_one_run_works_at_a_time(self):
        """A second run finds the lock in the shared cache and stops at once."""
        cache = caches["worker"]
        cache.add(wayback.LOCK_KEY, "1", timeout=60)
        self.addCleanup(cache.delete, wayback.LOCK_KEY)
        self.assertEqual(wayback.run(seconds=0), "another run is working")

    @override_settings(WAYBACK_ACCESS_KEY="", WAYBACK_SECRET_KEY="")
    def test_without_keys_nothing_is_sent_and_the_log_says_so_once(self):
        """The worker's log gets one line, not one a minute."""
        wayback._no_keys_logged = False
        self.addCleanup(setattr, wayback, "_no_keys_logged", False)
        with self.assertLogs("evidence.wayback", "INFO") as logs:
            self.assertEqual(wayback.run(seconds=0), "no keys")
        with self.assertNoLogs("evidence.wayback", "INFO"):
            wayback.run(seconds=0)
        self.assertIn("WAYBACK_ACCESS_KEY", logs.output[0])

    def test_the_schedule_runs_every_minute_without_recording_successes(self):
        """Migration evidence/0005 made the schedule."""
        schedule = Schedule.objects.get(name="wayback: captures")
        self.assertEqual(
            (schedule.func, schedule.schedule_type, schedule.minutes, schedule.repeats),
            ("evidence.wayback.run", Schedule.MINUTES, 1, -1),
        )
        self.assertEqual(schedule.kwargs, "q_options={'save': False}")


@override_settings(**KEYS)
class RequestTests(TestCase):
    """The HTTP request to the Archive, with Python's URL opener replaced."""

    def answer(self, body):
        """A response object with this body, usable in a `with` block."""
        response = mock.MagicMock()
        response.read.return_value = body
        response.__enter__.return_value = response
        return response

    def test_keys_and_form_data_are_sent(self):
        """A POST with the form data and the keys in the "LOW" header."""
        with mock.patch("urllib.request.urlopen", return_value=self.answer(b'{"job_id": "x"}')) as opener:
            self.assertEqual(wayback._request(wayback.SAVE_URL, {"url": ARTICLE_URL}), {"job_id": "x"})
        request = opener.call_args.args[0]
        self.assertEqual((request.get_method(), request.full_url), ("POST", wayback.SAVE_URL))
        self.assertEqual(request.get_header("Authorization"), "LOW test-access:test-secret")
        self.assertEqual(request.data, b"url=https%3A%2F%2Fnews.example.org%2Fbudget-speech")

    def test_refused_keys_are_permanent(self):
        """HTTP 401 or 403 from the Archive is not worth retrying."""
        error = urllib.error.HTTPError(wayback.SAVE_URL, 401, "Unauthorized", {}, io.BytesIO(b""))
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(wayback.ArchiveError) as raised:
                wayback._request(wayback.SAVE_URL, {"url": ARTICLE_URL})
        self.assertFalse(raised.exception.temporary)

    def test_busy_unreachable_or_unreadable_are_temporary(self):
        """A 503, a network error and an answer that is not JSON are all retried."""
        busy = urllib.error.HTTPError(wayback.SAVE_URL, 503, "Busy", {}, io.BytesIO(b""))
        for effect in (busy, urllib.error.URLError("no route"), None):
            with self.subTest(effect=effect):
                kwargs = {"side_effect": effect} if effect else {"return_value": self.answer(b"<html>")}
                with mock.patch("urllib.request.urlopen", **kwargs):
                    with self.assertRaises(wayback.ArchiveError) as raised:
                        wayback._request(wayback.STATUS_URL.format(job_id=JOB_ID))
                self.assertTrue(raised.exception.temporary)


class CaptureRuleTests(TestCase):
    """The rules and wording of automatic copies and screenshots."""

    def setUp(self):
        """A source to hang copies on."""
        self.source = make_source(original_url=ARTICLE_URL)

    def test_a_screenshot_is_a_link_on_web_archive_org(self):
        """Like a Wayback copy: a link is needed, on web.archive.org, and no file."""
        Capture(source=self.source, method="wayback_screenshot", url=SCREENSHOT).full_clean()
        with self.assertRaises(ValidationError):
            Capture(source=self.source, method="wayback_screenshot", url="https://example.org/shot.png").full_clean()
        with self.assertRaises(ValidationError):
            Capture(source=self.source, method="wayback_screenshot").full_clean()

    def test_the_status_sentence_of_each_state(self):
        """What the source's form says about an automatic copy, and nothing for one added by hand."""
        self.assertEqual(Capture(method="wayback", url=SNAPSHOT).status_text(), "")
        copy = Capture(method="wayback", requested_url=ARTICLE_URL, status="pending")
        self.assertEqual(copy.status_text(), "Waiting to be sent to the Wayback Machine.")
        copy.job_id = JOB_ID
        self.assertIn(f"job {JOB_ID}", copy.status_text())
        copy.job_id, copy.attempts, copy.error = "", 1, "the Wayback Machine was busy"
        copy.next_attempt_at = timezone.now() + timedelta(minutes=10)
        self.assertIn("attempt 2 of 4", copy.status_text())
        copy.status, copy.error = "failed", "the page was not found (404)"
        self.assertEqual(copy.status_text(), "Failed: the page was not found (404)")
        copy.status, copy.job_id = "ok", JOB_ID
        self.assertEqual(copy.status_text(), f"Saved automatically by the Wayback Machine (job {JOB_ID}).")


@override_settings(**KEYS)
class AdminTests(TestCase):
    """The source's form, the new action, the list's filter and the home page panel."""

    LIST_URL_NAME = "wagtailsnippets_evidence_source:list"
    EDIT_URL_NAME = "wagtailsnippets_evidence_source:edit"

    def setUp(self):
        """Log in as a superuser, and keep the worker out of it."""
        user = get_user_model().objects.create_superuser("editor", "editor@example.com", "not-a-real-password")
        self.client.force_login(user)
        patcher = mock.patch.object(wayback, "start_run")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.source = make_source(original_url=ARTICLE_URL)

    def form_data(self, captures=(), initial=0, **fields):
        """What the edit form posts: the source's fields and the copies as given."""
        data = {
            "kind": "news_article",
            "title": "Budget speech report",
            "publisher": "",
            "language": "",
            "published_on": "",
            "published_on_precision": "day",
            "original_url": ARTICLE_URL,
            "notes": "",
            "captures": inline_formset(list(captures), initial=initial),
        }
        data.update(fields)
        return nested_form_data(data)

    def post_edit(self, data):
        """Post the edit form and run what waits for the save to be committed."""
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse(self.EDIT_URL_NAME, args=[self.source.pk]), data)

    def test_the_form_shows_where_an_automatic_copy_stands_and_locks_it(self):
        """The status sentence is shown, and the copy's method, link and time cannot be edited."""
        automatic_copy(self.source, job_id=JOB_ID)
        html = self.client.get(reverse(self.EDIT_URL_NAME, args=[self.source.pk])).content.decode()
        self.assertIn(f"Being saved by the Wayback Machine (job {JOB_ID})", html)
        for name in ("method", "url", "captured_at"):
            with self.subTest(field=name):
                self.assertRegex(html, rf'<[^>]*name="captures-0-{name}"[^>]*disabled')

    def test_a_copy_added_by_hand_stays_editable(self):
        """No status sentence and nothing locked."""
        Capture.objects.create(source=self.source, method="wayback", url=SNAPSHOT)
        html = self.client.get(reverse(self.EDIT_URL_NAME, args=[self.source.pk])).content.decode()
        self.assertNotIn("data-capture-status", html)
        self.assertNotRegex(html, r'<[^>]*name="captures-0-url"[^>]*disabled')

    def test_a_form_opened_before_the_worker_finished_keeps_its_work(self):
        """
        The editor opened the form while the copy was pending; the worker then
        saved the copy and added the screenshot; the editor's save keeps both.
        """
        capture = automatic_copy(self.source, job_id=JOB_ID)
        # What the browser posts for the copy, as the form showed it then.
        stale_row = {"id": capture.pk, "method": "wayback", "url": "", "captured_at": "2026-12-01 08:00"}
        # Meanwhile the worker finished.
        Capture.objects.filter(pk=capture.pk).update(status="ok", url=SNAPSHOT)
        screenshot = Capture.objects.create(
            source=self.source, method="wayback_screenshot", url=SCREENSHOT, requested_url=ARTICLE_URL, sort_order=9
        )
        response = self.post_edit(self.form_data([stale_row], initial=1, title="Budget speech report, corrected"))
        self.assertRedirects(response, reverse(self.LIST_URL_NAME))
        capture.refresh_from_db()
        self.assertEqual((capture.status, capture.url), ("ok", SNAPSHOT))
        self.assertTrue(Capture.objects.filter(pk=screenshot.pk).exists())

    def test_save_and_make_a_new_wayback_copy(self):
        """The action asks for a new copy even beside a saved one, and says so."""
        automatic_copy(self.source, status="ok", url=SNAPSHOT, job_id=JOB_ID, captured_at=timezone.now())
        existing = self.source.captures.get()
        row = {"id": existing.pk, "method": "wayback", "url": SNAPSHOT, "captured_at": "2026-12-01 08:00"}
        data = self.form_data([row], initial=1)
        data["action-wayback"] = "1"
        response = self.post_edit(data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.source.captures.filter(status="pending").count(), 1)
        messages = [str(message) for message in response.wsgi_request._messages]
        self.assertTrue(any("A new Wayback copy was asked for." in message for message in messages))

    @override_settings(WAYBACK_ACCESS_KEY="", WAYBACK_SECRET_KEY="")
    def test_the_action_explains_why_nothing_was_asked(self):
        """Without keys, the source is saved and the message says what is missing."""
        data = self.form_data()
        data["action-wayback"] = "1"
        response = self.post_edit(data)
        messages = [str(message) for message in response.wsgi_request._messages]
        self.assertTrue(any("keys are not set" in message for message in messages))
        self.assertFalse(self.source.captures.exists())

    def test_the_action_is_offered_on_the_edit_screen_only(self):
        """It is in the menu beside "Save" when editing, not when adding."""
        edit = self.client.get(reverse(self.EDIT_URL_NAME, args=[self.source.pk]))
        self.assertContains(edit, "Save and make a new Wayback copy")
        add = self.client.get(reverse("wagtailsnippets_evidence_source:add"))
        self.assertNotContains(add, "Save and make a new Wayback copy")

    def test_copying_a_source_keeps_saved_links_as_ordinary_copies(self):
        """The copy screen offers the saved automatic copy as an editable link, and drops the rest."""
        automatic_copy(self.source, status="ok", url=SNAPSHOT, job_id=JOB_ID)
        automatic_copy(self.source, status="failed", error="the page was not found (404)")
        html = self.client.get(reverse("wagtailsnippets_evidence_source:copy", args=[self.source.pk])).content.decode()
        self.assertIn(SNAPSHOT, html)
        self.assertNotIn("data-capture-status", html)
        self.assertNotRegex(html, r'<[^>]*name="captures-0-url"[^>]*disabled')
        self.assertNotIn('name="captures-1-url"', html)
        # The original source's copies are unchanged.
        self.assertEqual(self.source.captures.filter(requested_url=ARTICLE_URL).count(), 2)

    def test_the_list_filters_by_wayback_copy(self):
        """Saved, pending, failed and none each leave only their sources."""
        saved = make_source(title="Saved one", original_url=ARTICLE_URL)
        automatic_copy(saved, status="ok", url=SNAPSHOT)
        pending = make_source(title="Pending one", original_url=ARTICLE_URL)
        automatic_copy(pending)
        failed = make_source(title="Failed one", original_url=ARTICLE_URL)
        automatic_copy(failed, status="failed", error="the page was not found (404)")
        make_source(title="No copy at all")
        expected = {
            "saved": "Saved one",
            "pending": "Pending one",
            "failed": "Failed one",
        }
        for value, title in expected.items():
            with self.subTest(value=value):
                html = self.client.get(reverse(self.LIST_URL_NAME), {"wayback": value}).content.decode()
                self.assertIn(title, html)
                for other in set(expected.values()) - {title}:
                    self.assertNotIn(other, html)
        html = self.client.get(reverse(self.LIST_URL_NAME), {"wayback": "none"}).content.decode()
        self.assertIn("No copy at all", html)
        self.assertNotIn("Saved one", html)
        # The failed source's only Wayback copy failed, but it still has one.
        self.assertNotIn("Failed one", html)

    def test_home_page_panel_only_while_copies_have_failed(self):
        """No failures, no panel; one failure, a panel with a link to the filtered list."""
        home = reverse("wagtailadmin_home")
        self.assertNotContains(self.client.get(home), "Saved copies that failed")
        automatic_copy(self.source, status="failed", error="the page was not found (404)")
        response = self.client.get(home)
        self.assertContains(response, "1 saved copy failed.")
        self.assertContains(response, reverse(self.LIST_URL_NAME) + "?wayback=failed")


@override_settings(**KEYS)
class CommandTests(TestCase):
    """`manage.py wayback_capture_missing`."""

    def test_it_queues_every_source_that_has_no_copy_once(self):
        """Sources with a URL and no saved or pending Wayback copy; a second run adds nothing."""
        needs = make_source(title="Needs one", original_url=ARTICLE_URL)
        has = make_source(title="Has one", original_url=OTHER_URL)
        Capture.objects.create(source=has, method="wayback", url=SNAPSHOT)
        make_source(title="Never online")
        out = io.StringIO()
        with mock.patch.object(wayback, "start_run") as start_run:
            call_command("wayback_capture_missing", stdout=out)
            self.assertIn("Asked for 1 Wayback copy.", out.getvalue())
            start_run.assert_called_once()
            call_command("wayback_capture_missing", stdout=out)
        self.assertEqual(needs.captures.filter(status="pending").count(), 1)
        self.assertEqual(has.captures.count(), 1)

    @override_settings(WAYBACK_ACCESS_KEY="", WAYBACK_SECRET_KEY="")
    def test_it_refuses_without_keys(self):
        """It says what to set."""
        with self.assertRaisesMessage(CommandError, "WAYBACK_ACCESS_KEY"):
            call_command("wayback_capture_missing")
