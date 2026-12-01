"""
What the site records about its own use (docs/spec.md, section 4b).

Taken from the Simple Law website's analytics app, on the owner's request
of 29 November 2026, at its first level of measurement only ("level A"):
nothing about the person. For every visitor alike: which page, when, the
referring site's domain, campaign tags, browser and device family, screen
size class, preferred language, a country worked out from the browser's
time zone, time on page, scroll depth, and clicks on links to other sites,
downloads and the WhatsApp button. No cookie is set and the IP address is
never read, so there is no consent banner.

Simple Law's two further levels, which need a visitor's consent (a city
from the IP address, and a random identifier in a cookie that links one
visitor's page views), were not taken over. Their models (Visitor and the
consent notice) and fields (region, city, visitor, consent) are left out.

── The models ───────────────────────────────────────────────────────────
    PageView    one row per HTML page served to a browser
    Event       one click on a link to another site, a download or WhatsApp
    ServerHit   one row per request, for the site-health reports
    DailyTotal  per-day counts that outlive the raw rows

Raw rows are kept for 13 months and then deleted by the nightly job
(analytics/tasks.py); `DailyTotal` keeps the counts for good.
"""

import uuid

from django.db import models
from django.utils import timezone

# ── Choices shared by the models and the dashboard ──────────────────────


class Device(models.TextChoices):
    """The device family, worked out from the User-Agent string."""

    PHONE = "phone", "Phone"
    TABLET = "tablet", "Tablet"
    DESKTOP = "desktop", "Desktop"
    OTHER = "other", "Other"


class Screen(models.TextChoices):
    """
    The screen's width class, reported by the page script.

    A class rather than the exact width: the exact pair of numbers is one
    more thing that helps tell one device from another, and nothing on the
    dashboard needs it. The boundaries are Simple Law's breakpoints (640px
    and 1025px) plus two common desktop widths; Nuna's own (720px and
    900px, website/static/website/site.css) fall inside the first two.
    """

    SMALL = "small", "Phone-sized (up to 640px)"
    MEDIUM = "medium", "Tablet-sized (641–1024px)"
    LARGE = "large", "Laptop-sized (1025–1440px)"
    XLARGE = "xlarge", "Desktop-sized (1441–1920px)"
    HUGE = "huge", "Larger than 1920px"


class EventKind(models.TextChoices):
    """
    What was clicked.

    Nuna's pages have no email or phone buttons today; the two kinds stay
    so that a mailto: or tel: link added later is counted without a change
    here.
    """

    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    PHONE = "phone", "Phone call"
    OUTBOUND = "outbound", "Link to another site"
    DOWNLOAD = "download", "File download"


# ── Measurements ────────────────────────────────────────────────────────


class PageView(models.Model):
    """
    One HTML page served to a browser.

    Created by the middleware when the page is served, with everything the
    server can see; completed by the page script (`script_ran`, screen
    class, time zone country, time on page, scroll depth) if the browser
    runs it. A row the script never completed is most often a bot posing
    as a browser, which is why the dashboard counts only completed rows by
    default.

    The primary key is random, and is what the page script is handed (in
    a signed token) to say which row it is completing — a sequential id
    would let anyone guess the next one.

    The path is stored without its query string. Campaign tags are pulled
    out of it first; everything else in a query string — a search term, a
    filter, a token in a shared link — is not kept.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=timezone.now, db_index=True)

    # ── Where ───────────────────────────────────────────────────────────
    # Set only for Wagtail's own pages (the home page, "How we check" …).
    # The pages of fact sheets and actions, the lists and search are not
    # Wagtail pages, so for them only the path is kept.
    page = models.ForeignKey(
        "wagtailcore.Page",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The Wagtail page, when the address was one.",
    )
    path = models.CharField(max_length=512)
    # The reader's interface language ("en" or "ml", the header's switch),
    # as the page was served. Every page shows both languages; this says
    # which one the menus and labels were in.
    locale = models.CharField(max_length=16, blank=True, help_text="The interface language the page was served in.")

    # ── How they arrived ────────────────────────────────────────────────
    is_visit = models.BooleanField(
        default=False,
        help_text=(
            "True when the visitor arrived from another site or directly, "
            "rather than by following a link on this one: the first page "
            "of a visit."
        ),
    )
    referrer_domain = models.CharField(
        max_length=255,
        blank=True,
        help_text=(
            "The referring site's domain only, never the full address, which "
            "can carry search terms or email addresses."
        ),
    )
    utm_source = models.CharField(max_length=100, blank=True)
    utm_medium = models.CharField(max_length=100, blank=True)
    utm_campaign = models.CharField(max_length=100, blank=True)

    # ── Where they are: the country only, from the browser's time zone ──
    country = models.CharField(max_length=2, blank=True)

    # ── What they use ───────────────────────────────────────────────────
    language = models.CharField(max_length=16, blank=True, help_text="The browser's first preferred language.")
    browser = models.CharField(max_length=50, blank=True)
    os = models.CharField(max_length=50, blank=True)
    device = models.CharField(max_length=10, choices=Device.choices, default=Device.OTHER)
    screen = models.CharField(max_length=10, choices=Screen.choices, blank=True)

    # ── What they did (filled in by the page script) ────────────────────
    seconds_visible = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Seconds the page was on screen (not merely open in a tab).",
    )
    scroll_depth = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="How far down the page they got, in percent."
    )
    script_ran = models.BooleanField(
        default=False,
        help_text="The page script reported back, so this was very likely a person.",
    )

    class Meta:
        indexes = [models.Index(fields=["path", "created"])]
        # The one permission the dashboard checks. On PageView rather than
        # a model of its own because it is the data it guards. No group is
        # given it: Nuna has one editor, a superuser, who has every
        # permission (decided 29 November 2026: the dashboard is for
        # superusers only).
        permissions = [("view_dashboard", "Can view the analytics dashboard")]

    def __str__(self):
        """Shown in lists: the path and when, for example "/C-1/ at 2026-11-29 10:00"."""
        return f"{self.path} at {self.created:%Y-%m-%d %H:%M}"


class Event(models.Model):
    """
    One click worth counting: the WhatsApp button, a link to another site
    (a source's original, a saved copy at the Internet Archive), or a file
    download (a stored copy, a document).

    `target` never holds an email address or a phone number — only which
    kind of link was followed. For a link to another site it is that
    site's domain; for a download, the file's or document's name.
    """

    # CASCADE: a click belongs to its page view and goes with it after
    # 13 months.
    page_view = models.ForeignKey(PageView, on_delete=models.CASCADE, related_name="events")
    created = models.DateTimeField(default=timezone.now, db_index=True)
    kind = models.CharField(max_length=10, choices=EventKind.choices)
    target = models.CharField(max_length=255, blank=True)

    def __str__(self):
        """Shown in lists: the kind and target, for example "Link to another site example.org"."""
        return f"{self.get_kind_display()} {self.target}".strip()


class ServerHit(models.Model):
    """
    One request Django answered, for the site-health reports: response
    times, 404s and server errors, and crawler activity.

    Recorded for every request that reaches Django except the admin, the
    analytics endpoint itself, static and uploaded files, and logged-in
    users.
    """

    created = models.DateTimeField(default=timezone.now, db_index=True)
    path = models.CharField(max_length=512)
    status = models.PositiveSmallIntegerField()
    duration_ms = models.PositiveIntegerField()
    crawler = models.CharField(
        max_length=100,
        blank=True,
        help_text="The crawler's or tool's name; blank for a browser.",
    )

    def __str__(self):
        """Shown in lists: the status and path, for example "404 /old-page/"."""
        return f"{self.status} {self.path}"


class DailyTotal(models.Model):
    """
    A day's count for one thing — page views of /statements/, visits from
    facebook.com — written by the nightly job.

    The raw rows above are deleted after 13 months; these are what remain,
    so the dashboard can still show how a year compared with the last. One
    generic table rather than one per report: every report is "how many,
    per day, per key".
    """

    date = models.DateField()
    metric = models.CharField(max_length=40)
    key = models.CharField(max_length=255, blank=True)
    count = models.PositiveIntegerField()

    class Meta:
        constraints = [
            # One count per day, metric and key; the nightly job replaces it
            # rather than adding a second.
            models.UniqueConstraint(fields=["date", "metric", "key"], name="analytics_dailytotal_unique")
        ]
        indexes = [models.Index(fields=["metric", "date"])]

    def __str__(self):
        """Shown in lists, for example "2026-11-29 pageviews : 42"."""
        return f"{self.date} {self.metric} {self.key}: {self.count}"
