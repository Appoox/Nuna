"""
The public pages that the admin's preview of an entry can show.

The admin's preview of a fact sheet or an action has two views (Wagtail's
"preview modes"):

- "Public page": the entry as readers will see it on the site;
- "Plain record": every public field on a plain page, the preview that was
  used before the front end existed (rule 20 of the specification).

The public pages belong to the "website" app, which imports this app. So that
this app never has to import "website", the website registers each public
page here when it starts (see website/apps.py), and the entry models look it
up here. Without a registration, the preview falls back to the plain record.
"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class PublicPage:
    """How to draw one kind of entry's public page: a template, and a function that fills it."""

    # The template's name, for example "website/fact_sheet.html".
    template: str
    # Called as context(entry, request); returns a dictionary of everything
    # the template needs besides the entry itself.
    context: Callable


# The registered public pages, by model class.
_public_pages = {}


def register_public_page(model, template, context):
    """Record the template and context function of `model`'s public page."""
    _public_pages[model] = PublicPage(template=template, context=context)


def public_page_for(model):
    """The registered public page of `model`, or None if there is none."""
    return _public_pages.get(model)
