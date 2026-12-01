#!/bin/sh
# Nightly backups to Google Drive (decided 1 December 2026; docs/production.md).
#
#   backup.sh loop   the container's normal life: wait until BACKUP_AT
#                    (02:30, India time), back up, and wait for the next night
#   backup.sh now    one backup at once, to try it or before a risky change
#   backup.sh <any other command>   runs that command, for example
#                    `rclone config` the first time, to connect Google Drive
#
# One backup is:
#   1. a dump of the whole database (pg_dump's own "custom" format, which
#      pg_restore reads), copied to <remote>/database/ under its date;
#   2. dumps older than BACKUP_KEEP_DAYS (30) removed from there;
#   3. the uploaded files copied to <remote>/media/. Only new or changed files
#      are sent, and nothing is ever deleted there: a file removed on the
#      site stays in the backup.
#
# <remote> is BACKUP_REMOTE: rclone's name for the Google Drive connection,
# a colon, and a folder in it. rclone keeps the connection (the Google login)
# in its own configuration file, on the `rclone-config` volume, never in the
# repository.

# Stop at the first command that fails, and treat unset variables as errors.
set -eu

REMOTE="${BACKUP_REMOTE:-gdrive:nunayugam-backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-30}"
AT="${BACKUP_AT:-02:30}"

backup_once() {
    stamp=$(date +%Y-%m-%d_%H%M)
    dump="/tmp/nunayugam-$stamp.dump"

    echo "Backup $stamp: dumping the database"
    PGPASSWORD="$POSTGRES_PASSWORD" pg_dump \
        --host db --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        --format custom --file "$dump"

    echo "Backup $stamp: copying the dump to $REMOTE/database/"
    rclone copy "$dump" "$REMOTE/database/"
    rm -f "$dump"

    echo "Backup $stamp: removing dumps older than $KEEP_DAYS days"
    rclone delete --min-age "${KEEP_DAYS}d" "$REMOTE/database/"

    echo "Backup $stamp: copying new uploaded files to $REMOTE/media/"
    rclone copy /data/media "$REMOTE/media/"

    echo "Backup $stamp: done"
}

seconds_until_next_run() {
    # The next BACKUP_AT in the container's time zone (TZ, set in
    # compose.prod.yaml): today if it is still ahead, otherwise tomorrow.
    now=$(date +%s)
    next=$(date -d "$AT" +%s)
    if [ "$next" -le "$now" ]; then
        next=$(date -d "tomorrow $AT" +%s)
    fi
    echo $((next - now))
}

case "${1:-loop}" in
    now)
        backup_once
        ;;
    loop)
        while true; do
            wait=$(seconds_until_next_run)
            echo "Next backup in $wait seconds, at $AT (${TZ:-UTC})"
            sleep "$wait"
            # A separate run of this script, so a failure stops that backup
            # (set -e) but not the loop: the next night tries again.
            if ! "$0" now; then
                echo "Backup FAILED: see the lines above"
            fi
        done
        ;;
    *)
        exec "$@"
        ;;
esac
