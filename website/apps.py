"""Configuration of the "website" app."""

from django.apps import AppConfig


class WebsiteConfig(AppConfig):
    """The public website."""

    name = "website"
    verbose_name = "Website"

    def ready(self):
        """
        Register the public pages of fact sheets and actions for the admin's preview.

        The entries app looks them up in entries/previews.py, so that it never
        has to import this app.
        """
        from entries.models import Action, FactSheet
        from entries.previews import register_public_page

        from .entry_pages import preview_action_context, preview_fact_sheet_context

        register_public_page(FactSheet, "website/fact_sheet.html", preview_fact_sheet_context)
        register_public_page(Action, "website/action.html", preview_action_context)
