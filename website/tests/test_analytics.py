"""
The analytics page script on the public pages (website/templates/website/
base.html, analytics/templatetags/analytics_tags.py): every page carries
it, an entry's page is counted, the interface language is recorded, and a
search's words are not.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from analytics.models import PageView
from website.text import LANGUAGE_COOKIE

from .utils import make_action, make_sheet

#: A desktop browser's User-Agent: crawlers are not counted as page views.
BROWSER = {
    "HTTP_USER_AGENT": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
    )
}


class AnalyticsOnPublicPagesTests(TestCase):
    """What the public site hands the analytics app."""

    def visit(self, address):
        """Fetch a public page as a browser, and return its page view."""
        response = self.client.get(address, **BROWSER)
        self.assertEqual(response.status_code, 200, address)
        return response, PageView.objects.order_by("-created").first()

    def test_every_public_page_carries_the_script_and_is_counted(self):
        """The home page, the lists, search, the text pages and an entry's page."""
        sheet = make_sheet()
        action = make_action()
        addresses = [
            "/",
            "/statements/",
            "/words-vs-actions/",
            "/search/?q=hospital",
            "/how-we-check/",
            "/about/",
            "/corrections/",
            self.entry_address(sheet),
            self.entry_address(action),
        ]
        for address in addresses:
            with self.subTest(address=address):
                before = PageView.objects.count()
                response, _view = self.visit(address)
                self.assertContains(response, 'src="/static/analytics/js/site-activity.js"')
                self.assertContains(response, 'data-endpoint="/site-activity/"')
                self.assertEqual(PageView.objects.count(), before + 1)

    def entry_address(self, entry):
        """An entry's public address, with its slug."""
        return reverse("website:entry", kwargs={"public_id": entry.display_id(), "slug": entry.slug})

    def test_an_entry_page_is_recorded_by_its_address(self):
        """An entry's page is not a Wagtail page, so it is counted by its path alone."""
        sheet = make_sheet()
        address = self.entry_address(sheet)
        _response, view = self.visit(address)
        self.assertEqual(view.path, address)
        self.assertIsNone(view.page_id)

    def test_the_interface_language_is_recorded(self):
        """A page shown in Malayalam is recorded as such."""
        self.client.cookies[LANGUAGE_COOKIE] = "ml"
        _response, view = self.visit("/statements/")
        self.assertEqual(view.locale, "ml")

    def test_search_words_are_not_recorded(self):
        """Only the search page's path is kept, never what was searched for."""
        _response, view = self.visit("/search/?q=secret+words")
        self.assertEqual(view.path, "/search/")
        self.assertFalse(PageView.objects.filter(path__contains="secret").exists())

    def test_the_admin_preview_is_not_counted(self):
        """The admin's preview of an entry draws the public page, but is not a page view."""
        user = get_user_model().objects.create_superuser("editor", "editor@example.com", "not-a-real-password")
        self.client.force_login(user)
        sheet = make_sheet()
        response = self.client.get(
            reverse("wagtailsnippets_entries_factsheet:preview_on_edit", args=[sheet.pk]), **BROWSER
        )
        self.assertFalse(PageView.objects.exists())
        # Any page drawn there carries no token, so its script reports nothing.
        self.assertNotRegex(response.content.decode(), r'data-token="[^"]+"')
