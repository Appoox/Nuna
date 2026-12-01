"""
Addresses of the public pages drawn by website/views.py.

The home page and the editable text pages are Wagtail pages, reached through
Wagtail's own routing (see config/urls.py), which comes after these.
"""

from django.urls import path, re_path

from . import views

# Lets templates name these addresses as "website:statements" and so on.
app_name = "website"

urlpatterns = [
    path("statements/", views.statements, name="statements"),
    path("words-vs-actions/", views.actions, name="actions"),
    path("search/", views.search, name="search"),
    path("language/<str:language>/", views.language, name="language"),
    # An entry by its public ID, with and without its slug. The ID is
    # matched loosely here (any letter case, leading zeros); the view
    # forwards to the exact address.
    re_path(r"^(?P<public_id>[A-Za-z]{1,5}-\d+)/$", views.entry, name="entry_short"),
    re_path(r"^(?P<public_id>[A-Za-z]{1,5}-\d+)/(?P<slug>[-\w]+)/$", views.entry, name="entry"),
]
