"""
Analytics in the Wagtail admin (docs/spec.md, section 4b): the dashboard
and its menu item, and the summary panel on the admin's home page.

Who sees what: the dashboard, the menu item and the home panel need the
`analytics.view_dashboard` permission. No group is given it, so they are
for superusers only (decided 29 November 2026). Simple Law's consent
snippet is left out with the rest of its consent (Nuna asks for none).
"""

from django.urls import path, reverse
from django.utils.translation import gettext_lazy as _
from wagtail import hooks
from wagtail.admin.menu import MenuItem

DASHBOARD_PERMISSION = "analytics.view_dashboard"


@hooks.register("register_admin_urls")
def register_dashboard_urls():
    """The dashboard at /admin/analytics/ and its CSV downloads."""
    # Imported here, not at module level: the dashboard imports the
    # reports, which import models, and wagtail_hooks is loaded early.
    from . import dashboard

    return [
        path("analytics/", dashboard.dashboard, name="analytics_dashboard"),
        path(
            "analytics/export/<slug:report>.csv",
            dashboard.export,
            name="analytics_export",
        ),
    ]


class _DashboardMenuItem(MenuItem):
    """Shown only to those who may open it, so nobody is offered a page that refuses them."""

    def is_shown(self, request):
        """True for a user with the dashboard's permission."""
        return request.user.has_perm(DASHBOARD_PERMISSION)


@hooks.register("register_admin_menu_item")
def register_dashboard_menu_item():
    """The "Analytics" item in the admin's main menu."""
    return _DashboardMenuItem(
        _("Analytics"),
        reverse("analytics_dashboard"),
        icon_name="table",
        # After the project's own items (Fact sheets 110 … Public IDs 160,
        # entries/wagtail_hooks.py) and before Wagtail's Images (300).
        order=170,
    )


@hooks.register("construct_homepage_panels")
def add_summary_panel(request, panels):
    """The last seven days at a glance on the admin's home page, for those who may see them."""
    if request.user.has_perm(DASHBOARD_PERMISSION):
        from .dashboard import SummaryPanel

        panels.append(SummaryPanel())
