"""
"Background jobs" in the Wagtail admin (docs/spec.md, section 4c): the
screen's addresses and its menu item, for superusers only.

Menu positions (order) of the project's own items are listed in
entries/wagtail_hooks.py and CLAUDE.md; this one is 180, after Analytics.
"""

from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem


@hooks.register("register_admin_urls")
def register_background_jobs_urls():
    """The screen at /admin/background-jobs/, and its two buttons."""
    # Imported here: the views import Django-Q2's models, and wagtail_hooks
    # is loaded early.
    from . import views

    return [
        path("background-jobs/", views.background_jobs, name="jobs_background_jobs"),
        path("background-jobs/schedules/<int:pk>/run/", views.run_schedule, name="jobs_run_schedule"),
        path("background-jobs/tasks/<str:task_id>/retry/", views.retry_task, name="jobs_retry_task"),
    ]


class _SuperuserMenuItem(MenuItem):
    """Shown only to superusers, who are the only ones the screen lets in."""

    def is_shown(self, request):
        """True for a superuser."""
        return request.user.is_superuser


@hooks.register("register_admin_menu_item")
def register_background_jobs_menu_item():
    """The "Background jobs" item in the admin's main menu."""
    return _SuperuserMenuItem(
        "Background jobs",
        reverse("jobs_background_jobs"),
        icon_name="cogs",
        # After Analytics (170) and before Wagtail's Images (300).
        order=180,
    )
