"""The jobs app's configuration for Django."""

from django.apps import AppConfig


class JobsConfig(AppConfig):
    """The background worker's screen in the admin."""

    # The app has no models of its own, only a cache table; the setting
    # still names the key type for any model added later.
    default_auto_field = "django.db.models.BigAutoField"
    name = "jobs"
    verbose_name = "Background jobs"
