"""
What is read from a request: the browser's family, the referring domain,
the first preferred language and the country from the time zone. Each is a
pure function; the raw header is never stored (analytics/client.py).
"""

from pathlib import Path

from django.test import RequestFactory, SimpleTestCase, override_settings

from analytics import client
from analytics.models import Device

from .utils import CHROME, GOOGLEBOT, IPHONE


class AgentParsingTests(SimpleTestCase):
    """The User-Agent string, reduced to families and a device class."""

    def test_browsers_get_a_family_and_a_device_class(self):
        """Chrome on Windows is a desktop; an iPhone a phone; an iPad a tablet."""
        desktop = client.parse_agent(CHROME)
        self.assertEqual(
            (desktop.browser, desktop.os, desktop.device, desktop.crawler),
            ("Chrome", "Windows", Device.DESKTOP, ""),
        )
        self.assertEqual(client.parse_agent(IPHONE).device, Device.PHONE)
        ipad = client.parse_agent(
            "Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
        )
        self.assertEqual(ipad.device, Device.TABLET)

    def test_crawlers_and_tools_are_named_and_not_browsers(self):
        """Crawlers and scripts get a name, so they are kept out of the page views."""
        self.assertEqual(client.parse_agent(GOOGLEBOT).crawler, "Googlebot")
        self.assertEqual(client.parse_agent("curl/8.5.0").crawler, "curl")
        self.assertEqual(client.parse_agent("").crawler, "No user agent")
        # ua-parser knows this one only as a generic "crawler"; it is named
        # from its own product token.
        meta = client.parse_agent(
            "meta-externalagent/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)"
        )
        self.assertEqual(meta.crawler, "meta-externalagent")
        self.assertTrue(client.is_ai_crawler("GPTBot"))
        self.assertFalse(client.is_ai_crawler("Googlebot"))


@override_settings(ALLOWED_HOSTS=["nuna.example"])
class RequestFactsTests(SimpleTestCase):
    """The referring domain, the campaign tags, the language and the country."""

    def request(self, path="/", **meta):
        """A GET request to this site (nuna.example) with the given headers."""
        return RequestFactory().get(path, HTTP_HOST="nuna.example", **meta)

    def test_only_the_referring_domain_is_kept(self):
        """A search's address is reduced to the search engine's domain."""
        request = self.request(HTTP_REFERER="https://www.google.com/search?q=mri+scanners+kerala")
        self.assertEqual(client.referrer(request), ("google.com", False))

    def test_a_link_on_this_site_is_internal(self):
        """A link followed on this site, with or without www., is not a new visit."""
        request = self.request(HTTP_REFERER="https://nuna.example/statements/")
        self.assertEqual(client.referrer(request), ("", True))
        www = self.request(HTTP_REFERER="https://www.nuna.example/statements/")
        self.assertEqual(client.referrer(www), ("", True))

    def test_nonsense_referrers_are_ignored(self):
        """Addresses that are not web addresses give no domain."""
        for value in ["", "javascript:alert(1)", "http://[::1", "not a url"]:
            self.assertEqual(client.referrer(self.request(HTTP_REFERER=value))[0], "")

    def test_only_the_three_campaign_tags_are_kept(self):
        """utm_source, utm_medium and utm_campaign; nothing else of the query."""
        request = self.request("/?utm_source=whatsapp&utm_medium=share&utm_campaign=x&q=secret")
        self.assertEqual(
            client.campaign(request),
            {"utm_source": "whatsapp", "utm_medium": "share", "utm_campaign": "x"},
        )

    def test_first_language_only(self):
        """Only the browser's first preferred language, never the whole list."""
        request = self.request(HTTP_ACCEPT_LANGUAGE="ml-IN,ml;q=0.9,en;q=0.8")
        self.assertEqual(client.preferred_language(request), "ml-in")
        self.assertEqual(client.preferred_language(self.request(HTTP_ACCEPT_LANGUAGE="*")), "")

    def test_country_from_time_zone(self):
        """The time zone gives the country; anything else gives none."""
        self.assertEqual(client.country_from_timezone("Asia/Kolkata"), "IN")
        # The old name some browsers still report.
        self.assertEqual(client.country_from_timezone("Asia/Calcutta"), "IN")
        self.assertEqual(client.country_from_timezone("Europe/London"), "GB")
        for nothing in ["UTC", "Mars/Olympus", None, 42, "x" * 100]:
            self.assertEqual(client.country_from_timezone(nothing), "")


class NoAddressReadTests(SimpleTestCase):
    """Nuna measures at the first level only: the IP address is never read."""

    def test_no_code_in_the_app_reads_the_address(self):
        """
        No module of the app (tests aside) names the headers that carry a
        visitor's address. A guard against bringing back Simple Law's
        location lookup by accident.
        """
        app = Path(__file__).resolve().parent.parent
        for source in app.rglob("*.py"):
            if "tests" in source.relative_to(app).parts:
                continue
            text = source.read_text(encoding="utf-8")
            for name in ("REMOTE_ADDR", "X_FORWARDED_FOR", "X-Forwarded-For"):
                with self.subTest(source=source.name, name=name):
                    self.assertNotIn(name, text)
