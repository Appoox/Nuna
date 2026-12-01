"""
Everything the page of one fact sheet, or of one action, shows.

`fact_sheet_context` and `action_context` return what the templates
website/fact_sheet.html and website/action.html need. The public pages
(website/views.py) and the admin's preview (registered in website/apps.py,
see entries/previews.py) both use them, so the preview shows exactly what
readers will see. In the preview the entry may be a draft: it has no ID and
no address yet, and its citations, chart and corrections are those typed in
the form.
"""

from datetime import date

from entries.choices import DatePrecision

from . import queries
from .presenters import (
    ActionCard,
    QuoteView,
    absolute_url,
    chart_for,
    citation_text,
    citation_views,
    correction_views,
    cover_image_url,
    days_between,
    entry_path,
    first_paragraph_text,
    newest_correction_date,
    published_date,
    related_cards,
    topic_counts,
    whatsapp_url,
)
from .text import MONTHS_EN, Ordinal, PartialDate


class FactSheetPage:
    """The page of one fact sheet."""

    def __init__(self, sheet, request, preview=False):
        """Work out every part of the page from `sheet`."""
        self.obj = sheet
        self.preview = preview
        self.id = sheet.display_id()
        self.path = entry_path(sheet)
        self.url = absolute_url(request, self.path)
        self.rating = sheet.rating
        self.topics = list(sheet.topics.all())
        self.topic = self.topics[0] if self.topics else None
        self.speaker = sheet.speaker

        # The title block's dates.
        self.published = published_date(sheet)
        self.corrections = correction_views(sheet)
        self.updated = newest_correction_date(self.corrections)
        self.facts_checked = PartialDate(sheet.truth_as_of) if sheet.truth_as_of else None
        self.withdrawn = PartialDate(sheet.retracted_on) if sheet.retracted_on else None

        # What was said: the quote in two columns, and who said it when.
        self.quote = QuoteView(sheet.quote_original, sheet.quote_language, sheet.quote_translation)
        self.said = PartialDate(sheet.said_on, sheet.said_on_precision) if sheet.said_on else None

        # The citations: those for the statement numbered from 1, those for
        # the record continuing after them, as in the mock-up.
        self.statement_citations = citation_views(sheet.statement_citations.all(), first_number=1)
        self.truth_citations = citation_views(
            sheet.truth_citations.all(), first_number=len(self.statement_citations) + 1
        )
        self.statement_all_saved = bool(self.statement_citations) and all(
            citation.has_saved_copy for citation in self.statement_citations
        )
        self.record_all_saved = bool(self.truth_citations) and all(
            citation.has_saved_copy for citation in self.truth_citations
        )
        self.watch, self.report = self._buttons()

        # The verdict, the chart and the explanation.
        self.chart = chart_for(sheet)

        # The repeats of the same statement, earliest first.
        self.family = self._family()

        # Actions that contradict this statement (published only).
        if sheet.pk:
            actions = queries.published_actions().filter(contradicted_fact_sheet=sheet).order_by("acted_on")
            self.contradicting_actions = [ActionCard(action) for action in actions]
        else:
            self.contradicting_actions = []

        # Citing and sharing.
        title = sheet.statement_en or sheet.statement_ml
        self.citation = citation_text(sheet, title, request, self.published, self.updated)
        self.whatsapp = whatsapp_url(title, self.url)

        # More on the same topic, and from the same speaker.
        self.related = related_cards(sheet, self.topics[:1])
        self.topic_counts = topic_counts(self.topics[:1])
        if sheet.speaker_id:
            self.speaker_count = queries.published_fact_sheets().filter(speaker_id=sheet.speaker_id).count()
        else:
            self.speaker_count = 0

        # The link preview for chat apps and social media.
        self.share_title = title
        self.share_description = sheet.verdict_en or self.quote.english
        self.share_image = cover_image_url(sheet, request)

    def _buttons(self):
        """
        The two buttons under the quote: watch the video, and see the newspaper report.

        "Watch it being said" opens the first video among the statement's
        sources, at the cited moment for YouTube. The report button jumps
        to the first news article or clipping among them. Either may be absent.
        """
        watch = report = None
        for citation in self.statement_citations:
            if watch is None and citation.source.kind == "video":
                url = next((link.url for link in citation.links if link.key == "watch_the_original"), None)
                watch = {"url": url or f"#{citation.anchor}", "time": citation.start}
            if report is None and citation.source.kind in ("news_article", "newspaper_clipping"):
                key = (
                    "see_the_newspaper_report"
                    if citation.source.kind == "newspaper_clipping"
                    else "see_the_news_report"
                )
                report = {"url": f"#{citation.anchor}", "key": key}
        return watch, report

    def _family(self):
        """
        The statement's repeats as a timeline, or None when it was said only once.

        Each item has its date, ID, address and position; `current` is this
        sheet's position (1 for the first time), `count` how many times in all.
        """
        members = queries.family_members(self.obj)
        if len(members) < 2:
            return None
        items = []
        current = 1
        for position, member in enumerate(members, start=1):
            is_current = member is self.obj or (member.pk is not None and member.pk == self.obj.pk)
            if is_current:
                current = position
            items.append(
                {
                    "position": position,
                    "ordinal": Ordinal(position),
                    "date": PartialDate(member.said_on, member.said_on_precision) if member.said_on else None,
                    "id": member.display_id(),
                    "url": entry_path(member),
                    "current": is_current,
                }
            )
        return {
            "items": items,
            "current": current,
            "ordinal": Ordinal(current),
            "count": len(members),
            "latest": current == len(members),
        }


class ActionPage:
    """The page of one action: what was said, what was done, and why it matters."""

    def __init__(self, action, request, preview=False):
        """Work out every part of the page from `action`."""
        self.obj = action
        self.preview = preview
        self.card = ActionCard(action)
        self.id = action.display_id()
        self.path = entry_path(action)
        self.url = absolute_url(request, self.path)
        self.topics = list(action.topics.all())
        self.action_type = action.action_type or "other"
        self.published = published_date(action)
        self.corrections = correction_views(action)
        self.updated = newest_correction_date(self.corrections)
        self.withdrawn = PartialDate(action.retracted_on) if action.retracted_on else None

        # What was said: from the linked fact sheet, or stored in the action.
        sheet = action.contradicted_fact_sheet
        self.linked_sheet = sheet if sheet is not None and sheet.live and sheet.public_id else None
        if sheet is not None:
            self.said_citations = citation_views(sheet.statement_citations.all())
            self.said_title_en = sheet.speaker_title_en
        else:
            self.said_citations = citation_views(action.contradicted_citations.all())
            self.said_title_en = action.contradicted_speaker_title_en
        self.quote = self.card.quote
        self.said = self.card.said

        # What was done.
        self.acted = self.card.acted
        self.did_en = first_paragraph_text(action.description_en)
        self.did_ml = first_paragraph_text(action.description_ml)
        self.done_citations = citation_views(action.action_citations.all())

        # The gap between the two, drawn as a line with the months on it.
        self.days = days_between(self.said, self.acted)
        self.timeline = self._timeline() if self.days else None

        # Citing and sharing.
        title = action.title_en or action.title_ml
        self.citation = citation_text(action, title, request, self.published, self.updated)
        self.whatsapp = whatsapp_url(title, self.url)

        # More on the same topics.
        self.related = related_cards(action, self.topics)
        self.topic_counts = topic_counts(self.topics)

        # The link preview.
        self.share_title = title
        self.share_description = self.did_en or self.quote.english
        self.share_image = cover_image_url(action, request)

    def _timeline(self):
        """
        The marks along the line from the words to the action.

        The two ends carry their dates ("3 Mar", "9 Jul"); in between, the
        start of each month is marked by its name, placed in proportion. A
        gap of more than a year marks only the start of each year.
        """
        start, end = self.said.value, self.acted.value
        span = (end - start).days or 1
        marks = []
        month_starts = []
        year, month = start.year, start.month
        while True:
            month += 1
            if month > 12:
                year, month = year + 1, 1
            first = date(year, month, 1)
            if first >= end:
                break
            month_starts.append(first)
        by_year = len(month_starts) > 12
        if by_year:
            month_starts = [first for first in month_starts if first.month == 1]
        for first in month_starts:
            left = round((first - start).days / span * 100, 2)
            # A mark too close to either end would run into the end's date.
            if left < 8 or left > 92:
                continue
            text = str(first.year) if by_year else MONTHS_EN[first.month - 1]
            marks.append({"text": text, "left": left})
        return {
            "start": PartialDate(start, DatePrecision.DAY, "day_month"),
            "end": PartialDate(end, DatePrecision.DAY, "day_month"),
            "marks": marks,
        }


def fact_sheet_context(sheet, request, preview=False):
    """What website/fact_sheet.html needs, besides the sheet itself."""
    return {"entry": FactSheetPage(sheet, request, preview=preview), "nav": "statements"}


def action_context(action, request, preview=False):
    """What website/action.html needs, besides the action itself."""
    return {"entry": ActionPage(action, request, preview=preview), "nav": "actions"}


def preview_fact_sheet_context(sheet, request):
    """The same, for the admin's preview (see entries/previews.py)."""
    return fact_sheet_context(sheet, request, preview=True)


def preview_action_context(action, request):
    """The same, for the admin's preview of an action."""
    return action_context(action, request, preview=True)
