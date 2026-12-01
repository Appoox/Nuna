"""
Analytics' background job, run by the Django Q2 worker on the schedule
migration 0002 creates (docs/spec.md, section 4b).

  nightly   every night at 03:30 India time: write yesterday's
            `DailyTotal`s, then delete what is older than 13 months — raw
            page views, clicks and server hits.

Safe to run twice: totals are written with update_or_create, and deleting
what is already deleted does nothing. It can also be run by hand:
`manage.py analytics_nightly`.

Taken from the Simple Law website's analytics app, without its monthly
downloads (DB-IP's location database and GeoNames' city list) and its
consent records, none of which Nuna's first level of measurement needs.
"""

import logging
from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Count, Max, Min
from django.utils import timezone

from .models import DailyTotal, Event, PageView, ServerHit

logger = logging.getLogger(__name__)

#: How long raw rows are kept (decided 29 November 2026, as Simple Law):
#: long enough to compare this month with the same month last year.
RETENTION_MONTHS = 13

#: The page view breakdowns kept for good, by field. Counted over the
#: page views the page script confirmed (`script_ran`) — the dashboard's
#: default count — and keyed by the field's value.
BREAKDOWNS = {
    "page": "path",
    "country": "country",
    "device": "device",
    "browser": "browser",
    "os": "os",
    "language": "language",
    "screen": "screen",
}

#: Breakdowns counted over visits only — where a visit came from.
VISIT_BREAKDOWNS = {
    "source": "referrer_domain",
    "campaign": "utm_campaign",
}


def months_ago(moment, months):
    """The same day and time `months` calendar months earlier (clamped)."""
    month_index = moment.year * 12 + (moment.month - 1) - months
    year, month = divmod(month_index, 12)
    month += 1
    # 31 March minus a month is the last day of February, not 3 March.
    for day in range(moment.day, 0, -1):
        try:
            return moment.replace(year=year, month=month, day=day)
        except ValueError:
            continue
    raise ValueError(moment)


def retention_cutoff(now=None):
    return months_ago(now or timezone.now(), RETENTION_MONTHS)


def day_bounds(day):
    """The start and end of a calendar day in the site's time zone (IST)."""
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    return start, start + timedelta(days=1)


def _write(day, metric, rows):
    """Store {key: count} for one metric and day, replacing what was there."""
    for key, count in rows:
        DailyTotal.objects.update_or_create(
            date=day, metric=metric, key=(key or "")[:255], defaults={"count": count}
        )


def roll_up(day):
    """Write every `DailyTotal` for one calendar day."""
    start, end = day_bounds(day)
    views = PageView.objects.filter(created__gte=start, created__lt=end)
    confirmed = views.filter(script_ran=True)

    totals = [
        ("pageviews", views.count()),
        ("pageviews.confirmed", confirmed.count()),
        ("visits", views.filter(is_visit=True).count()),
        ("visits.confirmed", confirmed.filter(is_visit=True).count()),
    ]
    for metric, count in totals:
        _write(day, metric, [("", count)])

    for metric, field in BREAKDOWNS.items():
        _write(day, metric, confirmed.values_list(field).annotate(n=Count("pk")))
    for metric, field in VISIT_BREAKDOWNS.items():
        _write(
            day,
            metric,
            confirmed.filter(is_visit=True).values_list(field).annotate(n=Count("pk")),
        )

    events = Event.objects.filter(created__gte=start, created__lt=end)
    _write(day, "event", events.values_list("kind").annotate(n=Count("pk")))

    hits = ServerHit.objects.filter(created__gte=start, created__lt=end)
    _write(
        day,
        "status",
        ((str(s), n) for s, n in hits.values_list("status").annotate(n=Count("pk"))),
    )
    _write(
        day,
        "crawler",
        hits.exclude(crawler="").values_list("crawler").annotate(n=Count("pk")),
    )


def days_to_roll_up(today):
    """
    Every complete day with raw data that has no totals yet, oldest first.

    Starts the day after the last day rolled up — or at the oldest page
    view, on a first run — so a night the worker was down is caught up
    the next night rather than lost.
    """
    last = DailyTotal.objects.filter(metric="pageviews").aggregate(d=Max("date"))["d"]
    if last is not None:
        first = last + timedelta(days=1)
    else:
        oldest = PageView.objects.aggregate(t=Min("created"))["t"]
        if oldest is None:
            return []
        first = timezone.localtime(oldest).date()
    return [first + timedelta(days=n) for n in range((today - first).days)]


def purge(now=None):
    """
    Delete everything older than the retention period (13 months).

    Page views take their clicks with them (Event cascades). Returns how
    many rows of each kind went, for the log.
    """
    cutoff = retention_cutoff(now)
    # delete() gives the total and the count per model; the total of page
    # views includes the clicks deleted with them, so the counts are read
    # per model.
    _total, views = PageView.objects.filter(created__lt=cutoff).delete()
    _total, hits = ServerHit.objects.filter(created__lt=cutoff).delete()
    return {
        "page views": views.get("analytics.PageView", 0),
        "clicks": views.get("analytics.Event", 0),
        "server hits": hits.get("analytics.ServerHit", 0),
    }


def nightly():
    """Roll up every finished day not yet rolled up, then purge."""
    today = timezone.localdate()
    days = days_to_roll_up(today)
    for day in days:
        # One transaction per day: the "pageviews" total is what marks a
        # day done (days_to_roll_up), so a run cut off half way through a
        # day — a timeout, a deploy — must leave none of it, or that day's
        # other totals would never be written.
        with transaction.atomic():
            roll_up(day)
    deleted = purge()
    logger.info("Analytics: rolled up %d day(s); deleted %s", len(days), deleted)
    return {"days": [d.isoformat() for d in days], "deleted": deleted}
