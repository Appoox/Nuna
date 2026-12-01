"""
Helpers shared by the analytics tests.

Taken, cut down, from the Simple Law website's analytics tests: Nuna has no
consent notice, no location database and no city list, so the helpers for
them are left out.
"""

import re

from django.test import TestCase

from analytics.models import PageView

#: A desktop browser, a phone and a crawler, as their User-Agent strings.
CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
)
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

#: What every request from "a browser" carries in these tests.
BROWSER = {"HTTP_USER_AGENT": CHROME}


def token_in(response):
    """The signed page view id the tracking tag put in the page, or ""."""
    match = re.search(r'data-token="([^"]*)"', response.content.decode())
    return match.group(1) if match else ""


class AnalyticsTestCase(TestCase):
    """A test case with a browser to visit pages with."""

    def visit(self, path="/", **extra):
        """Fetch `path` as a desktop browser would."""
        return self.client.get(path, **{**BROWSER, **extra})

    def latest(self):
        """The newest page view recorded."""
        return PageView.objects.order_by("-created").first()
