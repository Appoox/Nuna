"""
What the middleware stores for each request (analytics/middleware.py):
only coarse facts, never the address, never for the admin or a logged-in
editor, and never at the cost of the page.
"""

import json
from unittest import mock

from django.contrib.auth import get_user_model

from analytics.models import Device, PageView, ServerHit
from website.models import HomePage

from .utils import BROWSER, GOOGLEBOT, AnalyticsTestCase, token_in


class RecordingTests(AnalyticsTestCase):
    """Page views and server hits, from requests to the public site."""

    def test_a_page_view_keeps_only_coarse_facts(self):
        """The path, the page, the referring domain, the campaign, the language, the browser."""
        self.visit(
            "/?utm_source=whatsapp&utm_campaign=launch&q=secret",
            HTTP_REFERER="https://www.facebook.com/groups/x/?fbclid=abc",
            HTTP_ACCEPT_LANGUAGE="ml-IN,ml;q=0.9",
        )
        view = self.latest()
        self.assertEqual(view.path, "/")
        self.assertEqual(view.page_id, HomePage.objects.get().pk)
        self.assertTrue(view.is_visit)
        self.assertEqual(view.referrer_domain, "facebook.com")
        self.assertEqual((view.utm_source, view.utm_campaign), ("whatsapp", "launch"))
        self.assertEqual(view.language, "ml-in")
        # The interface language the page was shown in: English by default.
        self.assertEqual(view.locale, "en")
        self.assertEqual((view.browser, view.device), ("Chrome", Device.DESKTOP))
        # The country waits for the page script's time zone.
        self.assertEqual(view.country, "")
        # Nothing of the query string beyond the campaign tags survives.
        stored = json.dumps(list(PageView.objects.values()), default=str)
        self.assertNotIn("secret", stored)
        self.assertNotIn("fbclid", stored)

    def test_the_address_is_stored_nowhere(self):
        """A visitor's IP address, however it arrives, is in no stored row."""
        self.visit(REMOTE_ADDR="49.37.0.1", HTTP_X_FORWARDED_FOR="49.37.0.2")
        for model in (PageView, ServerHit):
            stored = json.dumps(list(model.objects.values()), default=str)
            self.assertNotIn("49.37", stored)
        # There is no field to put it in.
        names = {field.name for model in (PageView, ServerHit) for field in model._meta.get_fields()}
        self.assertFalse({"ip", "ip_address", "address", "visitor", "city", "region"} & names)

    def test_no_cookie_is_set(self):
        """Analytics sets no cookie: there is no consent to record and no visitor to recognise."""
        response = self.visit()
        self.assertEqual(response.cookies, {})

    def test_server_hits_record_status_time_and_crawler(self):
        """Every answer is a server hit; only a browser's 200 page is a page view."""
        self.visit()
        self.client.get("/", HTTP_USER_AGENT=GOOGLEBOT)
        self.visit("/no-such-page/")
        hits = list(ServerHit.objects.order_by("created").values_list("path", "status", "crawler"))
        for duration in ServerHit.objects.values_list("duration_ms", flat=True):
            self.assertIsInstance(duration, int)
            self.assertGreaterEqual(duration, 0)
        self.assertEqual(hits, [("/", 200, ""), ("/", 200, "Googlebot"), ("/no-such-page/", 404, "")])
        # One page view: the crawler's and the 404 are not page views.
        self.assertEqual(PageView.objects.count(), 1)

    def test_logged_in_users_and_the_admin_are_not_recorded(self):
        """An editor reading the site, and the admin itself, are not traffic."""
        user = get_user_model().objects.create_superuser("admin", "admin@example.com", "not-a-real-password")
        self.client.force_login(user)
        self.visit()
        self.visit("/admin/")
        self.assertEqual(PageView.objects.count(), 0)
        self.assertEqual(ServerHit.objects.count(), 0)

    def test_the_admin_is_not_recorded_for_anonymous_visitors_either(self):
        """The admin's login page is not traffic."""
        self.visit("/admin/login/")
        self.assertEqual(ServerHit.objects.count(), 0)

    def test_the_analytics_endpoint_is_not_traffic(self):
        """The page script's own reports are not counted as requests."""
        self.client.post("/site-activity/", "{}", content_type="text/plain", **BROWSER)
        self.assertEqual(ServerHit.objects.count(), 0)

    def test_uploaded_files_are_not_traffic(self):
        """A request for a stored file (a saved copy, say) is not counted as a request."""
        self.visit("/media/captures/briefing.pdf")
        self.assertEqual(ServerHit.objects.count(), 0)

    def test_a_following_page_is_not_a_new_visit(self):
        """A page reached from another page of this site is a page view, not a visit."""
        self.visit("/how-we-check/", HTTP_REFERER="http://testserver/")
        self.assertFalse(self.latest().is_visit)

    def test_recording_failures_never_break_the_page(self):
        """If recording fails, the visitor still gets the page."""
        with mock.patch("analytics.middleware.ServerHit.objects.create", side_effect=RuntimeError):
            with self.assertLogs("analytics.middleware", "ERROR"):
                response = self.visit()
        self.assertEqual(response.status_code, 200)

    def test_a_logged_in_page_gets_no_token(self):
        """A logged-in editor's page carries the script but no token, so it reports nothing."""
        self.client.force_login(get_user_model().objects.create_user("reader", password="not-a-real-password"))
        response = self.visit()
        self.assertContains(response, "site-activity.js")
        self.assertEqual(token_in(response), "")
