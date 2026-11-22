"""App configuration for the "entries" app."""

from django.apps import AppConfig


class EntriesConfig(AppConfig):
    """Registers the app with Django under the name "entries"."""

    name = "entries"
    verbose_name = "Entries"

    def ready(self):
        """Once every model is loaded, attach the handlers that refuse protected deletions."""
        from .protection import connect_signal_handlers

        connect_signal_handlers()
