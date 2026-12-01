"""
The public pages that are not Wagtail pages: entries, lists, search, the language switch.

Addresses (decided 29 November 2026, see website/urls.py):

- /C-142/<slug>/ is the page of a fact sheet or an action. /C-142/, an old
  slug, a lower-case or zero-padded ID (/c-0142/) all forward to it.
- /statements/ and /words-vs-actions/ are the lists, with their filters in
  the address (?topic=3&speaker=5 …), so a filtered list can be linked to.
- /search/?q=… searches both.
- /language/ml/?next=… switches the menus and labels to Malayalam.

Everything works without JavaScript: filters are a form, "Show more" is a
link that shows more of the same list.
"""

import re

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme, urlencode

from entries.models import Action, FactSheet, PublicIdSettings, Speaker

from . import queries
from .entry_pages import action_context, fact_sheet_context
from .presenters import ActionCard, StatementCard, entry_path
from .text import LANGUAGE_COOKIE, LANGUAGE_COOKIE_AGE, LANGUAGES

# How many rows a list shows at first, and how many more each "Show more" adds.
PAGE_SIZE = 20
# How many of each kind the search page shows before "See all … in the list".
SEARCH_LIMIT = 10

# A public ID in an address: letters, a hyphen and a number, in any letter
# case and with any leading zeros (they are tidied by forwarding).
PUBLIC_ID = re.compile(r"^([A-Za-z]{1,5})-0*(\d+)$")


# ---------------------------------------------------------------------------
# The page of one entry
# ---------------------------------------------------------------------------


def entry(request, public_id, slug=None):
    """
    Show a published fact sheet or action, found by its public ID.

    The letters say which kind it is (as set on the "Public IDs" screen).
    Any address that is not exactly the entry's own forwards to it, so the
    short form in citations (/C-142) and addresses with an old slug keep
    working. The forward is temporary (302), as the slug may change again.
    """
    match = PUBLIC_ID.match(public_id)
    if not match:
        raise Http404("No such ID.")
    letters, number = match.group(1).upper(), int(match.group(2))
    prefixes = PublicIdSettings.load()
    if letters == prefixes.fact_sheet_prefix:
        model, template, build = FactSheet, "website/fact_sheet.html", fact_sheet_context
    elif letters == prefixes.action_prefix:
        model, template, build = Action, "website/action.html", action_context
    else:
        raise Http404("No such ID.")
    item = get_object_or_404(model.objects.filter(live=True), public_id=number)
    path = entry_path(item)
    if request.path != path:
        return redirect(path)
    context = {"object": item, **build(item, request)}
    return render(request, template, context)


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------


def _number(value):
    """A whole number from the address, or None when it is missing or not a number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _address(request, **changes):
    """
    This list's address with some filters changed: None or "" removes one.

    "Show more" always starts again from the first page's length unless it
    is given, so changing a filter never keeps a long list.
    """
    params = {key: value for key, value in request.GET.items() if value}
    params.pop("shown", None)
    for key, value in changes.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    query = urlencode(params)
    return f"{request.path}?{query}" if query else request.path


def _shown(request, total):
    """How many rows to show: from the address's `shown`, at least one page, at most all."""
    shown = _number(request.GET.get("shown")) or PAGE_SIZE
    return max(PAGE_SIZE, min(shown, total)) if total else PAGE_SIZE


def statements(request):
    """
    The list of every published fact sheet, with search, filters and sorting.

    The counts beside the rating buttons are of the rows each button shows,
    with the other filters applied; withdrawn sheets are listed, marked, so
    they are counted here.
    """
    query = request.GET.get("q", "").strip()
    rating = request.GET.get("rating", "")
    if rating not in queries.RATINGS:
        rating = ""
    topic_id = _number(request.GET.get("topic"))
    speaker_id = _number(request.GET.get("speaker"))
    sort = request.GET.get("sort", "newest")
    if sort not in ("newest", "oldest", "repeated"):
        sort = "newest"

    sheets = queries.search_fact_sheets(queries.published_fact_sheets(), query)
    if topic_id:
        sheets = sheets.filter(topics=topic_id)
    if speaker_id:
        sheets = sheets.filter(speaker_id=speaker_id)
    counts = queries.rating_counts(sheets)
    all_count = sheets.count()
    if rating:
        sheets = sheets.filter(rating=rating)

    sizes = queries.family_sizes()
    total = sheets.count()
    shown = _shown(request, total)
    if sort == "repeated":
        # Most repeated first, then newest: worked out in Python (see queries).
        ordered = sorted(sheets, key=lambda sheet: (-sizes.get(queries.family_root_id(sheet), 1), -sheet.public_id))
        rows = ordered[:shown]
    else:
        rows = list(sheets.order_by("-public_id" if sort == "newest" else "public_id")[:shown])

    rating_buttons = [{"key": "", "label": "all", "count": all_count, "url": _address(request, rating=None)}]
    for value in queries.RATINGS:
        rating_buttons.append(
            {"key": value, "label": f"rating_{value}", "count": counts[value], "url": _address(request, rating=value)}
        )
    context = {
        "nav": "statements",
        "query": query,
        "rating": rating,
        "topic_id": topic_id,
        "speaker_id": speaker_id,
        "sort": sort,
        "rows": [StatementCard(sheet, sizes) for sheet in rows],
        "total": total,
        "shown": len(rows),
        "more_url": f"{_address(request, shown=shown + PAGE_SIZE)}#row-{shown + 1}" if total > shown else None,
        "rating_buttons": rating_buttons,
        "topic_options": [topic for topic in queries.topics_with_counts() if topic.sheet_count],
        "speaker_options": Speaker.objects.filter(
            fact_sheets__live=True, fact_sheets__public_id__isnull=False
        ).distinct(),
        "checked_most": queries.speakers_checked_most(),
        "clear_url": request.path,
    }
    return render(request, "website/statements.html", context)


def actions(request):
    """The list of every published action, with search, filters and sorting, laid out like the statements."""
    query = request.GET.get("q", "").strip()
    action_type = request.GET.get("type", "")
    if action_type not in Action.ActionType.values:
        action_type = ""
    topic_id = _number(request.GET.get("topic"))
    actor_id = _number(request.GET.get("actor"))
    sort = request.GET.get("sort", "newest")
    if sort not in ("newest", "oldest"):
        sort = "newest"

    items = queries.search_actions(queries.published_actions(), query)
    if topic_id:
        items = items.filter(topics=topic_id)
    if actor_id:
        items = items.filter(actor_id=actor_id)
    if action_type:
        items = items.filter(action_type=action_type)
    total = items.count()
    shown = _shown(request, total)
    rows = list(items.order_by("-public_id" if sort == "newest" else "public_id")[:shown])

    context = {
        "nav": "actions",
        "query": query,
        "action_type": action_type,
        "topic_id": topic_id,
        "actor_id": actor_id,
        "sort": sort,
        "rows": [ActionCard(action) for action in rows],
        "total": total,
        "shown": len(rows),
        "more_url": f"{_address(request, shown=shown + PAGE_SIZE)}#row-{shown + 1}" if total > shown else None,
        "type_options": [value for value in Action.ActionType.values],
        "topic_options": [topic for topic in queries.topics_with_counts() if topic.action_count],
        "actor_options": Speaker.objects.filter(actions__live=True, actions__public_id__isnull=False).distinct(),
        "clear_url": request.path,
    }
    return render(request, "website/actions.html", context)


def search(request):
    """Search both lists at once; each part links on to the full, filtered list."""
    query = request.GET.get("q", "").strip()
    context = {"nav": "search", "query": query}
    if query:
        sheets = queries.search_fact_sheets(queries.published_fact_sheets(), query).order_by("-public_id")
        found_actions = queries.search_actions(queries.published_actions(), query).order_by("-public_id")
        sizes = queries.family_sizes()
        context.update(
            {
                "sheet_count": sheets.count(),
                "sheets": [StatementCard(sheet, sizes) for sheet in sheets[:SEARCH_LIMIT]],
                "action_count": found_actions.count(),
                "found_actions": [ActionCard(action) for action in found_actions[:SEARCH_LIMIT]],
                "sheets_url": "/statements/?" + urlencode({"q": query}),
                "actions_url": "/words-vs-actions/?" + urlencode({"q": query}),
            }
        )
    return render(request, "website/search.html", context)


# ---------------------------------------------------------------------------
# The language switch
# ---------------------------------------------------------------------------


def language(request, language):
    """
    Switch the menus and labels to `language` ("en" or "ml") and go back.

    The choice is kept for a year in a cookie in the reader's browser. Only
    an address on this site is followed back to; anything else goes home.
    """
    if language not in LANGUAGES:
        raise Http404("No such language.")
    target = request.GET.get("next", "/")
    if not url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        target = "/"
    response = redirect(target)
    response.set_cookie(LANGUAGE_COOKIE, language, max_age=LANGUAGE_COOKIE_AGE, samesite="Lax")
    return response
