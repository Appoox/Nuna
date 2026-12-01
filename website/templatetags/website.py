"""
Template tags of the public site. Load them with {% load website %}.

- {% t "key" name=value … %} writes a label of labels.py in the reader's
  language (English where the Malayalam is missing). {% t "key" … as x %}
  keeps it in `x`, which also knows its language: lang="{{ x.lang }}".
  `in_language="ml"` asks for a given language instead of the reader's.
- {% t_alt "key" … %} is the same label in the other language, or nothing:
  the second line of a two-language heading.
- {% pick obj "field" %} and {% pick_alt obj "field" %} do the same for an
  editable pair of fields such as `hero_title_en` / `hero_title_ml`.
- {% date value "short" "ml" %} writes a date.
- {{ text|ml_lang }} says whether a text is Malayalam, for lang="…".
"""

import re

from django import template

from ..presenters import entry_path
from ..text import (
    ENGLISH,
    MALAYALAM,
    LabelValue,
    Ordinal,
    PartialDate,
    format_date,
    label,
    label_in_other_language,
)
from ..text import pick as pick_text
from ..text import pick_other as pick_other_text

register = template.Library()

# Any Malayalam letter.
MALAYALAM_LETTER = re.compile(r"[ഀ-ൿ]")


def _language(context, in_language=None):
    """The language asked for, or the reader's."""
    if in_language in (ENGLISH, MALAYALAM):
        return in_language
    return context.get("ui_lang", ENGLISH)


@register.simple_tag(takes_context=True)
def t(context, key, in_language=None, **values):
    """A label in the reader's language (see the module's notes)."""
    return label(key, _language(context, in_language), **values)


@register.simple_tag(takes_context=True)
def t_alt(context, key, in_language=None, **values):
    """The same label in the other language, or an empty text."""
    return label_in_other_language(key, _language(context, in_language), **values)


@register.simple_tag(takes_context=True)
def pick(context, obj, field, in_language=None):
    """One of a pair of editable fields, in the reader's language where it is filled in."""
    return pick_text(obj, field, _language(context, in_language))


@register.simple_tag(takes_context=True)
def pick_alt(context, obj, field, in_language=None):
    """The other field of the pair, for a second line, or an empty text."""
    return pick_other_text(obj, field, _language(context, in_language))


@register.simple_tag
def date(value, style="long", language=ENGLISH):
    """
    Write a date: a PartialDate, a date or a date and time.

    `style` is "long" (4 November 2026), "short" (4 Nov 2026) or
    "day_month" (4 Nov); `language` "en" or "ml".
    """
    if value is None or value == "":
        return ""
    if isinstance(value, PartialDate):
        return format_date(value.value, value.precision, style, language)
    return format_date(value, "day", style, language)


@register.simple_tag
def short(value):
    """A PartialDate in the short style, to put into a label: {% short card.said as d %}."""
    if not isinstance(value, PartialDate):
        return value
    return PartialDate(value.value, value.precision, "short")


@register.simple_tag
def label_value(key):
    """Another label, to put into a label as a value: a rating's name inside a sentence."""
    return LabelValue(key)


@register.filter
def ml_lang(text):
    """ "ml" when the text has Malayalam letters, otherwise "en". For lang="…" on mixed data."""
    return MALAYALAM if MALAYALAM_LETTER.search(str(text or "")) else ENGLISH


@register.filter
def speaker(card_or_speaker, language=ENGLISH):
    """A speaker's name in a language. Works on a speaker, or on anything with `speaker_name()`."""
    if hasattr(card_or_speaker, "speaker_name"):
        return card_or_speaker.speaker_name(language)
    if card_or_speaker is None:
        return ""
    if language == MALAYALAM:
        return card_or_speaker.name_ml or card_or_speaker.name_en
    return card_or_speaker.name_en or card_or_speaker.name_ml


@register.filter
def topic_name(topic, language=ENGLISH):
    """A topic's name in a language, or in the other one when that is empty."""
    if topic is None:
        return ""
    if language == MALAYALAM:
        return topic.name_ml or topic.name_en
    return topic.name_en or topic.name_ml


@register.filter
def lookup(mapping, key):
    """`mapping[key]`, for dictionaries keyed by a variable: counts by rating, for example."""
    try:
        return mapping[key]
    except (KeyError, TypeError, IndexError):
        return ""


@register.filter
def percent(part, whole):
    """`part` as a percentage of `whole`, for the widths of bars; 0 when `whole` is 0."""
    try:
        return round(100 * part / whole, 2) if whole else 0
    except TypeError:
        return 0


@register.filter
def strip_final_stop(text):
    """The text without a full stop at its end, so the page can add its own punctuation."""
    return str(text or "").rstrip().rstrip(".")


@register.simple_tag(takes_context=True)
def t_item(context, item, in_language=None):
    """A label given as an object with `key` and `values`, such as a link under a citation."""
    return label(item.key, _language(context, in_language), **item.values)


@register.simple_tag(takes_context=True)
def source_meta(context, citation):
    """
    The small line under a source's title: publisher, date, and where to look.

    For example "Sample Daily · 5 November 2026 · page 3", or "… · from 12:40
    to 13:05" for a video. The words follow the reader's language; the date
    is written in the language of the words around it.
    """
    language = _language(context)
    parts = []
    if citation.publisher:
        parts.append(citation.publisher)
    if citation.published:
        page_label = label("page_number", language, page=0)
        parts.append(citation.published.written(page_label.lang))
    if citation.page is not None:
        parts.append(label("page_number", language, page=citation.page))
    if citation.start and citation.end:
        parts.append(label("time_from_to", language, start=citation.start, end=citation.end))
    elif citation.start:
        parts.append(label("time_from", language, start=citation.start))
    if citation.locator_note:
        parts.append(citation.locator_note)
    return " · ".join(str(part) for part in parts)


@register.simple_tag
def ordinal(number):
    """A position as an Ordinal value, to put into a label: {% ordinal 3 as o %}."""
    return Ordinal(number)


@register.filter
def entry_url(entry):
    """The address of a published entry's page (see presenters.entry_path), or "#" for a draft."""
    return entry_path(entry) or "#"
