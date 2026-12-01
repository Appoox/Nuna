# Creates the "worker" cache's table, jobs_worker_cache (CACHES in
# config/settings.py): a table Django's database cache keeps its entries in.
# The background worker writes its live status there every half second, and
# the admin's "Background jobs" screen reads it; the Wayback job keeps its
# one-run-at-a-time lock there too.
#
# Written by hand: a cache table is not a model, so makemigrations does not
# know it. Django's own `createcachetable` command makes it, and does
# nothing if it already exists. The reverse removes the table.

from django.core.management import call_command
from django.db import migrations

# The table's name, as in CACHES["worker"]["LOCATION"].
TABLE = "jobs_worker_cache"


def create(apps, schema_editor):
    """Create the cache table on the database being migrated."""
    call_command("createcachetable", TABLE, database=schema_editor.connection.alias, verbosity=0)


def remove(apps, schema_editor):
    """Undo: drop the cache table."""
    schema_editor.execute(f"DROP TABLE IF EXISTS {schema_editor.quote_name(TABLE)}")


class Migration(migrations.Migration):

    dependencies = []

    operations = [migrations.RunPython(create, remove)]
