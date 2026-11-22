"""
Tests for citations, and for the fact sheet rules that depend on them.

Citations live in this app, so the parts of rule 3 that count citations are
tested here rather than in the "entries" tests.
"""

from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import ProtectedError
from django.test import TestCase

from entries.models import FactSheet, Speaker
from evidence.models import StatementCitation, TruthCitation
from evidence.models.citations import format_seconds

from .test_sources import make_source


def make_complete_draft(**fields):
    """
    Create and return a saved draft fact sheet that has everything publishing needs.

    It has a statement citation and a truth citation. `fields` override any
    of its own fields.
    """
    values = {
        "statement_en": "Pension arrears have been paid in full",
        "rating": FactSheet.Rating.FALSE,
        "speaker": Speaker.objects.create(name_en="A minister"),
        "said_on": date(2026, 3, 5),
        "quote_original": "പെൻഷൻ കുടിശ്ശിക മുഴുവനായി നൽകി",
        "quote_language": "ml",
        "slug": "pension-arrears-paid",
    }
    values.update(fields)
    sheet = FactSheet.objects.create(live=False, **values)
    StatementCitation.objects.create(fact_sheet=sheet, source=make_source(title="Press meet recording"))
    TruthCitation.objects.create(fact_sheet=sheet, source=make_source(title="Treasury figures"))
    return FactSheet.objects.get(pk=sheet.pk)


class CitationRuleTests(TestCase):
    """What a citation may say about where to look."""

    def setUp(self):
        """Every citation needs a source and a fact sheet."""
        self.source = make_source()
        self.sheet = FactSheet.objects.create(live=False)

    def citation(self, **fields):
        """Return an unsaved statement citation of the test source."""
        return StatementCitation(fact_sheet=self.sheet, source=self.source, **fields)

    def test_source_alone_is_enough(self):
        """Page, times, note and excerpt are all optional."""
        self.citation().full_clean()

    def test_source_is_required(self):
        """A citation must point to a source."""
        with self.assertRaises(ValidationError) as caught:
            StatementCitation(fact_sheet=self.sheet).full_clean()
        self.assertIn("source", caught.exception.message_dict)

    def test_page_starts_at_one(self):
        """Page 0 is refused; page 1 is fine."""
        self.citation(page=1).full_clean()
        with self.assertRaises(ValidationError) as caught:
            self.citation(page=0).full_clean()
        self.assertIn("page", caught.exception.message_dict)

    def test_end_time_needs_a_start_time(self):
        """An end without a start is refused."""
        with self.assertRaises(ValidationError) as caught:
            self.citation(end_seconds=90).full_clean()
        self.assertIn("start_seconds", caught.exception.message_dict)

    def test_end_may_not_come_before_the_start(self):
        """The end must be at or after the start."""
        self.citation(start_seconds=75, end_seconds=75).full_clean()
        with self.assertRaises(ValidationError) as caught:
            self.citation(start_seconds=90, end_seconds=75).full_clean()
        self.assertIn("end_seconds", caught.exception.message_dict)

    def test_locator_is_written_in_one_line(self):
        """Page, time span and note are joined; missing parts are left out."""
        self.assertEqual(
            self.citation(page=4, start_seconds=75, end_seconds=90, locator_note="second table").locator_display(),
            "page 4 · 1:15–1:30 · second table",
        )
        self.assertEqual(self.citation(start_seconds=3725).locator_display(), "1:02:05")
        self.assertEqual(self.citation().locator_display(), "")

    def test_seconds_are_written_as_minutes_and_hours(self):
        """Under an hour: m:ss. From an hour on: h:mm:ss."""
        self.assertEqual(format_seconds(5), "0:05")
        self.assertEqual(format_seconds(75), "1:15")
        self.assertEqual(format_seconds(3600), "1:00:00")

    def test_cited_source_cannot_be_deleted(self):
        """A source that a citation uses is protected, also by a citation on a draft."""
        TruthCitation.objects.create(fact_sheet=self.sheet, source=self.source)
        with self.assertRaises(ProtectedError), transaction.atomic():
            self.source.delete()


class PublishingRuleTests(TestCase):
    """Rule 3: what a fact sheet needs before it can be published."""

    def test_complete_sheet_may_be_published(self):
        """A sheet with every required field and both kinds of citation has no publishing errors."""
        self.assertEqual(make_complete_draft().publishing_errors(), {})

    def test_summary_in_malayalam_only_is_enough(self):
        """The summary may be in either language."""
        sheet = make_complete_draft(statement_en="", statement_ml="പെൻഷൻ കുടിശ്ശിക മുഴുവനായി നൽകി")
        self.assertEqual(sheet.publishing_errors(), {})

    def test_statement_citation_is_needed(self):
        """Without a statement citation the sheet cannot be published."""
        sheet = make_complete_draft()
        sheet.statement_citations.all().delete()
        self.assertEqual(list(sheet.publishing_errors()), ["statement_citations"])

    def test_truth_citation_is_needed_unless_unsupported(self):
        """Without a truth citation only an Unsupported sheet can be published."""
        sheet = make_complete_draft()
        sheet.truth_citations.all().delete()
        for rating in ("false", "misleading"):
            with self.subTest(rating=rating):
                sheet.rating = rating
                self.assertEqual(list(sheet.publishing_errors()), ["truth_citations"])
        sheet.rating = "unsupported"
        self.assertEqual(sheet.publishing_errors(), {})

    def test_optional_fields_may_stay_empty(self):
        """Translation, verdict, explanation, facts-checked date, title and topics are not needed."""
        sheet = make_complete_draft()
        self.assertEqual(
            (sheet.quote_translation, sheet.verdict_en, sheet.truth_en, sheet.truth_as_of, sheet.speaker_title_en),
            ("", "", "", None, ""),
        )
        self.assertFalse(sheet.topics.exists())
        self.assertEqual(sheet.publishing_errors(), {})

    def test_repeat_waits_for_its_first_sheet(self):
        """A repeat cannot be published while the sheet it repeats is unpublished."""
        first = make_complete_draft()
        repeat = make_complete_draft(repeat_of=first)
        self.assertEqual(list(repeat.publishing_errors()), ["repeat_of"])
        first.save_revision().publish()
        repeat.refresh_from_db()
        self.assertEqual(repeat.publishing_errors(), {})

    def test_citations_are_kept_with_each_version(self):
        """A citation added after publishing becomes public only when the sheet is published again."""
        sheet = make_complete_draft()
        sheet.save_revision().publish()
        sheet = FactSheet.objects.get(pk=sheet.pk)
        sheet.truth_citations.add(TruthCitation(source=make_source(title="Audit report")))
        draft_version = sheet.save_revision()
        live = FactSheet.objects.get(pk=sheet.pk)
        self.assertEqual(live.truth_citations.count(), 1)
        draft_version.publish()
        self.assertEqual(FactSheet.objects.get(pk=sheet.pk).truth_citations.count(), 2)
