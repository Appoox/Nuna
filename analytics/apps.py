"""Configuration of the "analytics" app."""

from django.apps import AppConfig


class AnalyticsConfig(AppConfig):
    """The site's own analytics (see the package's notes)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "analytics"
    verbose_name = "analytics"
