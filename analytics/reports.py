"""
The dashboard's numbers (docs/spec.md, section 4b): every query the
analytics dashboard and its CSV export make, in one place, against one set
of filters.

Everything is computed from the raw rows for the chosen period — they
are kept 13 months, which covers every preset — except the long-term
chart, which reads the `DailyTotal`s the nightly job writes and so goes
back as far as the site has been measured. A comparison period that
reaches back past those 13 months (the year before "Last 12 months") is
shown as unavailable rather than compared with the little that is left
of it; custom periods start no earlier than the oldest raw rows.

── What is counted ───────────────────────────────────────────────────────
By default only page views the page script confirmed (`script_ran`):
those are browsers that ran JavaScript, which bots posing as browsers
mostly do not. "All browsers" counts every page view served to something
that did not say it was a crawler.

Nobody is counted as a person: Nuna measures at the first level only, with
no identifier, so there are page views and visits but no visitors. Taken
from the Simple Law website's analytics app without its reports on
visitors who consented (returning visitors, journeys, cities, the consent
split).
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.db.models import Avg, Count, FloatField, Q, Sum
from django.db.models.aggregates import Aggregate
from django.db.models.functions import TruncDay, TruncHour, TruncMonth
from django.templatetags.static import static
from django.utils import timezone
from django.utils.translation import get_language_info

from .client import country_names, is_ai_crawler
from .models import DailyTotal, Device, Event, EventKind, PageView, Screen, ServerHit
from .tasks import retention_cutoff

#: The period presets, in the order the filter row shows them.
RANGES = [
    ("today", "Today"),
    ("7d", "Last 7 days"),
    ("30d", "Last 30 days"),
    ("90d", "Last 90 days"),
    ("12m", "Last 12 months"),
    ("custom", "Custom"),
]
RANGE_DAYS = {"7d": 7, "30d": 30, "90d": 90, "12m": 365}

#: Rows in each top list.
TOP = 10

DIRECT = "(direct)"


class Percentile(Aggregate):
    """PostgreSQL's percentile_cont: the median is Percentile(field, 0.5)."""

    function = "percentile_cont"
    template = "%(function)s(%(fraction)s) WITHIN GROUP (ORDER BY %(expressions)s)"
    output_field = FloatField()

    def __init__(self, expression, fraction, **extra):
        """`fraction` is the percentile as a fraction: 0.5 for the median, 0.95 for p95."""
        super().__init__(expression, fraction=float(fraction), **extra)


# ── Filters ─────────────────────────────────────────────────────────────


@dataclass
class Filters:
    """The period, the comparison period, the count mode and any drill-down."""

    range: str
    start: datetime
    end: datetime
    previous_start: datetime
    previous_end: datetime
    #: "confirmed" (the page script ran) or "all".
    mode: str = "confirmed"
    page: str = ""
    source: str = ""
    country: str = ""
    device: str = ""
    first_day: date | None = None
    last_day: date | None = None
    errors: list = field(default_factory=list)

    @property
    def comparable(self):
        """
        Whether the previous period still has its raw rows: false for the
        year before "Last 12 months" once the site is over 13 months old.
        """
        return self.previous_start >= retention_cutoff()

    @property
    def hourly(self):
        """One-day periods are charted by the hour, longer ones by the day."""
        return self.end - self.start <= timedelta(days=1)

    @property
    def comparison(self):
        """How the previous period is described: "the 30 days before"."""
        days = (self.end - self.start).days
        return "the day before" if days == 1 else f"the {days} days before"

    @property
    def drilldown_params(self):
        """The drill-down filters as (name, value), for hidden form fields."""
        return [
            (key, value)
            for key, value in [
                ("page", self.page),
                ("source", self.source),
                ("country", self.country),
                ("device", self.device),
            ]
            if value
        ]

    @property
    def drilldown(self):
        """The active page/source/country/device filters, for the chips."""
        names = country_names()
        chips = []
        if self.page:
            chips.append(("page", "Page", self.page))
        if self.source:
            chips.append(
                ("source", "Source", "Direct" if self.source == DIRECT else self.source)
            )
        if self.country:
            chips.append(("country", "Country", names.get(self.country, self.country)))
        if self.device:
            chips.append(("device", "Device", Device(self.device).label))
        return chips

    def query(self, **changes):
        """The GET parameters for these filters, with `changes` applied."""
        params = {
            "range": self.range,
            "mode": self.mode,
            "page": self.page,
            "source": self.source,
            "country": self.country,
            "device": self.device,
        }
        if self.range == "custom":
            params["from"] = self.first_day.isoformat()
            params["to"] = self.last_day.isoformat()
        params.update(changes)
        return {key: value for key, value in params.items() if value}


def _day_start(day):
    """The first moment of a day in the site's time zone (India)."""
    return timezone.make_aware(datetime.combine(day, time.min))


def parse_filters(params, now=None):
    """Filters from a GET QueryDict, falling back to the last 30 days."""
    now = timezone.localtime(now or timezone.now())
    today = now.date()
    errors = []

    chosen = params.get("range", "30d")
    if chosen not in dict(RANGES):
        chosen = "30d"

    first_day = last_day = today
    if chosen == "custom":
        # The oldest day there are raw rows for; earlier ones are only in
        # the long-term totals.
        oldest = timezone.localtime(retention_cutoff(now)).date()
        try:
            first_day = date.fromisoformat(params.get("from", ""))
            last_day = date.fromisoformat(params.get("to", ""))
        except ValueError:
            # Stay on "Custom", so the date fields the message refers to
            # are still on the page.
            errors.append("Enter both dates of a custom period.")
            first_day = today - timedelta(days=29)
        else:
            if last_day < first_day:
                first_day, last_day = last_day, first_day
            last_day = min(last_day, today)
            if first_day < oldest:
                errors.append(
                    "Detailed records go back 13 months, so the period starts "
                    f"on {oldest:%-d %B %Y}. Older months are in the chart at "
                    "the bottom."
                )
            first_day = min(max(first_day, oldest), last_day)
            last_day = max(last_day, first_day)
    elif chosen != "today":
        first_day = today - timedelta(days=RANGE_DAYS[chosen] - 1)

    start = _day_start(first_day)
    end = _day_start(last_day + timedelta(days=1))
    length = end - start

    mode = params.get("mode", "confirmed")
    device = params.get("device", "")
    return Filters(
        range=chosen,
        start=start,
        end=end,
        previous_start=start - length,
        previous_end=start,
        mode=mode if mode in {"confirmed", "all"} else "confirmed",
        page=params.get("page", "")[:512],
        source=params.get("source", "")[:255],
        country=params.get("country", "")[:2].upper(),
        device=device if device in Device.values else "",
        first_day=first_day,
        last_day=last_day,
        errors=errors,
    )


def _view_conditions(filters, prefix=""):
    """The drill-down and count-mode conditions, optionally through a relation."""
    conditions = {}
    if filters.mode == "confirmed":
        conditions["script_ran"] = True
    if filters.page:
        conditions["path"] = filters.page
    if filters.source:
        conditions["referrer_domain"] = (
            "" if filters.source == DIRECT else filters.source
        )
        conditions["is_visit"] = True
    if filters.country:
        conditions["country"] = filters.country
    if filters.device:
        conditions["device"] = filters.device
    return {prefix + key: value for key, value in conditions.items()}


def page_views(filters, previous=False):
    """The page views of the period (or the previous one), with the filters applied."""
    start, end = (
        (filters.previous_start, filters.previous_end)
        if previous
        else (filters.start, filters.end)
    )
    return PageView.objects.filter(
        created__gte=start, created__lt=end, **_view_conditions(filters)
    )


def events(filters):
    """The clicks of the period, on page views that pass the filters."""
    return Event.objects.filter(
        created__gte=filters.start,
        created__lt=filters.end,
        **_view_conditions(filters, "page_view__"),
    )


def server_hits(filters):
    """The requests of the period; a page filter narrows them, the others do not apply."""
    hits = ServerHit.objects.filter(created__gte=filters.start, created__lt=filters.end)
    if filters.page:
        hits = hits.filter(path=filters.page)
    return hits


# ── Headline numbers ────────────────────────────────────────────────────


def _change(current, previous):
    """Percentage change, or None when there is nothing to compare with."""
    if current is None or not previous:
        return None
    return round((current - previous) / previous * 100)


def _summary(views):
    """The headline figures of a set of page views."""
    return views.aggregate(
        page_views=Count("pk"),
        visits=Count("pk", filter=Q(is_visit=True)),
        seconds=Avg("seconds_visible"),
        depth=Avg("scroll_depth"),
    )


def headline(filters):
    """The tiles at the top, each with the previous period's figure."""
    current = _summary(page_views(filters))
    previous = (
        _summary(page_views(filters, previous=True))
        if filters.comparable
        else dict.fromkeys(current)
    )
    tiles = [
        ("Page views", "page_views", "number"),
        ("Visits", "visits", "number"),
        ("Average time on page", "seconds", "duration"),
        ("Average scroll depth", "depth", "percent"),
    ]
    return [
        {
            "label": label,
            "value": current[key],
            "previous": previous[key],
            "change": _change(current[key], previous[key]),
            "format": kind,
        }
        for label, key, kind in tiles
    ]


def right_now(filters, now=None):
    """Page views in the last five minutes, and where."""
    since = (now or timezone.now()) - timedelta(minutes=5)
    recent = PageView.objects.filter(created__gte=since)
    if filters.mode == "confirmed":
        recent = recent.filter(script_ran=True)
    return {
        "count": recent.count(),
        "pages": list(
            recent.values_list("path").annotate(n=Count("pk")).order_by("-n")[:5]
        ),
    }


# ── Trend ───────────────────────────────────────────────────────────────


def _buckets(filters, start, end):
    """Every hour or day in [start, end), so a quiet one still shows as 0."""
    step = timedelta(hours=1) if filters.hourly else timedelta(days=1)
    moments, moment = [], timezone.localtime(start)
    while moment < end:
        moments.append(moment)
        moment = timezone.localtime(moment + step)
    return moments


def _counts_by_bucket(filters, views):
    trunc = TruncHour if filters.hourly else TruncDay
    rows = (
        views.annotate(bucket=trunc("created"))
        .values("bucket")
        .annotate(page_views=Count("pk"), visits=Count("pk", filter=Q(is_visit=True)))
    )
    return {timezone.localtime(row["bucket"]): row for row in rows}


def trend(filters):
    """
    Page views and visits per hour or day, with the previous period's page
    views aligned point for point — one axis, since all three are counts.
    """
    current = _counts_by_bucket(filters, page_views(filters))
    previous = (
        _counts_by_bucket(filters, page_views(filters, previous=True))
        if filters.comparable
        else None
    )
    now_buckets = _buckets(filters, filters.start, filters.end)
    then_buckets = _buckets(filters, filters.previous_start, filters.previous_end)
    label_format = "%H:%M" if filters.hourly else "%d %b"
    now = timezone.now()
    points = []
    for index, moment in enumerate(now_buckets):
        row = current.get(moment, {})
        then = then_buckets[index] if index < len(then_buckets) else None
        # An hour that has not happened yet is no data, not zero — the
        # line stops at now instead of dropping to the axis.
        future = moment > now
        points.append(
            {
                "label": moment.strftime(label_format),
                "page_views": None if future else row.get("page_views", 0),
                "visits": None if future else row.get("visits", 0),
                "previous": (
                    previous.get(then, {}).get("page_views", 0)
                    if previous is not None and then
                    else None
                ),
            }
        )
    return points


# ── Top lists ───────────────────────────────────────────────────────────


@dataclass
class TopList:
    """One ranked table on the dashboard, and one CSV export."""

    slug: str
    title: str
    column: str
    rows: list
    #: The GET parameter a row's link sets, for drilling down; "" if none.
    drill: str = ""
    note: str = ""
    #: How many rows show before a "Show all" button; None shows them all.
    #: The rest are still in the page (and the CSV), marked data-extra, so
    #: without the dashboard's script every row is simply visible.
    shown: int | None = None
    #: A data- attribute each row carries with its key, so a script can
    #: find a row by it (the globe finds a country's row: data-country).
    row_data: str = ""

    @property
    def total(self):
        """The sum of the rows' counts."""
        return sum(row["count"] for row in self.rows) or 0


def _ranked(queryset, field, limit=TOP):
    """(value, count) pairs for `field`, most first, blanks left out."""
    return list(
        queryset.exclude(**{field: ""})
        .values_list(field)
        .annotate(n=Count("pk"))
        .order_by("-n", field)[:limit]
    )


def _ranked_rows(queryset, field, label=None, limit=TOP):
    """
    The top rows for `field`, each with its share of the whole queryset —
    not of the ten rows shown, which would always add up to 100% — so a
    row whose value is unknown still counts towards the total. `limit`
    None returns every value.
    """
    return _rows(_ranked(queryset, field, limit), label, total=queryset.count())


def _rows(pairs, label=None, total=None):
    """[{key, label, count, share}] from (key, count) pairs."""
    total = total if total is not None else sum(count for _key, count in pairs)
    return [
        {
            "key": key,
            "label": label(key) if label else key,
            "count": count,
            "share": round(count / total * 100) if total else 0,
        }
        for key, count in pairs
    ]


def _language_name(code):
    """A language's English name from its code ("ml" → "Malayalam"), or the code itself."""
    try:
        return get_language_info(code)["name"]
    except KeyError:
        return code


def top_lists(filters):
    """The ranked tables of "Pages, sources and audience", and the Countries list."""
    views = page_views(filters)
    visits = views.filter(is_visit=True)
    visit_count = visits.count()
    names = country_names()
    device_labels = dict(Device.choices)
    screen_labels = dict(Screen.choices)

    # The Countries list ignores the country drill-down (as in Simple
    # Law): under ?country=IN it still lists every country, with the
    # world's counts and shares — the globe's figures — and marks India's
    # row; every other filter still applies to it. Every other list here
    # shows India only.
    world_views = page_views(replace(filters, country="")) if filters.country else views
    countries = _ranked_rows(
        world_views, "country", lambda key: names.get(key, key), None
    )
    for row in countries:
        # The row the dashboard is drilled down to: marked in the list
        # (top_list.html), and never hidden behind its "Show all".
        row["selected"] = bool(filters.country) and row["key"] == filters.country
    if filters.country and not any(row["selected"] for row in countries):
        # A country with no page views in the period (the period form
        # keeps the drill-down when the period changes) still gets its
        # row, at 0 and marked, last: otherwise no row would be marked and
        # the list would look unfiltered beside cards that read "Nothing
        # in this period". The CSV, which follows the list, has it too.
        countries.append(
            {
                "key": filters.country,
                "label": names.get(filters.country, filters.country),
                "count": 0,
                "share": 0,
                "selected": True,
            }
        )

    page_titles = dict(
        views.exclude(page=None).values_list("path", "page__title").distinct()
    )

    sources = list(
        visits.values_list("referrer_domain")
        .annotate(n=Count("pk"))
        .order_by("-n", "referrer_domain")[:TOP]
    )
    sources = [((key or DIRECT), n) for key, n in sources]

    campaigns = list(
        visits.exclude(utm_source="", utm_medium="", utm_campaign="")
        .values_list("utm_campaign", "utm_source", "utm_medium")
        .annotate(n=Count("pk"))
        .order_by("-n")[:TOP]
    )

    def page_label(path):
        """A Wagtail page's title with its path; an entry's or list's path alone."""
        title = page_titles.get(path)
        return f"{title} — {path}" if title else path

    return [
        TopList(
            "pages", "Pages", "Page", _ranked_rows(views, "path", page_label), "page"
        ),
        TopList(
            "entry-pages",
            "Entry pages",
            "Page",
            _ranked_rows(visits, "path", page_label),
            "page",
            "Where visits started.",
        ),
        TopList(
            "sources",
            "Where visits came from",
            "Site",
            _rows(
                sources,
                lambda key: "Direct, or not stated" if key == DIRECT else key,
                total=visit_count,
            ),
            "source",
        ),
        TopList(
            "campaigns",
            "Campaigns",
            "Campaign · source · medium",
            _rows(
                [(" · ".join(filter(None, key)), n) for *key, n in campaigns],
                total=visit_count,
            ),
            "",
            "From utm_ tags on links to the site.",
        ),
        # Every country, not the top ten: the first ten show, a button
        # shows the rest, and the CSV has them all. Each row carries its
        # code, so the globe beside it can find it.
        TopList(
            "countries",
            "Countries",
            "Country",
            countries,
            "country",
            "From the browser's time zone.",
            shown=TOP,
            row_data="country",
        ),
        # The browser's first preferred language (Simple Law's list), and,
        # added for Nuna, the language the site's own words were shown in:
        # the header's English / Malayalam switch (website/text.py).
        TopList(
            "languages",
            "Browser languages",
            "Language",
            _ranked_rows(views, "language"),
            "",
            "The first language each browser asks for.",
        ),
        TopList(
            "interface",
            "Site shown in",
            "Language",
            _ranked_rows(views, "locale", _language_name),
            "",
            "The header's English / Malayalam switch.",
        ),
        TopList(
            "devices",
            "Devices",
            "Device",
            _ranked_rows(views, "device", lambda key: device_labels.get(key, key)),
            "device",
        ),
        TopList("browsers", "Browsers", "Browser", _ranked_rows(views, "browser")),
        TopList("os", "Operating systems", "System", _ranked_rows(views, "os")),
        TopList(
            "screens",
            "Screen sizes",
            "Screen",
            _ranked_rows(views, "screen", lambda key: screen_labels.get(key, key)),
            "",
            "Reported by the page script.",
        ),
    ]


# ── Where visitors are: the globe ───────────────────────────────────────

#: The globe's five colour classes, by a country's share of all
#: page views in the period: under 1%, 1–3%, 3–10%, 10–30%, 30% and over —
#: spaced by a factor of about three, so a country with a handful of views
#: and one with a hundred are told apart, not both painted "small". The
#: legend in the template and the globe's script both read these numbers,
#: so the classes are defined once, here.
GLOBE_BREAKS = [1, 3, 10, 30]


def globe_bin(share):
    """Which of the globe's five classes (0–4) a share of page views (%) is in."""
    return sum(share >= low for low in GLOBE_BREAKS)


def globe_share_text(share):
    """
    A country's share of page views (%) as its tooltip on the globe says
    it: "12%", "Under 1%" — or, where the whole figure would land in
    another colour class than the one the country is painted in, one
    decimal ("0.7%"), so the figure and the colour never contradict each
    other (as Simple Law decided).

    The whole figure is the Countries list's own (Python's round(), as
    _rows() does), so the two agree whenever the colour allows it. The
    classes' edges are whole numbers, so rounding can only ever carry a
    share *up* into the next class (0.69 → 1, 2.96 → 3, 29.97 → 30).
    Where even one decimal would still reach the next edge (2.96 → 3.0),
    the share is rounded down to one decimal instead (2.9), which is
    still true to the share's own class.
    """
    painted = globe_bin(share)
    whole = round(share)
    if globe_bin(whole) == painted:
        # The list's figure; under 1%, which rounds to 0, the list shows
        # no figure at all, so the tooltip names the class instead.
        return f"{whole}%" if whole else f"Under {GLOBE_BREAKS[0]}%"
    tenths = round(share, 1)
    if globe_bin(tenths) != painted:
        tenths = math.floor(share * 10) / 10
    return f"{tenths:.1f}%"


def globe_classes():
    """The legend's labels for the five classes, from GLOBE_BREAKS."""
    edges = [f"{low:g}" for low in GLOBE_BREAKS]
    return (
        [f"Under {edges[0]}%"]
        + [f"{low}–{high}%" for low, high in zip(edges, edges[1:], strict=False)]
        + [f"{edges[-1]}% and over"]
    )


def globe(filters):
    """
    The globe's data, handed to the page through json_script.

    Counted with every filter except the country drill-down: with
    ?country=IN the tiles and the other lists show India only, but the
    globe still shows the world, with India marked as the selected
    country — otherwise picking a country would turn every other one
    blank. The Countries list beside it does the same (top_lists()).

    A country's share is of all page views in the period (rows with no
    country included), the same denominator as the Countries list — the
    same figure, too, whether or not a country is picked — which is also
    why the shares do not add up to 100.

    There are no city dots: Simple Law draws them for visitors who
    consented, from their IP address, which Nuna never reads. The globe's
    script still knows how to draw them (analytics/static/analytics/js/
    globe.js) and is simply given none.
    """
    world = replace(filters, country="")
    views = page_views(world)
    names = country_names()

    # One query for every country's count; "" is the views with none.
    by_country = dict(views.values_list("country").annotate(n=Count("pk")).order_by())
    total = sum(by_country.values())
    no_country = by_country.pop("", 0)
    previous = None
    if filters.comparable:
        previous = dict(
            page_views(world, previous=True)
            .exclude(country="")
            .values_list("country")
            .annotate(n=Count("pk"))
            .order_by()
        )

    # Codes the map has no shape or point for. It has one for every code
    # tzdata lists (CountryMapTests), and Nuna's countries come only from
    # tzdata (the time zone), so this is empty unless a code reaches the
    # table some other way. Kept, as Simple Law has it: such views would
    # be counted in a note under the map rather than left off it unseen.
    off_map = sorted(code for code in by_country if code not in names)

    countries = []
    for code, count in sorted(by_country.items(), key=lambda item: (-item[1], item[0])):
        share = count / total * 100
        before = previous.get(code, 0) if previous is not None else None
        countries.append(
            {
                "code": code,
                "name": names.get(code, code),
                "views": count,
                # Exact, for the colour class; and rounded as the Countries
                # list prints it, which the tooltip shows too wherever
                # the colour class allows (shareText), so the two agree.
                "share": round(share, 2),
                "shareRounded": round(share),
                # What the tooltip shows: the list's figure, unless that
                # would sit in another class than the colour does — then
                # one decimal (globe_share_text).
                "shareText": globe_share_text(share),
                "bin": globe_bin(share),
                "previous": before,
                "change": _change(count, before) if before is not None else None,
            }
        )

    return {
        # The map file's address, hashed by the manifest storage in
        # production: never written into the script as a path.
        "mapUrl": static("analytics/geo/countries-ind.topo.json"),
        "total": total,
        "noCountry": no_country,
        "offMap": sum(by_country[code] for code in off_map),
        "offMapCodes": off_map,
        "selected": filters.country,
        "breaks": GLOBE_BREAKS,
        "comparable": filters.comparable,
        "comparison": filters.comparison,
        "countries": countries,
        # The dashboard's query string without the country drill-down; the
        # script adds "&country=XX" to it, which gives the same filters as
        # the Countries list's links (only the parameters' order differs).
        "drillBase": "?" + urlencode(world.query()),
        # No city dots (see above); the script draws none.
        "cities": [],
    }


def click_lists(filters):
    """What was clicked: the kinds of click, links to other sites, downloads."""
    clicks = events(filters)
    kinds = dict(EventKind.choices)
    return [
        TopList(
            "clicks",
            "WhatsApp, links and downloads",
            "What was clicked",
            _rows(
                list(clicks.values_list("kind").annotate(n=Count("pk")).order_by("-n")),
                lambda key: kinds.get(key, key),
            ),
        ),
        TopList(
            "outbound",
            "Links to other sites",
            "Site",
            _ranked_rows(clicks.filter(kind=EventKind.OUTBOUND), "target"),
        ),
        TopList(
            "downloads",
            "File downloads",
            "File",
            _ranked_rows(clicks.filter(kind=EventKind.DOWNLOAD), "target"),
        ),
    ]


# ── Site health ─────────────────────────────────────────────────────────


def health(filters):
    """Requests, errors, response times and crawlers."""
    hits = server_hits(filters)
    numbers = hits.aggregate(
        requests=Count("pk"),
        not_found=Count("pk", filter=Q(status=404)),
        errors=Count("pk", filter=Q(status__gte=500)),
        crawler=Count("pk", filter=~Q(crawler="")),
        median=Percentile("duration_ms", 0.5),
        p95=Percentile("duration_ms", 0.95),
    )

    trunc = TruncHour if filters.hourly else TruncDay
    per_bucket = {
        timezone.localtime(row["bucket"]): row
        for row in hits.annotate(bucket=trunc("created"))
        .values("bucket")
        .annotate(
            median=Percentile("duration_ms", 0.5),
            p95=Percentile("duration_ms", 0.95),
        )
    }
    label_format = "%H:%M" if filters.hourly else "%d %b"
    timing = [
        {
            "label": moment.strftime(label_format),
            "median": round(per_bucket[moment]["median"])
            if moment in per_bucket
            else None,
            "p95": round(per_bucket[moment]["p95"]) if moment in per_bucket else None,
        }
        for moment in _buckets(filters, filters.start, filters.end)
    ]

    slow = list(
        hits.filter(crawler="")
        .values("path")
        .annotate(n=Count("pk"), median=Percentile("duration_ms", 0.5))
        .filter(n__gte=5)
        .order_by("-median")[:TOP]
    )
    crawlers = list(
        hits.exclude(crawler="")
        .values_list("crawler")
        .annotate(n=Count("pk"))
        .order_by("-n")[:TOP]
    )

    return {
        "numbers": {
            **numbers,
            "median": round(numbers["median"])
            if numbers["median"] is not None
            else None,
            "p95": round(numbers["p95"]) if numbers["p95"] is not None else None,
        },
        "timing": timing,
        "lists": [
            TopList(
                "not-found",
                "Not found (404)",
                "Address",
                _ranked_rows(hits.filter(status=404), "path"),
                "",
                "Broken links and mistyped addresses — candidates for a redirect.",
            ),
            TopList(
                "errors",
                "Server errors (5xx)",
                "Address",
                _ranked_rows(hits.filter(status__gte=500), "path"),
            ),
            TopList(
                "slow",
                "Slowest pages",
                "Address",
                [
                    {
                        "key": row["path"],
                        "label": row["path"],
                        "count": round(row["median"]),
                        "share": 0,
                        "unit": "ms median",
                    }
                    for row in slow
                ],
                "",
                "Median response time, pages with at least five requests.",
            ),
            TopList(
                "crawlers",
                "Crawlers and tools",
                "Name",
                [
                    {**row, "ai": is_ai_crawler(row["key"])}
                    for row in _rows(crawlers, total=numbers["crawler"])
                ],
                "",
                "Marked AI: crawlers that collect pages for AI models or answers.",
            ),
        ],
    }


# ── Long term ───────────────────────────────────────────────────────────


def long_term(filters):
    """
    Page views and visits per month for as far back as the nightly totals
    go — beyond the 13 months raw rows are kept. Not drill-downs: totals
    are not kept per page and country at once.
    """
    suffix = ".confirmed" if filters.mode == "confirmed" else ""
    rows = (
        DailyTotal.objects.filter(metric__in=[f"pageviews{suffix}", f"visits{suffix}"])
        .annotate(month=TruncMonth("date"))
        .values("month", "metric")
        .annotate(total=Sum("count"))
        .order_by("month")
    )
    months = defaultdict(lambda: {"page_views": 0, "visits": 0})
    for row in rows:
        key = "page_views" if row["metric"].startswith("pageviews") else "visits"
        months[row["month"]][key] = row["total"]
    return [
        {"label": month.strftime("%b %Y"), **counts}
        for month, counts in sorted(months.items())
    ]


def every_list(filters):
    """Each report the CSV export can produce, by slug."""
    lists = top_lists(filters) + click_lists(filters) + health(filters)["lists"]
    return {top.slug: top for top in lists}
