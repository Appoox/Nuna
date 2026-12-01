"""
Tests for the chart of a fact sheet: its parts and the limit on squares.

The chart is edited in the fact sheet's admin form; that form is tested in
evidence/tests/test_fact_sheet_admin.py, as it includes the citations.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from entries.models import CHART_MAX_SQUARES, ChartPart, FactSheet


def make_draft(**fields):
    """Create and return a saved draft fact sheet (not live, so it gets no number)."""
    fields.setdefault("statement_en", "Pension arrears have been paid in full")
    return FactSheet.objects.create(live=False, **fields)


class ChartPartTests(TestCase):
    """The rules of one part of a chart."""

    def test_part_needs_a_label_in_one_language(self):
        """A part with no label in either language is refused by its check and by the database."""
        sheet = make_draft()
        part = ChartPart(fact_sheet=sheet, count=6, label_en="  ", label_ml="")
        with self.assertRaises(ValidationError) as caught:
            part.full_clean()
        self.assertIn("label_en", caught.exception.message_dict)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ChartPart.objects.create(fact_sheet=sheet, count=6, label_en="", label_ml="")

    def test_malayalam_label_alone_is_enough(self):
        """A label in Malayalam only is accepted, and the stray spaces of the English one are removed."""
        part = ChartPart(fact_sheet=make_draft(), count=6, label_en="  ", label_ml="പ്രവർത്തിക്കുന്നത്")
        part.full_clean()
        self.assertEqual(part.label_en, "")

    def test_part_needs_at_least_one_square(self):
        """Zero squares is refused."""
        part = ChartPart(fact_sheet=make_draft(), count=0, label_en="with none")
        with self.assertRaises(ValidationError) as caught:
            part.full_clean()
        self.assertIn("count", caught.exception.message_dict)

    def test_parts_keep_their_order_and_look(self):
        """The parts come back in the order given, with their style; solid is the default."""
        sheet = make_draft()
        ChartPart.objects.create(fact_sheet=sheet, count=7, label_en="with none", style="outline", sort_order=1)
        ChartPart.objects.create(fact_sheet=sheet, count=6, label_en="with a working scanner", sort_order=0)
        parts = FactSheet.objects.get(pk=sheet.pk).chart_part_list()
        self.assertEqual([(part.count, part.style) for part in parts], [(6, "solid"), (7, "outline")])
        self.assertEqual(str(parts[0]), "6 with a working scanner")


class ChartTotalTests(TestCase):
    """The sum of the parts, and the limit checked on every save."""

    def test_total_is_the_sum_of_the_parts(self):
        """chart_total adds up the parts; a sheet without parts has none."""
        sheet = make_draft()
        self.assertEqual(sheet.chart_total(), 0)
        ChartPart.objects.create(fact_sheet=sheet, count=6, label_en="a")
        ChartPart.objects.create(fact_sheet=sheet, count=8, label_en="b")
        self.assertEqual(FactSheet.objects.get(pk=sheet.pk).chart_total(), 14)

    def test_up_to_the_limit_is_accepted(self):
        """Exactly CHART_MAX_SQUARES squares give no saving error."""
        sheet = make_draft()
        sheet.chart_parts = [ChartPart(count=CHART_MAX_SQUARES, label_en="all")]
        self.assertEqual(sheet.saving_errors(), {})

    def test_more_than_the_limit_is_refused_on_every_save(self):
        """One square too many is a saving error, for drafts too."""
        sheet = make_draft()
        # Set in memory, as the admin form does before saving.
        sheet.chart_parts = [ChartPart(count=60, label_en="a"), ChartPart(count=41, label_en="b")]
        errors = sheet.saving_errors()
        self.assertIn("chart_parts", errors)
        self.assertIn("101 squares", errors["chart_parts"])
