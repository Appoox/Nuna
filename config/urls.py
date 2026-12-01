"""
URL routes for the whole project.

The admin, the analytics endpoint, the public site's own pages
(website/urls.py), and Wagtail's routing for the editable pages, which must
come last. The public API is added by a later change.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from analytics import views as analytics_views

urlpatterns = [
    # The Wagtail admin, where editors log in and enter data.
    path("admin/", include(wagtailadmin_urls)),
    # Downloads of files held in Wagtail's document library.
    path("documents/", include(wagtaildocs_urls)),
    # Where the analytics page script reports a page view (analytics/views.py).
    path("site-activity/", analytics_views.activity, name="analytics_activity"),
    # The public site's pages that are not Wagtail pages: each entry, the
    # lists, search and the language switch (see website/urls.py).
    path("", include("website.urls")),
]

if settings.DEBUG:
    # In development Django serves uploaded files itself.
    # In production the web server does this instead.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += [
    # Wagtail's page routing. It matches every remaining address,
    # so it must stay last in the list.
    path("", include(wagtail_urls)),
]
