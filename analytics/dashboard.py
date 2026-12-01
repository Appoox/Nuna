"""
The analytics dashboard in the Wagtail admin, its CSV export, and the
summary panel on the admin's home page (docs/spec.md, section 4b).

All three need `analytics.view_dashboard`. No group is given it, so in
Nuna they are for superusers only, as decided on 29 November 2026 (Simple
Law gives it to its Editors group). The numbers come from
analytics/reports.py; this module only checks permissions and shapes them
for the templates.
"""

import csv

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from wagtail.admin.ui.components import Component

from . import reports
from .models import Device

PERMISSION = "analytics.view_dashboard"

#: The lists shown beside the globe rather than with the others. (Simple
#: Law also shows a Cities list there, which needs consent.)
PLACE_LISTS = ("countries",)


def _require(request):
    """Refuse anyone without the dashboard's permission."""
    if not request.user.has_perm(PERMISSION):
        raise PermissionDenied


def dashboard(request):
    """The dashboard, at /admin/analytics/, for the period and filters in the address."""
    _require(request)
    filters = reports.parse_filters(request.GET)
    health = reports.health(filters)
    trend = reports.trend(filters)
    long_term = reports.long_term(filters)
    globe = reports.globe(filters)
    # The Countries list sits beside the globe, as its table; the other
    # lists stay in "Pages, sources and audience".
    lists = reports.top_lists(filters)
    place_lists = [top for top in lists if top.slug in PLACE_LISTS]

    return TemplateResponse(
        request,
        "analytics/admin/dashboard.html",
        {
            "filters": filters,
            "ranges": reports.RANGES,
            "devices": Device.choices,
            "headline": reports.headline(filters),
            "right_now": reports.right_now(filters),
            "top_lists": [top for top in lists if top.slug not in PLACE_LISTS],
            "place_lists": place_lists,
            # The globe's numbers go to its script through json_script,
            # like the charts'; the template reads the same dictionary for
            # the notes under it, and the legend's labels come from the
            # same breaks the script colours by.
            "globe": globe,
            "globe_classes": reports.globe_classes(),
            "click_lists": reports.click_lists(filters),
            "health": health,
            # Handed to the charts through json_script, never as markup.
            "chart_data": {
                "trend": trend,
                "timing": health["timing"],
                "longTerm": long_term,
                "hourly": filters.hourly,
            },
            "has_long_term": bool(long_term),
            "export_query": filters.query(),
        },
    )


def export(request, report):
    """One of the dashboard's tables as CSV, for the same filters."""
    _require(request)
    filters = reports.parse_filters(request.GET)
    lists = reports.every_list(filters)
    if report not in lists:
        raise Http404
    top = lists[report]

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="analytics-{report}-'
        f'{filters.first_day:%Y%m%d}-{filters.last_day:%Y%m%d}.csv"'
    )
    # A byte-order mark, so Excel opens UTF-8 (a Malayalam file name, an
    # em dash) as UTF-8 rather than mangling it.
    response.write("﻿")
    writer = csv.writer(response)
    unit = top.rows[0].get("unit") if top.rows else None
    writer.writerow([top.column, unit or "Count", "Share (%)"])
    for row in top.rows:
        writer.writerow([_safe(row["label"]), row["count"], row["share"]])
    return response


def _safe(value):
    """
    Neutralise a cell a spreadsheet would read as a formula. Page paths
    and referring domains come from visitors' requests, so "=HYPERLINK(…)"
    in an address must arrive as text, not run when the file is opened.
    """
    text = str(value)
    return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


class SummaryPanel(Component):
    """The last seven days at a glance, on the admin's home page."""

    name = "analytics_summary"
    template_name = "analytics/admin/summary_panel.html"
    # After Wagtail's site summary (100) and before the recent edits (250).
    order = 150

    class Media:
        # The admin home collects each panel's media into its <head>.
        css = {"all": ["analytics/css/dashboard.css"]}

    def get_context_data(self, parent_context):
        """Two tiles and the three most read pages of the last seven days."""
        context = super().get_context_data(parent_context)
        filters = reports.parse_filters({"range": "7d"}, now=timezone.now())
        tiles = reports.headline(filters)[:2]
        pages = reports.top_lists(filters)[0].rows[:3]
        context.update(
            {
                "tiles": tiles,
                "pages": pages,
                "url": reverse("analytics_dashboard") + "?range=7d",
            }
        )
        return context
