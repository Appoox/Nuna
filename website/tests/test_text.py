"""
Tests for the interface's words and dates (website/text.py and website/labels.py).
"""

import re
import string
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase

from entries.models import Action, Correction, FactSheet
from evidence.models import Source
from website.labels import LABELS, MONTHS_ML
from website.text import (
    Label,
    Ordinal,
    PartialDate,
    format_date,
    label,
    label_in_other_language,
    pick,
    pick_other,
)

# The templates of the website app, to check the labels they use.
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


class DateTests(SimpleTestCase):
    """Dates in English and Malayalam, with what is not known left off."""

    def test_english_dates(self):
        """Long, short and day-and-month forms, and partial dates."""
        day = date(2026, 11, 4)
        self.assertEqual(format_date(day), "4 November 2026")
        self.assertEqual(format_date(day, style="short"), "4 Nov 2026")
        self.assertEqual(format_date(day, style="day_month"), "4 Nov")
        self.assertEqual(format_date(day, "month"), "November 2026")
        self.assertEqual(format_date(day, "month", "short"), "Nov 2026")
        self.assertEqual(format_date(day, "year"), "2026")
        self.assertEqual(format_date(None), "")

    def test_malayalam_dates(self):
        """The mock-up's order: year, month, day."""
        day = date(2026, 11, 4)
        self.assertEqual(format_date(day, language="ml"), "2026 നവംബർ 4")
        self.assertEqual(format_date(day, "month", language="ml"), "2026 നവംബർ")
        self.assertEqual(format_date(day, "year", language="ml"), "2026")
        self.assertEqual(len(MONTHS_ML), 12)

    def test_partial_date_is_written_in_each_language(self):
        """A PartialDate put into a label is written in the label's own language."""
        value = PartialDate(date(2026, 11, 14))
        self.assertEqual(label("published_on", date=value), "Published 14 November 2026")
        self.assertEqual(label("correction_update", "ml"), "പുതുക്കൽ")


class LabelTests(SimpleTestCase):
    """Looking up labels, and falling back to English."""

    def test_reader_language_with_english_fallback(self):
        """Malayalam where there is one, English where it is missing; each knows its language."""
        shown = label("what_was_said", "ml")
        self.assertEqual((shown, shown.lang), ("പറഞ്ഞത്", "ml"))
        fallback = label("statements", "ml")
        self.assertEqual((fallback, fallback.lang), ("Statements", "en"))

    def test_other_language_for_a_second_line(self):
        """The second line is the other language, and nothing when the first fell back to English."""
        self.assertEqual(label_in_other_language("what_was_said", "en"), "പറഞ്ഞത്")
        self.assertEqual(label_in_other_language("what_was_said", "ml"), "What was said")
        self.assertEqual(label_in_other_language("statements", "ml"), "")
        self.assertEqual(label_in_other_language("statements", "en"), "")

    def test_malayalam_sentence_needs_its_ordinal(self):
        """The repeat sentence in Malayalam exists for the third time only, as in the mock-up."""
        self.assertEqual(label("nth_time_latest", "ml", ordinal=Ordinal(3)), "ഇത് മൂന്നാം തവണയാണ് ഈ പ്രസ്താവന.")
        second = label("nth_time_latest", "ml", ordinal=Ordinal(2))
        self.assertEqual((second, second.lang), ("This is the second time this statement has been made.", "en"))
        self.assertEqual(label("nth_time_latest", ordinal=Ordinal(12)), "This is the 12th time this statement has been made.")

    def test_unknown_key_is_an_error(self):
        """A misspelt key is not silently shown as nothing."""
        with self.assertRaises(KeyError):
            label("no_such_label")

    def test_pick_from_a_pair_of_fields(self):
        """pick follows the reader's language, and falls back to the other field."""

        class Page:
            hero_title_en = "What was said"
            hero_title_ml = ""

        self.assertEqual((pick(Page, "hero_title", "ml"), pick(Page, "hero_title", "ml").lang), ("What was said", "en"))
        self.assertEqual(pick_other(Page, "hero_title", "en"), "")
        self.assertEqual(pick({"text_en": "", "text_ml": "മലയാളം"}, "text", "en"), "മലയാളം")
        self.assertIsInstance(pick(Page, "hero_title"), Label)


class LabelFileTests(SimpleTestCase):
    """The labels file is complete and consistent."""

    def test_every_label_has_english_and_the_same_placeholders(self):
        """Every label has English text, and a Malayalam text uses the English text's {placeholders}."""
        formatter = string.Formatter()
        for key, (english, malayalam) in LABELS.items():
            with self.subTest(key=key):
                self.assertTrue(english)
                if malayalam:
                    names_en = {name for _, name, _, _ in formatter.parse(english) if name}
                    names_ml = {name for _, name, _, _ in formatter.parse(malayalam) if name}
                    self.assertLessEqual(names_ml, names_en)

    def test_labels_named_by_the_templates_exist(self):
        """Every label a template names directly is in the labels file."""
        pattern = re.compile(r"""\{%\s*t(?:_alt)?\s+['"]([a-z_]+)['"]""")
        for template in TEMPLATES.rglob("*.html"):
            for key in pattern.findall(template.read_text()):
                with self.subTest(template=template.name, key=key):
                    self.assertIn(key, LABELS)

    def test_labels_built_from_choices_exist(self):
        """The labels the templates build from a model's choices exist for every choice."""
        keys = [f"rating_{value}" for value in FactSheet.Rating.values]
        keys += [f"meaning_{value}" for value in FactSheet.Rating.values]
        keys += [f"type_{value}" for value in Action.ActionType.values]
        keys += [f"days_between_{value}" for value in Action.ActionType.values]
        keys += [f"kind_{value}" for value in Source.Kind.values]
        keys += [f"correction_{value}" for value in Correction.Kind.values]
        keys += ["order_newest", "order_oldest", "order_repeated"]
        for key in keys:
            with self.subTest(key=key):
                self.assertIn(key, LABELS)
