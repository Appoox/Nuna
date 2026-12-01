"""
Formatting for the analytics dashboard in the admin (docs/spec.md, 4b): numbers,
durations, percentage changes, and the links that drill down or export.
"""

from urllib.parse import urlencode

from django import template
from django.urls import reverse
from django.utils.html import format_html

register = template.Library()


@register.filter
def stat(value, kind="number"):
    """A tile's value as people read it: 1,284 · 2 min 5 s · 64%."""
    if value is None:
        return "—"
    if kind == "duration":
        return duration(value)
    if kind == "percent":
        return f"{round(value)}%"
    return f"{round(value):,}"


@register.filter
def duration(seconds):
    """Seconds as "45 s", "2 min 5 s" or "1 h 4 min"."""
    if seconds is None:
        return "—"
    seconds = round(seconds)
    if seconds < 60:
        return f"{seconds} s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {seconds} s" if seconds else f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min"


@register.simple_tag
def change(value):
    """
    "▲ 12%" / "▼ 8%" against the previous period, or "no earlier data".

    The arrow and the sign carry the direction, not colour alone; and it
    is not coloured good or bad at all, because whether fewer of something
    is good depends on what it is (fewer 404s is good, fewer visits is not).
    """
    if value is None:
        return format_html('<span class="analytics-change">no earlier data</span>')
    if value == 0:
        return format_html('<span class="analytics-change">no change</span>')
    arrow = "▲" if value > 0 else "▼"
    return format_html(
        '<span class="analytics-change">{} {}% <span class="w-sr-only">{}</span></span>',
        arrow,
        abs(value),
        "more than" if value > 0 else "less than",
    )


@register.simple_tag
def drill(filters, key, value):
    """The dashboard's address with one filter set (or cleared, with "")."""
    return "?" + urlencode(filters.query(**{key: value}))


@register.simple_tag
def with_params(filters, **changes):
    return "?" + urlencode(filters.query(**changes))


@register.simple_tag
def export_url(filters, slug):
    return reverse("analytics_export", args=[slug]) + "?" + urlencode(filters.query())
