"""
`python manage.py wayback_capture_missing`: ask for a Wayback copy of every
source that has an original URL and no Wayback copy that is saved or
pending (decided 1 December 2026).

For sources entered before the Internet Archive's keys were in .env: saving
a source asks for a copy only while the keys are set. Run it once, after
setting the keys. It only adds the pending copies; the worker sends them,
one every 10 seconds (evidence/wayback.py), so a long list takes a while.
Running it twice adds nothing the second time.
"""

from django.core.management.base import BaseCommand, CommandError

from evidence import wayback
from evidence.models import Source


class Command(BaseCommand):
    """Queue a Wayback copy for every source that should have one and has none."""

    help = "Ask for a Wayback copy of every source with an original URL and no saved or pending Wayback copy."

    def handle(self, *args, **options):
        """Add the pending copies, start the worker once, and say how many."""
        if not wayback.keys_configured():
            raise CommandError("Set WAYBACK_ACCESS_KEY and WAYBACK_SECRET_KEY in .env first.")
        queued = 0
        for source in Source.objects.exclude(original_url="").order_by("pk"):
            if not source.has_wayback_copy():
                wayback.queue(source, start=False)
                queued += 1
        if queued:
            wayback.start_run()
        self.stdout.write(f"Asked for {queued} Wayback cop{'y' if queued == 1 else 'ies'}.")
