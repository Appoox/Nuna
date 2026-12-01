"""
Recording each request (docs/spec.md, section 4b).

Two rows, from what the server can see:

  ServerHit  every request Django answers (minus the exclusions below):
             its path, status and how long it took, and the crawler's
             name if one sent it. The site-health reports.

  PageView   an HTML page served to a browser: only when the page's
             template rendered the tracking tag (so a JSON response or a
             redirect never counts), with a 200, to something that is not
             a crawler. The page script completes it afterwards
             (analytics/views.py: `activity`).

Taken from the Simple Law website's analytics app at its first level only:
no consent is asked, no cookie is read or set, and the IP address is never
read. Everyone's page views are recorded the same way.

── Never recorded ────────────────────────────────────────────────────────
The admin, the analytics endpoint itself, static and uploaded files,
Wagtail previews (including the admin's preview of a fact sheet or an
action), and anyone logged in — the editor reading their own pages would
otherwise be most of the traffic on a small site.

── Never breaks a page ───────────────────────────────────────────────────
Recording happens after the page has been built, and any failure in it
is logged and swallowed: an analytics bug must never cost a visitor the
page they asked for.
"""

import logging
import time
import uuid

from django.conf import settings

from .client import campaign, parse_agent, preferred_language, referrer
from .models import PageView, ServerHit

logger = logging.getLogger(__name__)

#: Paths never recorded. The analytics endpoint is listed so that the page
#: script's own reports are not counted as traffic. Django's own admin
#: (/django-admin/) is not installed in Nuna; it stays listed, as in Simple
#: Law, in case it is added for Django-Q2's task screens.
EXCLUDED_PREFIXES = (
    "/admin/",
    "/django-admin/",
    "/site-activity/",
)


def is_excluded(path):
    """
    True for a path that is never recorded: the admin, the endpoint, and
    static and uploaded files (their addresses are read from the settings,
    where Django has already added the leading slash).
    """
    return path.startswith(EXCLUDED_PREFIXES) or path.startswith(
        (settings.STATIC_URL, settings.MEDIA_URL)
    )


class AnalyticsMiddleware:
    """Times each request, then records it (see the module's notes)."""

    def __init__(self, get_response):
        """Django's middleware set-up: keep the next step of the chain."""
        self.get_response = get_response

    def __call__(self, request):
        """Answer the request, timing it, then record what was answered."""
        if is_excluded(request.path_info):
            return self.get_response(request)

        # The id the page view will have, handed out before the page is
        # built so the tracking tag can sign it into the page for the
        # script to report against.
        request.analytics_page_view_id = uuid.uuid4()
        started = time.perf_counter()
        response = self.get_response(request)
        duration_ms = round((time.perf_counter() - started) * 1000)

        try:
            self.record(request, response, duration_ms)
        except Exception:
            logger.exception("Analytics could not record %s", request.path_info)
        return response

    def record(self, request, response, duration_ms):
        """Write the ServerHit, and the PageView if this was a page worth counting."""
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            return
        if getattr(request, "is_preview", False):
            return

        agent = parse_agent(request.META.get("HTTP_USER_AGENT", ""))
        ServerHit.objects.create(
            path=request.path[:512],
            status=response.status_code,
            duration_ms=duration_ms,
            crawler=agent.crawler,
        )

        if (
            agent.crawler
            or request.method != "GET"
            or response.status_code != 200
            or not getattr(request, "_analytics_tracked", False)
        ):
            return
        self.record_page_view(request, agent)

    def record_page_view(self, request, agent):
        """Write the PageView, with everything the server can see; the script adds the rest."""
        referrer_domain, internal = referrer(request)
        page = getattr(request, "_analytics_page", None)
        PageView(
            id=request.analytics_page_view_id,
            page_id=getattr(page, "pk", None),
            path=request.path[:512],
            # Set by the tracking tag from the page's interface language.
            locale=getattr(request, "_analytics_locale", "")[:16],
            is_visit=not internal,
            referrer_domain=referrer_domain,
            language=preferred_language(request),
            browser=agent.browser,
            os=agent.os,
            device=agent.device,
            **campaign(request),
        ).save(force_insert=True)
