# The backup container (compose.prod.yaml, docs/production.md): PostgreSQL's
# own tools, to dump the database, and rclone, to copy the dump and the
# uploaded files to Google Drive (decided 1 December 2026).
#
# Built on the same PostgreSQL 18 image as the database, so pg_dump always
# matches the server's version. rclone comes from Debian's own packages.

FROM postgres:18

RUN apt-get update \
    && apt-get install -y --no-install-recommends rclone ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY backup.sh /usr/local/bin/backup.sh
RUN chmod +x /usr/local/bin/backup.sh

# The night's run happens inside the container (`backup.sh loop`), so the
# server needs no cron entry. `backup.sh now` runs one backup at once.
ENTRYPOINT ["/usr/local/bin/backup.sh"]
CMD ["loop"]
