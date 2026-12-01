"""
What the home page and the corrections page show besides their editable text.

The home page (website.models.HomePage) has its text in the admin. Around it
this module puts the pinned entries, the count so far, the newest actions
and statements, and the topics. Entries chosen automatically (when nothing
is pinned, and in the "recent" lists) leave out withdrawn ones; a pinned
entry is shown as chosen.
"""

from django.db.models import Q

from entries.models import FactSheet
from evidence.models import ActionCitation, Capture, ContradictedCitation, Source, StatementCitation, TruthCitation

from . import queries
from .presenters import (
    ActionCard,
    QuoteView,
    StatementCard,
    card_for,
    chart_for,
    citation_text,
    entry_path,
    published_date,
)
from .text import MONTHS_EN, PartialDate

# How many cards each automatic list shows.
ALSO_PINNED = 3
RECENT_ACTIONS = 2
RECENT_STATEMENTS = 6


class MainPin:
    """The large card beside the home page's opening: one fact sheet, its quote, chart and verdict."""

    def __init__(self, sheet, pinned, sizes, request):
        """`pinned` says whether the editor chose it, or it is simply the newest."""
        self.card = StatementCard(sheet, sizes)
        self.obj = sheet
        self.pinned = pinned
        self.url = entry_path(sheet)
        self.id = sheet.display_id()
        self.published = published_date(sheet)
        self.quote = QuoteView(sheet.quote_original, sheet.quote_language, sheet.quote_translation)
        self.said = PartialDate(sheet.said_on, sheet.said_on_precision) if sheet.said_on else None
        self.chart = chart_for(sheet)
        self.verdict_en = sheet.verdict_en
        self.verdict_ml = sheet.verdict_ml
        # "Said 3 times since August": the month the statement was first made.
        self.repeat_count = self.card.repeat_count
        self.first_month = ""
        if self.repeat_count:
            members = queries.family_members(sheet)
            first = members[0]
            if first.said_on:
                self.first_month = MONTHS_EN[first.said_on.month - 1]
        # "4 sources, all saved": the different sources it cites, and how
        # many of them have a saved copy.
        source_ids = set(StatementCitation.objects.filter(fact_sheet=sheet).values_list("source_id", flat=True))
        source_ids |= set(TruthCitation.objects.filter(fact_sheet=sheet).values_list("source_id", flat=True))
        self.source_count = len(source_ids)
        self.saved_count = (
            Source.objects.filter(pk__in=source_ids, captures__status=Capture.Status.OK).distinct().count()
        )
        self.citation = citation_text(sheet, sheet.statement_en or sheet.statement_ml, request, self.published, None)


def _pinned_entries(page):
    """The "Also pinned" entries the editor chose that are published, in their order."""
    entries = []
    for pin in page.pins.all():
        entry = pin.entry
        if entry is not None and entry.live and entry.public_id:
            entries.append(entry)
    return entries


def _newest_entries(exclude_sheets, limit):
    """The newest published fact sheets and actions together, not withdrawn, leaving some sheets out."""
    sheets = list(
        queries.not_withdrawn(queries.published_fact_sheets())
        .exclude(pk__in=exclude_sheets)
        .order_by("-first_published_at")[:limit]
    )
    actions = list(queries.not_withdrawn(queries.published_actions()).order_by("-first_published_at")[:limit])
    return sorted(sheets + actions, key=lambda entry: entry.first_published_at, reverse=True)[:limit]


def source_count():
    """How many different sources the published entries cite, with every kind of citation counted."""
    sheets = queries.published_fact_sheets().values("pk")
    actions = queries.published_actions().values("pk")
    ids = set(StatementCitation.objects.filter(fact_sheet__in=sheets).values_list("source_id", flat=True))
    ids |= set(TruthCitation.objects.filter(fact_sheet__in=sheets).values_list("source_id", flat=True))
    ids |= set(ActionCitation.objects.filter(action__in=actions).values_list("source_id", flat=True))
    ids |= set(ContradictedCitation.objects.filter(action__in=actions).values_list("source_id", flat=True))
    return len(ids)


def home_context(page, request):
    """Everything the home page shows besides its own text."""
    sizes = queries.family_sizes()

    # The main pinned sheet: the chosen one if it is published, else the newest.
    main_sheet = page.main_pin if page.main_pin_id else None
    main_pinned = main_sheet is not None and main_sheet.live and bool(main_sheet.public_id)
    if not main_pinned:
        main_sheet = queries.not_withdrawn(queries.published_fact_sheets()).order_by("-first_published_at").first()
    main = MainPin(main_sheet, main_pinned, sizes, request) if main_sheet else None
    shown_sheets = [main_sheet.pk] if main_sheet else []

    # The other pinned entries: as chosen, else the newest.
    also = _pinned_entries(page)
    also_pinned = bool(also)
    if not also_pinned:
        also = _newest_entries(shown_sheets, ALSO_PINNED)
    shown_sheets += [entry.pk for entry in also if isinstance(entry, FactSheet)]
    also_cards = [card_for(entry, sizes) for entry in also]

    # The count so far, without withdrawn entries.
    counted = queries.not_withdrawn(queries.published_fact_sheets())
    ratings = queries.rating_counts(counted)

    # The newest actions, and the newest statements not already shown.
    actions = queries.not_withdrawn(queries.published_actions()).order_by("-first_published_at")[:RECENT_ACTIONS]
    recent = (
        queries.not_withdrawn(queries.published_fact_sheets())
        .exclude(pk__in=shown_sheets)
        .order_by("-first_published_at")[:RECENT_STATEMENTS]
    )

    return {
        "nav": "home",
        "main": main,
        "also": also_cards,
        "also_pinned": also_pinned,
        "statement_total": queries.published_fact_sheets().count(),
        "counted_total": counted.count(),
        "rating_counts": ratings,
        "action_total": queries.published_actions().count(),
        "counted_actions": queries.not_withdrawn(queries.published_actions()).count(),
        "source_total": source_count(),
        "recent_actions": [ActionCard(action) for action in actions],
        "recent_statements": [StatementCard(sheet, sizes) for sheet in recent],
        "home_topics": queries.topics_with_counts(),
    }


class LogItem:
    """One line of the corrections page: a correction note or a withdrawal, with its entry."""

    def __init__(self, card, kind_key, on, note_en, note_ml):
        """`kind_key` is a label key: a kind of correction, or "withdrawn"."""
        self.card = card
        self.kind_key = kind_key
        self.date = PartialDate(on) if on else None
        self.note_en = note_en
        self.note_ml = note_ml


def corrections_log():
    """Every correction note and withdrawal of the published entries, newest first."""
    items = []
    sizes = queries.family_sizes()
    sheets = queries.published_fact_sheets().prefetch_related("corrections")
    sheets = sheets.filter(Q(corrections__isnull=False) | Q(retracted_on__isnull=False)).distinct()
    actions = queries.published_actions().prefetch_related("corrections")
    actions = actions.filter(Q(corrections__isnull=False) | Q(retracted_on__isnull=False)).distinct()
    for entry, card in [(sheet, StatementCard(sheet, sizes)) for sheet in sheets] + [
        (action, ActionCard(action)) for action in actions
    ]:
        for note in entry.corrections.all():
            items.append(LogItem(card, f"correction_{note.kind}", note.corrected_on, note.note_en, note.note_ml))
        if entry.retracted_on:
            items.append(
                LogItem(card, "withdrawn", entry.retracted_on, entry.retraction_reason_en, entry.retraction_reason_ml)
            )
    items.sort(key=lambda item: item.date.value if item.date else None, reverse=True)
    return items
