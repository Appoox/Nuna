"""
The automatic Wayback capture (docs/spec.md, rule 8 and section 4c).

Saving a source with an original URL adds a pending Wayback copy, when the
source has no Wayback copy that is saved or pending, or when its original
URL has just changed. The background worker then asks the Internet
Archive's Save Page Now API for a capture and a full-page screenshot, and
fills the copy in.

How a copy moves along:

  pending, no job ID   waiting to be sent (or to be tried again)
  pending, job ID      sent; the result is asked for every 30 seconds
  ok                   saved: the link and the Archive's own capture time
                       are filled in, and the screenshot, if the Archive
                       made one, is added as another copy, after it
  failed               the Archive refused it, or a temporary error came
                       back four times (the first try and three retries,
                       10 minutes, 1 hour and 6 hours apart)

`run()` does all of that. The worker runs it every minute (the schedule
"wayback: captures", migration evidence/0005) and straight after a save;
only one run works at a time. A run lasts at most about 40 seconds, so it
always finishes inside the worker's 60-second limit. It sends one request
at a time, at least 10 seconds apart (the Archive allows 7 a minute).

The API, as documented by the Internet Archive ("Save Page Now 2 Public API
Docs", updated 22 July 2026): POST https://web.archive.org/save with the
address, then GET https://web.archive.org/save/status/<job ID>; keys sent as
`authorization: LOW <access key>:<secret>`. Without both keys in the
settings nothing is sent and nothing is queued.
"""

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.cache import caches
from django.db.models import Max
from django.utils import timezone

from .models import Capture, Source

logger = logging.getLogger(__name__)

# The Save Page Now API.
SAVE_URL = "https://web.archive.org/save"
STATUS_URL = "https://web.archive.org/save/status/{job_id}"
# The address of a saved page: the Archive's timestamp, then the address it
# captured (after any redirects).
SNAPSHOT_URL = "https://web.archive.org/web/{timestamp}/{url}"

# Pacing and patience (decided 1 December 2026).
SECONDS_BETWEEN_REQUESTS = 10
SECONDS_BETWEEN_CHECKS = 30
# A job with no result after this long is treated as a temporary error.
RESULT_WAIT = timedelta(minutes=10)
# The waits before the second, third and fourth try. After the fourth try
# a temporary error fails the copy.
RETRY_WAITS = [timedelta(minutes=10), timedelta(hours=1), timedelta(hours=6)]
MAX_ATTEMPTS = len(RETRY_WAITS) + 1

# How long one run may keep going, and how long its lock lasts if the
# worker is stopped in the middle of it (so the next run is not blocked).
RUN_SECONDS = 40
LOCK_SECONDS = 90
LOCK_KEY = "evidence:wayback:run"
# Seconds an HTTP request to the Archive may take.
HTTP_TIMEOUT = 15

# Error codes from the Archive (its "status_ext"). These are worth trying
# again later: the Archive or the site was busy, slow or briefly down.
TEMPORARY_ERRORS = {
    "error:bad-gateway",
    "error:bandwidth-limit-exceeded",
    "error:browsing-timeout",
    "error:cannot-fetch",
    "error:capture-location-error",
    "error:celery",
    "error:gateway-timeout",
    "error:internal-server-error",
    "error:invalid-server-response",
    "error:job-failed",
    "error:max-daily-bandwidth",
    "error:no-browsers-available",
    "error:protocol-error",
    "error:proxy-error",
    "error:read-timeout",
    "error:service-unavailable",
    "error:soft-time-limit-exceeded",
    "error:too-many-requests",
    "error:user-session-limit",
}
# These fail at once: trying again would give the same answer. A code that
# is in neither list is treated as temporary.
PERMANENT_ERRORS = {
    "error:bad-request",
    "error:blocked",
    "error:blocked-client-ip",
    "error:blocked-url",
    "error:filesize-limit",
    "error:ftp-access-denied",
    "error:http-version-not-supported",
    "error:invalid-host-resolution",
    "error:invalid-url-syntax",
    "error:method-not-allowed",
    "error:network-authentication-required",
    "error:no-access",
    "error:not-found",
    "error:not-implemented",
    "error:too-many-daily-captures",
    "error:too-many-redirects",
    "error:unauthorized",
}
# Plain words for the errors an editor is most likely to meet.
ERROR_WORDS = {
    "error:not-found": "the page was not found (404)",
    "error:no-access": "the site refused access (403)",
    "error:unauthorized": "the page needs a login (401)",
    "error:blocked": "the site blocks the Wayback Machine",
    "error:blocked-url": "the Wayback Machine does not capture this address",
    "error:invalid-url-syntax": "the address is not valid",
    "error:invalid-host-resolution": "the site's name could not be found",
    "error:filesize-limit": "the file is larger than 2 GB",
    "error:too-many-redirects": "the address redirects too many times",
    "error:too-many-daily-captures": "this address was captured too often today; try again tomorrow",
    "error:service-unavailable": "the Wayback Machine was busy",
    "error:no-browsers-available": "the Wayback Machine was busy",
    "error:too-many-requests": "the site asked for fewer requests",
    "error:user-session-limit": "too many captures at once",
}

# Set once the "no keys" line has been logged, so the worker's log gets it
# once, not every minute.
_no_keys_logged = False


class ArchiveError(Exception):
    """A request to the Archive went wrong: `code` says how, `temporary` whether to try again."""

    def __init__(self, text, code="", temporary=True):
        """Keep the text, the Archive's code if any, and whether it is worth retrying."""
        super().__init__(text)
        self.text = text
        self.code = code
        self.temporary = temporary


# ── Queueing ────────────────────────────────────────────────────────────


def keys_configured():
    """True when both of the Internet Archive's keys are set."""
    return bool(settings.WAYBACK_ACCESS_KEY and settings.WAYBACK_SECRET_KEY)


def queue_after_save(source_id, url_changed):
    """
    After a source was saved: add a pending Wayback copy if one is needed.

    Needed when the source has an original URL and either it has no Wayback
    copy that is saved or pending, or its original URL has just changed.
    """
    if not keys_configured():
        return None
    source = Source.objects.filter(pk=source_id).first()
    if source is None or not source.original_url:
        return None
    if url_changed or not source.has_wayback_copy():
        return queue(source)
    return None


def queue(source, start=True):
    """
    Add a pending Wayback copy of the source's original URL, last among its
    copies, and start the worker on it unless `start` is False. Return the
    copy.

    A copy of the same address that is still waiting to be sent is reused,
    so saving twice in a row asks only once.
    """
    waiting = source.captures.filter(
        method=Capture.Method.WAYBACK,
        status=Capture.Status.PENDING,
        job_id="",
        requested_url=source.original_url,
    ).first()
    if waiting is not None:
        return waiting
    last = source.captures.aggregate(last=Max("sort_order"))["last"]
    capture = Capture.objects.create(
        source=source,
        sort_order=(last or 0) + 1,
        method=Capture.Method.WAYBACK,
        status=Capture.Status.PENDING,
        requested_url=source.original_url,
        captured_at=timezone.now(),
    )
    if start:
        start_run()
    return capture


def start_run():
    """
    Ask the worker to run now rather than at the next minute. A run that
    succeeds is not recorded, like the scheduled ones (decided 1 December
    2026); a failure is.
    """
    # Imported here: django_q is only needed once there is work to hand over.
    from django_q.tasks import async_task

    async_task("evidence.wayback.run", q_options={"save": False, "group": "wayback: captures"})


# ── The worker's run ────────────────────────────────────────────────────


def run(seconds=RUN_SECONDS):
    """
    Send what is waiting and check what is in progress, for up to `seconds`.

    Called by the worker. Returns a short summary for the worker's record.
    """
    global _no_keys_logged
    if not keys_configured():
        if not _no_keys_logged:
            logger.info("Wayback: WAYBACK_ACCESS_KEY and WAYBACK_SECRET_KEY are not set; nothing is sent.")
            _no_keys_logged = True
        return "no keys"
    # The shared cache the worker also uses for its status (jobs app): one
    # run at a time, across both worker processes.
    cache = caches[settings.Q_CLUSTER.get("cache", "default")]
    if not cache.add(LOCK_KEY, "1", timeout=LOCK_SECONDS):
        return "another run is working"
    try:
        return _run_until(time.monotonic() + seconds)
    finally:
        cache.delete(LOCK_KEY)


def _run_until(deadline):
    """The work of one run (see run()); stops at `deadline` (time.monotonic())."""
    sent = checked = 0
    while True:
        checked += check_due()
        if send_next():
            sent += 1
        wait = seconds_until_next_work()
        if wait is None or time.monotonic() + wait >= deadline:
            break
        time.sleep(max(wait, 1))
    return f"sent {sent}, checked {checked}"


def check_due(now=None):
    """Ask the Archive about every job whose result is due; return how many were asked about."""
    now = now or timezone.now()
    due = [
        capture
        for capture in Capture.objects.filter(status=Capture.Status.PENDING).exclude(job_id="")
        if (capture.checked_at or capture.requested_at or now) <= now - timedelta(seconds=SECONDS_BETWEEN_CHECKS)
    ]
    for capture in due:
        check(capture, now)
    return len(due)


def send_next(now=None):
    """Send the oldest copy waiting to be sent, if the pace allows; return True if one was sent."""
    now = now or timezone.now()
    last = Capture.objects.aggregate(last=Max("requested_at"))["last"]
    if last is not None and last > now - timedelta(seconds=SECONDS_BETWEEN_REQUESTS):
        return False
    capture = _waiting_to_send(now).first()
    if capture is None:
        return False
    send(capture, now)
    return True


def _waiting_to_send(now):
    """Pending copies not sent yet, whose retry time (if any) has come; oldest first."""
    return (
        Capture.objects.filter(status=Capture.Status.PENDING, job_id="")
        .exclude(requested_url="")
        .exclude(next_attempt_at__gt=now)
        .order_by("next_attempt_at", "pk")
    )


def seconds_until_next_work(now=None):
    """
    Seconds until there is something to do: a result due, or a copy that
    may be sent. None when nothing is pending at all.
    """
    now = now or timezone.now()
    pending = Capture.objects.filter(status=Capture.Status.PENDING).exclude(requested_url="")
    if not pending.exists():
        return None
    times = []
    for capture in pending.exclude(job_id=""):
        last = capture.checked_at or capture.requested_at or now
        times.append(last + timedelta(seconds=SECONDS_BETWEEN_CHECKS))
    if _waiting_to_send(now).exists():
        last = Capture.objects.aggregate(last=Max("requested_at"))["last"]
        times.append(last + timedelta(seconds=SECONDS_BETWEEN_REQUESTS) if last else now)
    # Copies waiting to be tried again later.
    for capture in pending.filter(job_id="", next_attempt_at__gt=now):
        times.append(capture.next_attempt_at)
    if not times:
        return None
    return max((min(times) - now).total_seconds(), 0)


# ── One request, one check ──────────────────────────────────────────────


def send(capture, now=None):
    """Ask the Archive to capture the copy's address (and take a screenshot)."""
    now = now or timezone.now()
    capture.attempts += 1
    capture.requested_at = now
    capture.checked_at = None
    capture.next_attempt_at = None
    try:
        answer = _request(
            SAVE_URL,
            data={"url": capture.requested_url, "capture_screenshot": "1"},
        )
        job_id = answer.get("job_id")
        if not job_id:
            raise _error_from(answer)
    except ArchiveError as error:
        _record_error(capture, error, now)
        return
    capture.job_id = str(job_id)[:100]
    capture.error = ""
    capture.save()


def check(capture, now=None):
    """Ask the Archive how the copy's job went, and record the answer."""
    now = now or timezone.now()
    capture.checked_at = now
    try:
        answer = _request(STATUS_URL.format(job_id=urllib.parse.quote(capture.job_id, safe="")))
        status = answer.get("status")
        if status == "success":
            _record_success(capture, answer)
            return
        if status == "error":
            raise _error_from(answer)
        # "pending", or anything else: still waiting.
    except ArchiveError as error:
        if not error.temporary or error.code:
            # The Archive answered: the job itself failed.
            _record_error(capture, error, now)
            return
        # The question itself failed (network, the Archive busy): ask again
        # next time, unless the job has waited too long.
    if capture.requested_at and now - capture.requested_at > RESULT_WAIT:
        _record_error(capture, ArchiveError("no result from the Wayback Machine within 10 minutes"), now)
        return
    capture.save()


def _record_success(capture, answer):
    """Fill in the saved copy, and add the screenshot copy if there is one."""
    timestamp = str(answer.get("timestamp", ""))
    captured_url = answer.get("original_url") or capture.requested_url
    capture.status = Capture.Status.OK
    capture.url = SNAPSHOT_URL.format(timestamp=timestamp, url=captured_url)
    capture.captured_at = _parse_timestamp(timestamp) or timezone.now()
    capture.error = ""
    capture.next_attempt_at = None
    capture.save()
    screenshot = answer.get("screenshot")
    if screenshot:
        # The Archive's address for the screenshot; it is given with http,
        # and the Wayback Machine serves it over https too.
        if screenshot.startswith("http://"):
            screenshot = "https://" + screenshot[len("http://") :]
        # Last among the source's copies, which is right after the page copy
        # unless copies were added while it was being saved.
        last = Capture.objects.filter(source=capture.source).aggregate(last=Max("sort_order"))["last"]
        Capture.objects.create(
            source=capture.source,
            sort_order=(last or 0) + 1,
            method=Capture.Method.WAYBACK_SCREENSHOT,
            url=screenshot,
            captured_at=capture.captured_at,
            status=Capture.Status.OK,
            job_id=capture.job_id,
            requested_url=capture.requested_url,
            requested_at=capture.requested_at,
            checked_at=capture.checked_at,
            attempts=capture.attempts,
        )


def _record_error(capture, error, now):
    """A temporary error waits for the next try, unless the tries are used up; anything else fails."""
    capture.error = error.text
    if error.temporary and capture.attempts < MAX_ATTEMPTS:
        capture.status = Capture.Status.PENDING
        capture.job_id = ""
        capture.next_attempt_at = now + RETRY_WAITS[capture.attempts - 1]
    else:
        capture.status = Capture.Status.FAILED
        capture.next_attempt_at = None
    capture.save()


def _error_from(answer):
    """An ArchiveError from the Archive's error answer: its code, in plain words where known."""
    code = str(answer.get("status_ext") or "")
    message = str(answer.get("message") or "").strip()
    words = ERROR_WORDS.get(code) or message or "the Wayback Machine gave no reason"
    text = f"{words} ({code})" if code else words
    temporary = code not in PERMANENT_ERRORS
    return ArchiveError(text[:1000], code=code or "unknown", temporary=temporary)


def _parse_timestamp(value):
    """The Archive's timestamp (YYYYMMDDHHMMSS, UTC) as a datetime, or None."""
    try:
        return datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _request(url, data=None):
    """
    Send one request to the Archive with the keys, and return its JSON.

    A POST when `data` is given, a GET otherwise. Raises ArchiveError: a
    refused key fails at once; a network error, a timeout, a busy Archive
    (429, 5xx) or an answer that is not JSON is temporary.
    """
    headers = {
        "Accept": "application/json",
        "Authorization": f"LOW {settings.WAYBACK_ACCESS_KEY}:{settings.WAYBACK_SECRET_KEY}",
        "User-Agent": "nunayugam-wayback/1",
    }
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    request = urllib.request.Request(url, data=body, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise ArchiveError(
                f"the Wayback Machine refused the keys (HTTP {error.code}); "
                "check WAYBACK_ACCESS_KEY and WAYBACK_SECRET_KEY",
                temporary=False,
            ) from error
        raise ArchiveError(f"the Wayback Machine answered HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ArchiveError(f"the Wayback Machine could not be reached ({error})") from error
    try:
        answer = json.loads(raw)
    except ValueError as error:
        raise ArchiveError("the Wayback Machine's answer could not be read") from error
    if not isinstance(answer, dict):
        raise ArchiveError("the Wayback Machine's answer could not be read")
    return answer
