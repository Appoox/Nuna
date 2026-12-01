"""
Choosing the language of the interface, and writing its words and dates.

The reader may switch the menus and labels to Malayalam with the header's
switch (the owner's decision of 29 November 2026). The choice is kept in a
cookie in the reader's browser; the page address stays the same, and the
entries themselves always show both languages.

A label is looked up in labels.LABELS. When the chosen language has no text
for it, English is used. Values put into a label, such as a date, are written
in the label's own language: "Published 4 November 2026" in English, and the
Malayalam form of the date in a Malayalam label.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

from django.utils import timezone

from entries.choices import DatePrecision

from .labels import LABELS, MONTHS_ML, ORDINALS_EN, ORDINALS_ML

# The two languages of the interface. English is the default.
ENGLISH = "en"
MALAYALAM = "ml"
LANGUAGES = (ENGLISH, MALAYALAM)

# The cookie that remembers the reader's choice, and how long it lasts (a year).
LANGUAGE_COOKIE = "interface_language"
LANGUAGE_COOKIE_AGE = 365 * 24 * 60 * 60

# English month names, written out here so they never depend on the
# server's own language settings.
MONTHS_EN = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def interface_language(request):
    """The reader's chosen interface language: "ml" if chosen in the cookie, otherwise "en"."""
    if request is not None and request.COOKIES.get(LANGUAGE_COOKIE) == MALAYALAM:
        return MALAYALAM
    return ENGLISH


def other_language(language):
    """The other of the two languages."""
    return ENGLISH if language == MALAYALAM else MALAYALAM


# ---------------------------------------------------------------------------
# Values that are written differently in each language
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PartialDate:
    """
    A date and how much of it is known (rule 16: a date may be known only to the month or year).

    `style` is "long" (4 November 2026) or "short" (4 Nov 2026). A date
    known to the day can also be written without its year, "day_month"
    (4 Nov), for a pair of dates in the same year.
    """

    value: date
    precision: str = DatePrecision.DAY
    style: str = "long"

    def written(self, language):
        """The date in `language`, leaving off what is not known."""
        return format_date(self.value, self.precision, self.style, language)

    def __str__(self):
        """In English, for use outside a label."""
        return self.written(ENGLISH)


@dataclass(frozen=True)
class Ordinal:
    """A position such as "third", written in a label's language; None in Malayalam where unknown."""

    number: int

    def written(self, language):
        """The ordinal word, or None when the language has no word for this number yet."""
        if language == MALAYALAM:
            return ORDINALS_ML.get(self.number)
        return ORDINALS_EN.get(self.number, f"{self.number}th")


@dataclass(frozen=True)
class LanguageName:
    """The name of a language ("ml", "en" or "other"), written in a label's language."""

    code: str

    def written(self, language):
        """For example "Malayalam" in English, or the label's Malayalam where there is one."""
        key = {"ml": "language_ml", "en": "language_en"}.get(self.code, "language_other")
        english, malayalam = LABELS[key]
        return malayalam if language == MALAYALAM else english


@dataclass(frozen=True)
class LabelValue:
    """Another label used as a value inside a label, such as a rating's name."""

    key: str

    def written(self, language):
        """The other label in `language`, or None if it has none there."""
        english, malayalam = LABELS[self.key]
        return malayalam if language == MALAYALAM else english


def format_date(value, precision=DatePrecision.DAY, style="long", language=ENGLISH):
    """
    Write a date in English or Malayalam, leaving off the part that is not known.

    English: "4 November 2026", "November 2026", "2026"; in the short style
    "4 Nov 2026" and "Nov 2026"; "day_month" gives "4 Nov".
    Malayalam (the mock-up's order): "2026 നവംബർ 4", "2026 നവംബർ", "2026";
    "day_month" gives "നവംബർ 4".
    A date and time is first turned into the local date (Indian time).
    """
    if value is None:
        return ""
    if isinstance(value, datetime):
        value = timezone.localtime(value).date() if timezone.is_aware(value) else value.date()
    if language == MALAYALAM:
        month = MONTHS_ML[value.month - 1]
        if precision == DatePrecision.YEAR:
            return str(value.year)
        if precision == DatePrecision.MONTH:
            return f"{value.year} {month}"
        if style == "day_month":
            return f"{month} {value.day}"
        return f"{value.year} {month} {value.day}"
    month = MONTHS_EN[value.month - 1]
    if style in ("short", "day_month"):
        month = month[:3]
    if precision == DatePrecision.YEAR:
        return str(value.year)
    if precision == DatePrecision.MONTH:
        return f"{month} {value.year}"
    if style == "day_month":
        return f"{value.day} {month}"
    return f"{value.day} {month} {value.year}"


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


class Label(str):
    """
    A piece of interface text, which also knows its language.

    It behaves as the text itself; `lang` is "en" or "ml", for the page's
    lang="…" attributes. An empty Label means there is nothing to show.
    """

    def __new__(cls, text, lang):
        """Make the text, and remember its language."""
        label = super().__new__(cls, text)
        label.lang = lang
        return label


def _fill(template, values, language):
    """
    Put the values into a label's text, written in `language`.

    Returns None when a value has no form in that language (such as a
    Malayalam ordinal that is not filled in yet), so the caller can treat
    the label as missing there.
    """
    written = {}
    for name, value in values.items():
        if hasattr(value, "written"):
            value = value.written(language)
            if value is None:
                return None
        written[name] = value
    return template.format(**written)


def _text_in(key, language, values):
    """The label's text in `language`, or None if it has none there."""
    english, malayalam = LABELS[key]
    template = malayalam if language == MALAYALAM else english
    if not template:
        return None
    return _fill(template, values, language)


def label(key, language=ENGLISH, **values):
    """
    The label `key` in the reader's `language`, or in English where that is missing.

    `values` fill the label's {placeholders}. Raises KeyError for an unknown
    key, so a misspelt key is noticed in the tests.
    """
    text = _text_in(key, language, values)
    if text is not None:
        return Label(text, language)
    return Label(_text_in(key, ENGLISH, values) or "", ENGLISH)


def label_in_other_language(key, language=ENGLISH, **values):
    """
    The same label in the language that `label` did not use, or an empty Label.

    Used for the second line of a two-language heading, such as "What was
    said" with "പറഞ്ഞത്" under it. When the chosen language had no text and
    `label` fell back to English, there is nothing more to show.
    """
    shown = label(key, language, **values)
    if not shown:
        return Label("", ENGLISH)
    other = other_language(shown.lang)
    text = _text_in(key, other, values)
    return Label(text or "", other)


def _value(obj, name):
    """A field of a model, or a key of a block's value (Wagtail gives those as dictionaries)."""
    if isinstance(obj, Mapping):
        return obj.get(name) or ""
    return getattr(obj, name, "") or ""


def pick(obj, field, language=ENGLISH):
    """
    The `field` of `obj` in the reader's language, or in the other language when that is empty.

    For the editable texts of the pages, which are pairs of fields such as
    `hero_title_en` and `hero_title_ml`. Returns a Label.
    """
    first = _value(obj, f"{field}_{language}")
    if str(first).strip():
        return Label(first, language)
    other = other_language(language)
    return Label(_value(obj, f"{field}_{other}"), other)


def pick_other(obj, field, language=ENGLISH):
    """The other language's text of `field`, if `pick` used the chosen one and the other exists."""
    shown = pick(obj, field, language)
    if not str(shown).strip():
        return Label("", ENGLISH)
    other = other_language(shown.lang)
    return Label(_value(obj, f"{field}_{other}"), other)
