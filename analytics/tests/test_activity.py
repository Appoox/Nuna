"""
The page script's reports to /site-activity/ (analytics/views.py): what
they may change, and how little a forged or crafted one can do.
"""

import json

from django.core.files.base import ContentFile
from django.test import SimpleTestCase
from wagtail.documents.models import Document

from analytics.models import EventKind, PageView, Screen
from analytics.views import classify_link, screen_class, sign_page_view
from entries.tests.utils import TemporaryMediaMixin

from .utils import BROWSER, AnalyticsTestCase, token_in


class ActivityTests(TemporaryMediaMixin, AnalyticsTestCase):
    """Reports against one page view of the home page."""

    def setUp(self):
        """Visit the home page, keeping its token and its page view."""
        super().setUp()
        self.token = token_in(self.visit())
        self.view = self.latest()

    def report(self, **body):
        """Send a report as the page script does: text/plain JSON with the token."""
        return self.client.post(
            "/site-activity/", json.dumps({"t": self.token, **body}), content_type="text/plain", **BROWSER
        )

    def post(self, body):
        """Send a raw body to the endpoint."""
        return self.client.post("/site-activity/", body, content_type="text/plain", **BROWSER)

    def test_load_confirms_the_view_and_reports_screen_and_country(self):
        """The script ran; the screen's class and the time zone's country are kept."""
        self.assertEqual(self.report(k="load", w=1920, z="Asia/Kolkata").status_code, 204)
        self.view.refresh_from_db()
        self.assertTrue(self.view.script_ran)
        self.assertEqual(self.view.screen, Screen.XLARGE)
        self.assertEqual(self.view.country, "IN")

    def test_leave_keeps_the_largest_figures(self):
        """Time on page and scroll depth only grow, and stay within bounds."""
        self.report(k="leave", s=40, d=70)
        self.report(k="leave", s=12, d=30)
        self.report(k="leave", s=10**9, d=500)
        self.view.refresh_from_db()
        # Bounded: six hours and 100%.
        self.assertEqual((self.view.seconds_visible, self.view.scroll_depth), (21600, 100))

    def test_clicks_are_classified_and_keep_no_address_or_number(self):
        """A WhatsApp share, an email, a phone call, another site; never the address or number."""
        for href in [
            "https://wa.me/?text=Read%20this",
            "mailto:someone@example.com",
            "tel:+919999999999",
            "https://www.example.org/path?x=1",
            "http://testserver/statements/",
            "javascript:alert(1)",
        ]:
            self.report(k="click", h=href)
        self.assertEqual(
            sorted(self.view.events.values_list("kind", "target")),
            sorted(
                [
                    (EventKind.WHATSAPP, ""),
                    (EventKind.EMAIL, ""),
                    (EventKind.PHONE, ""),
                    (EventKind.OUTBOUND, "example.org"),
                ]
            ),
        )

    def test_a_document_download_is_named_by_its_title(self):
        """A file from Wagtail's document library is counted by its title."""
        document = Document(title="Equipment list")
        document.file.save("equipment.pdf", ContentFile(b"%PDF-1.4"), save=True)
        self.report(k="click", h=f"http://testserver/documents/{document.pk}/equipment.pdf")
        self.assertEqual(list(self.view.events.values_list("kind", "target")), [(EventKind.DOWNLOAD, "Equipment list")])

    def test_a_stored_file_download_is_named_by_its_file_name(self):
        """A stored file, such as a source's saved copy, is counted by its file name."""
        self.report(k="click", h="http://testserver/media/captures/2026/press%20release.pdf")
        self.report(k="click", h="http://testserver/media/")
        self.assertEqual(
            list(self.view.events.values_list("kind", "target")), [(EventKind.DOWNLOAD, "press release.pdf")]
        )

    def test_clicks_per_view_are_capped(self):
        """A replayed report cannot inflate the clicks."""
        for _n in range(40):
            self.report(k="click", h="mailto:a@example.com")
        self.assertEqual(self.view.events.count(), 30)

    def test_a_forged_or_foreign_token_changes_nothing(self):
        """Only the token the page was served with can describe its page view."""
        self.token = "not-a-token"
        self.assertEqual(self.report(k="load", w=400).status_code, 204)
        self.token = sign_page_view(PageView().id)  # signed, but no such view
        self.assertEqual(self.report(k="load", w=400).status_code, 204)
        self.view.refresh_from_db()
        self.assertFalse(self.view.script_ran)

    def test_nonsense_is_refused(self):
        """Not JSON, not an object, too long, an unknown kind, or a GET."""
        self.assertEqual(self.post("not json").status_code, 400)
        self.assertEqual(self.post("[]").status_code, 400)
        self.assertEqual(self.post("x" * 5000).status_code, 400)
        self.assertEqual(self.report(k="explode").status_code, 400)
        self.assertEqual(self.client.get("/site-activity/", **BROWSER).status_code, 405)

    def test_crafted_numbers_and_tokens_are_not_server_errors(self):
        """Odd tokens and infinite numbers are ignored, not a crash."""
        self.assertEqual(self.post('{"t": 1, "k": "load"}').status_code, 204)
        self.assertEqual(self.post('{"t": ["x"], "k": "load"}').status_code, 204)
        body = f'{{"t": "{self.token}", "k": "leave", "s": Infinity, "d": -1e999}}'
        self.assertEqual(self.post(body).status_code, 204)
        body = f'{{"t": "{self.token}", "k": "load", "w": 1e999}}'
        self.assertEqual(self.post(body).status_code, 204)


class ClassificationTests(SimpleTestCase):
    """The small rules behind the reports."""

    def test_screen_classes(self):
        """Widths fall into five classes; anything else into none."""
        self.assertEqual(screen_class(390), Screen.SMALL)
        self.assertEqual(screen_class(1024), Screen.MEDIUM)
        self.assertEqual(screen_class(1440), Screen.LARGE)
        self.assertEqual(screen_class(2560), Screen.HUGE)
        self.assertEqual(screen_class("wide"), "")

    def test_link_classification_rules(self):
        """WhatsApp's other address counts; this site's own pages and nonsense do not."""
        self.assertEqual(classify_link("https://api.whatsapp.com/send?text=x", "x.in"), (EventKind.WHATSAPP, ""))
        self.assertIsNone(classify_link("https://www.x.in/statements/", "x.in"))
        self.assertIsNone(classify_link(None, "x.in"))
