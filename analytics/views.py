"""
The public endpoint (docs/spec.md, section 4b).

  /site-activity/   the page script's reports: it ran, the screen class
                    and time zone, time on page and scroll depth, and
                    clicks worth counting

Taken from the Simple Law website's analytics app. Its two consent
endpoints (/analytics-consent/ and /analytics-notice/) are left out: Nuna
measures at the first level only, which asks nothing of the visitor.

The name was checked by Simple Law against the filter lists ad blockers
use by default (EasyPrivacy, EasyList and uBlock Origin's own, October
2026): no rule that applies to a request from the site's own pages matches
it, where `/collect`, `/beacon`, `/event`, `/stats` and the like all do.
"""

import json
import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.core import signing
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from wagtail.documents import get_document_model

from .client import country_from_timezone
from .models import Event, EventKind, PageView, Screen

#: Salt for the signed page view id the tracking tag puts in the page.
TOKEN_SALT = "analytics.page-view"

#: How long a page's token stays good: long enough for a tab left open
#: over a lunch break to report its time on page when it is closed.
TOKEN_MAX_AGE = 24 * 60 * 60

#: Reports are a few hundred bytes; anything much larger is not ours.
MAX_REPORT_BYTES = 2048

#: Clicks counted per page view, so a replayed report cannot inflate them.
MAX_EVENTS_PER_VIEW = 30

#: Longest believable time on one page, in seconds.
MAX_SECONDS = 6 * 60 * 60

#: The hosts of a WhatsApp link: the share button on every entry's page.
WHATSAPP_HOSTS = {"wa.me", "api.whatsapp.com", "web.whatsapp.com", "whatsapp.com"}
#: A file in Wagtail's document library: /documents/<id>/<name>.
_DOCUMENT_PATH = re.compile(r"^/documents/(\d+)/")


def sign_page_view(page_view_id):
    """The signed id the tracking tag puts in a page, for the script to report with."""
    return signing.TimestampSigner(salt=TOKEN_SALT).sign(page_view_id.hex)


def _page_view_for(token):
    """The `PageView` a token names, or None if it is forged, old or gone."""
    if not isinstance(token, str):
        return None
    try:
        value = signing.TimestampSigner(salt=TOKEN_SALT).unsign(
            token, max_age=TOKEN_MAX_AGE
        )
    except signing.BadSignature:
        return None
    return PageView.objects.filter(pk=value).first()


def screen_class(width):
    """The `Screen` class for a CSS pixel width, or "" if it is not a number."""
    try:
        width = int(width)
    except (TypeError, ValueError, OverflowError):
        return ""
    if width <= 0:
        return ""
    if width <= 640:
        return Screen.SMALL
    if width <= 1024:
        return Screen.MEDIUM
    if width <= 1440:
        return Screen.LARGE
    if width <= 1920:
        return Screen.XLARGE
    return Screen.HUGE


def classify_link(href, own_host):
    """
    (kind, target) for a clicked link, or None if it is not worth counting.

    The page script sends the link's address; it is classified here so
    that the rules live in one place. Neither an email address nor a phone
    number is ever kept — only that the button was pressed — and for a
    link to another site only its domain.
    """
    if not isinstance(href, str) or len(href) > 2048:
        return None
    lowered = href.strip().lower()
    if lowered.startswith("mailto:"):
        return EventKind.EMAIL, ""
    if lowered.startswith("tel:"):
        return EventKind.PHONE, ""
    try:
        parts = urlsplit(href.strip())
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    bare = host[4:] if host.startswith("www.") else host
    if bare in WHATSAPP_HOSTS:
        return EventKind.WHATSAPP, ""
    if parts.scheme not in {"http", "https"}:
        return None
    own = own_host.lower().split(":", 1)[0]
    own = own[4:] if own.startswith("www.") else own
    if bare == own:
        match = _DOCUMENT_PATH.match(parts.path)
        if match:
            document = get_document_model().objects.filter(pk=match.group(1)).first()
            return EventKind.DOWNLOAD, (document.title if document else parts.path)[:255]
        # A file stored on this site, such as a saved copy of a source
        # (evidence.models.Capture): counted by its file name, which is
        # public and says what was downloaded.
        media = settings.MEDIA_URL
        if parts.path.startswith(media) and len(parts.path) > len(media):
            return EventKind.DOWNLOAD, unquote(PurePosixPath(parts.path).name)[:255]
        return None
    return EventKind.OUTBOUND, bare[:255]


@csrf_exempt
@require_POST
def activity(request):
    """
    A report from the page script about the page it is running on.

    No cookie and no CSRF token: the only thing that authorises a report
    is the signed page view id the page was served with, and it can only
    ever describe that one page view. Always 204 (or 400 for nonsense), so
    the script has nothing to learn from the answer.

    Sent with `navigator.sendBeacon` as text/plain JSON, which a browser
    sends without a preflight and finishes even as the page is closed.
    """
    if len(request.body) > MAX_REPORT_BYTES:
        return HttpResponseBadRequest()
    try:
        # Infinity and NaN are not JSON, but Python accepts them; read them
        # as nothing.
        report = json.loads(request.body, parse_constant=lambda _name: None)
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest()
    if not isinstance(report, dict):
        return HttpResponseBadRequest()

    view = _page_view_for(report.get("t"))
    if view is None:
        return HttpResponse(status=204)

    kind = report.get("k")
    if kind == "load":
        view.script_ran = True
        view.screen = screen_class(report.get("w")) or view.screen
        if not view.country:
            # The country from the browser's time zone: the only way Nuna
            # places a visitor, as the IP address is never read.
            view.country = country_from_timezone(report.get("z"))
        view.save(update_fields=["script_ran", "screen", "country"])
    elif kind == "leave":
        seconds = _bounded(report.get("s"), MAX_SECONDS)
        depth = _bounded(report.get("d"), 100)
        # The script may report more than once (each time the tab is
        # hidden); the largest figures are the visit's.
        fields = []
        if seconds is not None and seconds > (view.seconds_visible or 0):
            view.seconds_visible = seconds
            fields.append("seconds_visible")
        if depth is not None and depth > (view.scroll_depth or 0):
            view.scroll_depth = depth
            fields.append("scroll_depth")
        if fields:
            view.save(update_fields=fields)
    elif kind == "click":
        classified = classify_link(report.get("h"), request.get_host())
        if classified and view.events.count() < MAX_EVENTS_PER_VIEW:
            Event.objects.create(
                page_view=view, kind=classified[0], target=classified[1]
            )
    else:
        return HttpResponseBadRequest()
    return HttpResponse(status=204)


def _bounded(value, ceiling):
    """A whole number from a report, kept between 0 and `ceiling`, or None if it is not one."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return max(0, min(number, ceiling))
