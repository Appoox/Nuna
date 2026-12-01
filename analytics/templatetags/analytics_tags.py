"""
What analytics adds to every public page (docs/spec.md, section 4b):

  {% analytics_script language=ui_lang %}   the page script, with this page
                                            view's signed id — just before
                                            </body>

It is in website/templates/website/base.html, so every public page that
extends it is measured; a response that does not render it — a redirect,
a JSON reply, the admin — is not.

Taken from the Simple Law website's analytics app, whose two other tags
(the consent banner, and the footer link to the consent notice) are left
out: Nuna measures at the first level only and asks nothing of visitors.
"""

from django import template
from django.urls import reverse

from analytics.middleware import is_excluded
from analytics.views import sign_page_view

register = template.Library()


@register.inclusion_tag("analytics/includes/script.html", takes_context=True)
def analytics_script(context, language=""):
    """
    The page script, and, when this page is being measured, the token it
    reports with.

    Rendering this tag is also what tells the middleware that the response
    is a page worth counting (`_analytics_tracked`), which Wagtail page it
    was, and the interface language it was served in (`language`, the
    header's English/Malayalam switch). A logged-in editor is not measured,
    so gets no token, and the script then sends nothing.
    """
    request = context.get("request")
    token = ""
    if (
        request is not None
        and getattr(request, "analytics_page_view_id", None) is not None
        and not is_excluded(request.path_info)
        and not getattr(getattr(request, "user", None), "is_authenticated", False)
        and not getattr(request, "is_preview", False)
    ):
        request._analytics_tracked = True
        request._analytics_locale = str(language or "")
        page = context.get("page")
        # A Wagtail page has a `specific` property; a view's own context
        # variable of the same name would not.
        if hasattr(page, "specific") and getattr(page, "pk", None):
            request._analytics_page = page
        token = sign_page_view(request.analytics_page_view_id)
    return {"token": token, "endpoint": reverse("analytics_activity")}
