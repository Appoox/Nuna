"""
What the public pages show of each entry, worked out once in Python.

The templates stay simple: they are given these small objects, already
holding the IDs, addresses, dates, quotes in each language, the citations
with their saved copies, the chart, and so on. The same objects serve the
real pages and the admin's preview, where the entry may be an unsaved draft
whose citations exist only in the form (they are read with `.all()`, which
works in both cases).

Words of the interface are not decided here: the templates look them up in
labels.py in the reader's language. Dates are kept as PartialDate values, so
each label writes them in its own language.
"""

import math
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from entries.choices import DatePrecision, Language
from entries.models import Action, FactSheet
from evidence.models import Capture, Source

from . import queries
from .labels import SITE_NAME
from .text import ENGLISH, MALAYALAM, LanguageName, PartialDate

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def entry_path(entry):
    """
    The address of a published entry's page, such as /C-142/pension-arrears-paid/.

    The ID is the permanent part; the slug only makes the address readable
    and may change (the old address then forwards to the new one). A draft
    has no ID and no page: None.
    """
    if not entry.public_id:
        return None
    if entry.slug:
        return reverse("website:entry", kwargs={"public_id": entry.display_id(), "slug": entry.slug})
    return reverse("website:entry_short", kwargs={"public_id": entry.display_id()})


def published_date(entry):
    """The day an entry was first published (in Indian time), as a PartialDate, or None for a draft."""
    if entry.first_published_at is None:
        return None
    return PartialDate(timezone.localtime(entry.first_published_at).date())


def speaker_name(speaker, language=ENGLISH):
    """A speaker's name in `language`, or in the other language when that one is empty."""
    if speaker is None:
        return ""
    if language == MALAYALAM:
        return speaker.name_ml or speaker.name_en
    return speaker.name_en or speaker.name_ml


def topic_name(topic, language=ENGLISH):
    """A topic's name in `language`, or in the other language when that one is empty."""
    if language == MALAYALAM:
        return topic.name_ml or topic.name_en
    return topic.name_en or topic.name_ml


def first_paragraph_text(html):
    """
    The plain text of the first paragraph of a rich text field, or "".

    Used for the one-line "what was done" of an action, taken from the start
    of its description. Links and formatting are dropped.
    """
    if not html:
        return ""
    match = re.search(r"<p\b[^>]*>(.*?)</p>", html, flags=re.S)
    text = strip_tags(match.group(1) if match else html)
    return " ".join(text.split())


def file_size_text(size):
    """A file size as people read it: "380 KB", "1.4 MB", "184 MB". 1 KB is 1024 bytes."""
    kilobytes = size / 1024
    if kilobytes < 1024:
        return f"{max(1, round(kilobytes))} KB"
    megabytes = kilobytes / 1024
    if megabytes < 10:
        return f"{megabytes:.1f} MB"
    return f"{round(megabytes)} MB"


def seconds_text(total):
    """A time in a video as m:ss, or h:mm:ss from one hour on: 760 gives "12:40"."""
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def youtube_at(url, seconds):
    """
    The same YouTube address, opening at `seconds`; any other address unchanged.

    The owner agreed (29 November 2026) that the time is added for YouTube
    links only, as other sites have no common way to do it.
    """
    if not url or not seconds:
        return url
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not (host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")):
        return url
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "t"]
    query.append(("t", str(seconds)))
    return urlunsplit(parts._replace(query=urlencode(query)))


# ---------------------------------------------------------------------------
# Citations and their sources
# ---------------------------------------------------------------------------

# Which small icon goes with each kind of source.
SOURCE_ICONS = {
    Source.Kind.VIDEO: "video",
    Source.Kind.NEWS_ARTICLE: "newspaper",
    Source.Kind.NEWSPAPER_CLIPPING: "newspaper",
    Source.Kind.OFFICIAL_DOCUMENT: "document",
    Source.Kind.SOCIAL_MEDIA_POST: "post",
    Source.Kind.OTHER: "document",
}


class SavedLink:
    """One link under a citation: to the original, or to a saved copy."""

    def __init__(self, key, url, **values):
        """`key` is the label (see labels.py); `values` fill its placeholders."""
        self.key = key
        self.url = url
        self.values = values


class CitationView:
    """
    One citation as the page shows it: its source, where to look, the excerpt, and the links.

    A source's `notes` are internal and never shown (rule 10). Only saved
    copies with the status "ok" are linked: a pending or failed automatic
    capture has nothing to show yet.
    """

    def __init__(self, citation, number=None):
        """Read everything the page needs from `citation` and its source."""
        source = citation.source
        self.citation = citation
        self.source = source
        self.number = number
        self.anchor = f"source-{number}" if number else f"source-{source.pk}-{citation.pk or id(citation)}"
        self.kind_key = f"kind_{source.kind}" if source.kind else "kind_other"
        self.icon = SOURCE_ICONS.get(source.kind, "document")
        self.title = source.title
        self.title_lang = MALAYALAM if source.language == Language.MALAYALAM else ENGLISH
        self.publisher = source.publisher
        self.published = (
            PartialDate(source.published_on, source.published_on_precision) if source.published_on else None
        )
        # Where in the source to look.
        self.page = citation.page
        self.start = seconds_text(citation.start_seconds) if citation.start_seconds is not None else ""
        self.end = seconds_text(citation.end_seconds) if citation.end_seconds is not None else ""
        self.locator_note = citation.locator_note
        # The exact words, and their translation into the other language.
        self.excerpt = citation.excerpt_original
        self.excerpt_lang = self.title_lang
        self.excerpt_translation = citation.excerpt_translation
        self.links = self._links()
        self.has_saved_copy = any(link.key != "watch_the_original" and link.key != "original" for link in self.links)

    def _links(self):
        """The original first, then each saved copy in its order."""
        source = self.source
        links = []
        if source.original_url:
            key = "watch_the_original" if source.kind == Source.Kind.VIDEO else "original"
            links.append(SavedLink(key, youtube_at(source.original_url, self.citation.start_seconds)))
        for capture in source.captures.all():
            if capture.status != Capture.Status.OK:
                continue
            if capture.method == Capture.Method.WAYBACK and capture.url:
                links.append(SavedLink("saved_copy_wayback", capture.url))
            elif capture.method == Capture.Method.WAYBACK_SCREENSHOT and capture.url:
                # The full-page screenshot the Wayback job adds beside the copy.
                links.append(SavedLink("saved_screenshot_wayback", capture.url))
            elif capture.method == Capture.Method.ARCHIVE_TODAY and capture.url:
                links.append(SavedLink("saved_copy_archive_today", capture.url))
            elif capture.method == Capture.Method.STORED_FILE and capture.file:
                links.append(self._stored_file_link(capture))
        return links

    def _stored_file_link(self, capture):
        """A stored file, with its type and size: "Saved file · PDF, 2.1 MB"."""
        file_type = Path(capture.file.name).suffix.lstrip(".").upper() or "FILE"
        try:
            size = file_size_text(capture.file.size)
        except OSError:
            # The file is missing on disk: the link is still given, without a size.
            return SavedLink("saved_file_no_size", capture.file.url, type=file_type)
        if self.source.kind == Source.Kind.VIDEO:
            key = "saved_video_file"
        elif self.source.kind == Source.Kind.NEWSPAPER_CLIPPING:
            key = "saved_scan"
        else:
            key = "saved_file"
        return SavedLink(key, capture.file.url, type=file_type, size=size)


def citation_views(citations, first_number=None):
    """CitationViews for a list of citations, numbered from `first_number` (or not numbered)."""
    views = []
    for index, citation in enumerate(citations):
        if citation.source_id is None:
            # A row left half-filled in the preview's form.
            continue
        number = first_number + index if first_number is not None else None
        views.append(CitationView(citation, number))
    return views


# ---------------------------------------------------------------------------
# Quotes
# ---------------------------------------------------------------------------


class QuoteView:
    """
    A quote, set out in two columns: English on the left, Malayalam on the right.

    The exact words go in the column of their language and the translation
    in the other. A quote in another language goes on the left, with its
    translation on the right.
    """

    def __init__(self, original, language, translation):
        """`language` is the quote's language ("ml", "en", "other" or empty)."""
        self.original = original
        self.language = language or ""
        self.translation = translation
        if self.language == Language.MALAYALAM:
            self.left_text, self.left_lang, self.left_is_original = translation, ENGLISH, False
            self.right_text, self.right_lang, self.right_is_original = original, MALAYALAM, True
        elif self.language == Language.ENGLISH:
            self.left_text, self.left_lang, self.left_is_original = original, ENGLISH, True
            self.right_text, self.right_lang, self.right_is_original = translation, MALAYALAM, False
        else:
            # Another language, or not chosen yet (a draft).
            self.left_text, self.left_lang, self.left_is_original = original, "", True
            self.right_text, self.right_lang, self.right_is_original = translation, "", False

    @property
    def language_name(self):
        """The quote's language as a value for labels, written in each label's language."""
        return LanguageName(self.language)

    @property
    def english(self):
        """The quote in English for cards and share text: the original or its translation, else the original."""
        if self.language == Language.ENGLISH:
            return self.original
        return self.translation or self.original

    @property
    def is_translated_from(self):
        """The language the English text was translated from, or "" when it is the original."""
        if self.language != Language.ENGLISH and self.translation:
            return self.language
        return ""


# ---------------------------------------------------------------------------
# The chart
# ---------------------------------------------------------------------------


class ChartView:
    """A fact sheet's chart of squares, ready to draw. None when the sheet has no parts."""

    def __init__(self, sheet):
        """Read the title, note and parts of `sheet`'s chart."""
        self.parts = [part for part in sheet.chart_part_list() if part.count]
        self.total = sum(part.count for part in self.parts)
        self.title_en = sheet.chart_title_en
        self.title_ml = sheet.chart_title_ml
        self.note_en = sheet.chart_note_en
        self.note_ml = sheet.chart_note_ml
        # One entry per square, in order: the part's look.
        self.squares = [part.style for part in self.parts for _ in range(part.count)]

    @property
    def columns(self):
        """
        How many squares per row: one row up to 8, two rows up to 20, then rows of 10.

        14 squares give two rows of 7, as in the mock-up.
        """
        if self.total <= 8:
            return self.total
        if self.total <= 20:
            return math.ceil(self.total / 2)
        return 10

    @property
    def description(self):
        """The chart in words, for screen readers: "14 district hospitals: 6 with a working scanner, …"."""
        parts = ", ".join(f"{part.count} {part.label_en or part.label_ml}" for part in self.parts)
        title = self.title_en or self.title_ml or str(self.total)
        return f"{title}: {parts}"

    @property
    def summary_en(self):
        """The parts in one line: "6 with a working scanner · 1 broken since June · 7 with none"."""
        return " · ".join(f"{part.count} {part.label_en or part.label_ml}" for part in self.parts)


def chart_for(sheet):
    """The sheet's ChartView, or None when it has no chart."""
    chart = ChartView(sheet)
    return chart if chart.parts else None


# ---------------------------------------------------------------------------
# Cards: the short forms of entries, in lists and on the home page
# ---------------------------------------------------------------------------


class StatementCard:
    """A fact sheet in a list or a card: rating, summary, who and when, topic, repeats."""

    kind = "statement"

    def __init__(self, sheet, sizes=None):
        """`sizes` are the family sizes (queries.family_sizes), to show "Said 3 times"."""
        self.obj = sheet
        self.id = sheet.display_id()
        self.url = entry_path(sheet)
        self.rating = sheet.rating
        self.summary_en = sheet.statement_en
        self.summary_ml = sheet.statement_ml
        self.speaker = sheet.speaker
        self.said = PartialDate(sheet.said_on, sheet.said_on_precision, "short") if sheet.said_on else None
        self.said_long = PartialDate(sheet.said_on, sheet.said_on_precision) if sheet.said_on else None
        topics = list(sheet.topics.all())
        self.topics = topics
        self.topic = topics[0] if topics else None
        size = (sizes or {}).get(queries.family_root_id(sheet), 1)
        self.repeat_count = size if size > 1 else 0
        self.withdrawn = PartialDate(sheet.retracted_on, DatePrecision.DAY, "short") if sheet.retracted_on else None
        self.withdrawn_reason_en = sheet.retraction_reason_en
        self.withdrawn_reason_ml = sheet.retraction_reason_ml
        self.published = published_date(sheet)

    def speaker_name(self, language=ENGLISH):
        """The speaker's name in `language`."""
        return speaker_name(self.speaker, language)


class ActionCard:
    """An action in a list or a card: what was said, what was done, and the gap between."""

    kind = "action"

    def __init__(self, action):
        """Read the action and the statement it contradicts, whichever way that is stored."""
        self.obj = action
        self.id = action.display_id()
        self.url = entry_path(action)
        self.title_en = action.title_en
        self.title_ml = action.title_ml
        self.action_type = action.action_type or "other"
        self.actor = action.actor
        self.acted = PartialDate(action.acted_on, action.acted_on_precision) if action.acted_on else None
        sheet = action.contradicted_fact_sheet
        if sheet is not None:
            self.quote = QuoteView(sheet.quote_original, sheet.quote_language, sheet.quote_translation)
            self.said_by = sheet.speaker
            said_on, precision = sheet.said_on, sheet.said_on_precision
        else:
            self.quote = QuoteView(
                action.contradicted_quote_original,
                action.contradicted_quote_language,
                action.contradicted_quote_translation,
            )
            self.said_by = action.contradicted_speaker
            said_on, precision = action.contradicted_said_on, action.contradicted_said_on_precision
        self.said = PartialDate(said_on, precision) if said_on else None
        self.did_en = first_paragraph_text(action.description_en)
        self.did_ml = first_paragraph_text(action.description_ml)
        self.days = days_between(self.said, self.acted)
        topics = list(action.topics.all())
        self.topics = topics
        self.topic = topics[0] if topics else None
        self.withdrawn = PartialDate(action.retracted_on, DatePrecision.DAY, "short") if action.retracted_on else None
        self.withdrawn_reason_en = action.retraction_reason_en
        self.withdrawn_reason_ml = action.retraction_reason_ml
        self.published = published_date(action)

    @property
    def said_did(self):
        """
        The two dates in short: (said, did) as PartialDates for "Said 3 Mar · did 9 Jul 2026".

        Both known to the day and in the same year: the first without its year.
        """
        if self.said is None or self.acted is None:
            return None
        same_year = (
            self.said.precision == DatePrecision.DAY
            and self.acted.precision == DatePrecision.DAY
            and self.said.value.year == self.acted.value.year
        )
        said = PartialDate(self.said.value, self.said.precision, "day_month" if same_year else "short")
        did = PartialDate(self.acted.value, self.acted.precision, "short")
        return said, did

    def actor_name(self, language=ENGLISH):
        """Who acted, in `language`."""
        return speaker_name(self.actor, language)

    def said_by_name(self, language=ENGLISH):
        """Who made the statement, in `language`."""
        return speaker_name(self.said_by, language)


def days_between(said, acted):
    """
    The number of days from the statement to the action, or None.

    Only when both dates are known to the day and the action came after the
    words (the owner's decision: no count from a date known only to the
    month or year).
    """
    if said is None or acted is None:
        return None
    if said.precision != DatePrecision.DAY or acted.precision != DatePrecision.DAY:
        return None
    days = (acted.value - said.value).days
    return days if days >= 0 else None


def card_for(entry, sizes=None):
    """The card of a fact sheet or an action."""
    if isinstance(entry, Action):
        return ActionCard(entry)
    return StatementCard(entry, sizes)


# ---------------------------------------------------------------------------
# The parts shared by both kinds of entry page
# ---------------------------------------------------------------------------


class CorrectionView:
    """One note of an entry's public corrections log."""

    def __init__(self, correction):
        """Read the note's kind, date and text."""
        self.kind_key = f"correction_{correction.kind}" if correction.kind else "correction_correction"
        self.date = PartialDate(correction.corrected_on) if correction.corrected_on else None
        self.note_en = correction.note_en
        self.note_ml = correction.note_ml


def correction_views(entry):
    """The entry's correction notes, in their order, skipping rows left empty in the preview's form."""
    return [CorrectionView(note) for note in entry.corrections.all() if note.note_en or note.note_ml]


def newest_correction_date(corrections):
    """The latest date among the notes, as a PartialDate, or None ("Updated …", decided 29 November 2026)."""
    dates = [note.date.value for note in corrections if note.date]
    return PartialDate(max(dates)) if dates else None


def citation_text(entry, title, request, published, updated):
    """
    The ready-made citation: name, title, ID, dates, short address.

    For example: നുണയുഗം, “Says every district hospital …”, C-142,
    published 12 November 2026, updated 14 November 2026. example.org/C-142
    The address is the short one, which always forwards to the page. The
    words "published" and "updated" stay English: a citation is written once,
    for everyone.
    """
    # The title's own full stop is left out, as the citation goes on after it.
    parts = [SITE_NAME, f"“{(title or '').rstrip().rstrip('.')}”"]
    if entry.public_id:
        parts.append(entry.display_id())
    if published:
        parts.append(f"published {published.written(ENGLISH)}")
    if updated:
        parts.append(f"updated {updated.written(ENGLISH)}")
    text = ", ".join(parts) + "."
    if entry.public_id and request is not None:
        text += f" {request.get_host()}/{entry.display_id()}"
    return text


def whatsapp_url(text, url):
    """A link that opens WhatsApp with the text and the page's address ready to send."""
    return "https://wa.me/?" + urlencode({"text": f"{text} {url}".strip()})


def absolute_url(request, path):
    """The full address of `path` on this site, or "" without a request or a path."""
    if request is None or not path:
        return ""
    return request.build_absolute_uri(path)


def related_cards(entry, topics, limit=4):
    """
    Up to `limit` other published entries that share a topic with `entry`, newest first.

    Fact sheets and actions are mixed, as in the mock-up's "More on …".
    """
    if not topics:
        return []
    sheets = queries.published_fact_sheets().filter(topics__in=topics)
    actions = queries.published_actions().filter(topics__in=topics)
    # The entry itself is not "more" of anything.
    if isinstance(entry, FactSheet) and entry.pk:
        sheets = sheets.exclude(pk=entry.pk)
    if isinstance(entry, Action) and entry.pk:
        actions = actions.exclude(pk=entry.pk)
    sheets = list(sheets.distinct().order_by("-first_published_at")[:limit])
    actions = list(actions.distinct().order_by("-first_published_at")[:limit])
    combined = sorted(sheets + actions, key=lambda item: item.first_published_at, reverse=True)[:limit]
    sizes = queries.family_sizes() if sheets else {}
    return [card_for(item, sizes) for item in combined]


def topic_counts(topics):
    """For each topic: (topic, published fact sheets on it, published actions on it)."""
    counts = []
    for topic in topics:
        sheets = queries.published_fact_sheets().filter(topics=topic).count()
        actions = queries.published_actions().filter(topics=topic).count()
        counts.append((topic, sheets, actions))
    return counts


def cover_image_url(entry, request):
    """The full address of the entry's cover image, resized for link previews, or ""."""
    if entry.cover_image is None or request is None:
        return ""
    rendition = entry.cover_image.get_rendition("fill-1200x630")
    return request.build_absolute_uri(rendition.url)
