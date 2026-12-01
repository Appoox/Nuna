"""
What every page of the site is given: the reader's language, the menus and the footer.

Django runs this for every template drawn with a request, the admin's
included, so everything that needs the database is worked out only when a
template actually uses it (Django's SimpleLazyObject and functools'
cached_property).
"""

from functools import cached_property

from django.urls import reverse
from django.utils.functional import SimpleLazyObject

from . import queries
from .labels import SITE_NAME
from .text import ENGLISH, MALAYALAM, interface_language, pick


class SiteDetails:
    """The parts of the site shown on every page: links, the topics menu and the footer."""

    def __init__(self, request):
        """Remember the request; nothing is looked up yet."""
        self.request = request
        self.name = SITE_NAME
        self.language = interface_language(request)

    @property
    def host(self):
        """The site's own address without "https://", as the footer shows it."""
        return self.request.get_host()

    @cached_property
    def home(self):
        """The home page (a Wagtail page), or None if it has not been created."""
        from .models import HomePage

        return HomePage.objects.live().first()

    def _page_url(self, field):
        """The address of one of the pages the home page links to, if it is published."""
        home = self.home
        page = getattr(home, field, None) if home else None
        if page is None or not page.live:
            return None
        return page.url

    @cached_property
    def how_we_check_url(self):
        """The address of the "How we check" page, or None."""
        return self._page_url("how_we_check_page")

    @cached_property
    def about_url(self):
        """The address of the "About this site" page, or None."""
        return self._page_url("about_page")

    @cached_property
    def corrections_url(self):
        """The address of the corrections page, or None."""
        return self._page_url("corrections_page")

    @cached_property
    def footer_text(self):
        """The footer's line in the reader's language, and the other (see text.pick)."""
        if self.home is None:
            return None
        return pick(self.home, "footer_text", self.language)

    @cached_property
    def footer_text_other(self):
        """The footer's line in the language `footer_text` did not use, for the second line."""
        if self.home is None:
            return None
        other = ENGLISH if self.footer_text.lang == MALAYALAM else MALAYALAM
        return pick(self.home, "footer_text", other) if getattr(self.home, f"footer_text_{other}") else None

    @cached_property
    def topics(self):
        """Every topic in use, with its number of statements, for the Topics menu."""
        return queries.topics_with_counts()

    def language_url(self, language):
        """The address that switches the interface to `language` and comes back to this page."""
        return reverse("website:language", kwargs={"language": language}) + "?next=" + self.request.get_full_path()

    @property
    def english_url(self):
        """Switch to English."""
        return self.language_url(ENGLISH)

    @property
    def malayalam_url(self):
        """Switch to Malayalam."""
        return self.language_url(MALAYALAM)


def site(request):
    """Add `site` (see SiteDetails) and `ui_lang`, the reader's interface language."""
    return {
        "site": SimpleLazyObject(lambda: SiteDetails(request)),
        # Only reads a cookie, so it needs no delay.
        "ui_lang": interface_language(request),
    }
