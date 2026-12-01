"""
Run analytics' nightly job now (docs/spec.md, section 4b): write the daily
totals for every finished day not yet written, then delete raw rows older
than 13 months.

    python manage.py analytics_nightly

The worker runs the same thing every night (migration 0002); this is for
catching up by hand. It is not a dry run: it writes and deletes exactly
as the nightly job does.
"""

from django.core.management.base import BaseCommand

from analytics.tasks import nightly


class Command(BaseCommand):
    """manage.py analytics_nightly"""

    help = "Roll up analytics daily totals and delete rows past retention."

    def handle(self, *args, **options):
        """Run the job and say what it did."""
        result = nightly()
        self.stdout.write(
            self.style.SUCCESS(
                f"Rolled up {len(result['days'])} day(s); deleted {result['deleted']}"
            )
        )
