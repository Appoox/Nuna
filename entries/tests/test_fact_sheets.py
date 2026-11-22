"""
Tests for fact sheets that need nothing from the "evidence" app.

The publishing rules that involve citations, and the admin screens, are
tested in evidence/tests/test_fact_sheet_admin.py, because citations live in
the "evidence" app and "entries" never imports from it.
"""

from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from entries.models import FactSheet, FactSheetCorrection, PublicIdSettings, Speaker, Topic

# A Malayalam summary: "Pension arrears have been paid in full".
PENSION_ML = "പെൻഷൻ കുടിശ്ശിക മുഴുവനായി നൽകി"


def make_draft(**fields):
    """
    Create and return a saved draft fact sheet.

    `live=False` matters: Wagtail's own default for a new row is "live", and
    a live fact sheet is given a public number.
    """
    fields.setdefault("statement_en", "Pension arrears have been paid in full")
    return FactSheet.objects.create(live=False, **fields)


def publish(sheet):
    """Publish the fact sheet as Wagtail does, and return it as now stored."""
    sheet.save_revision().publish()
    return FactSheet.objects.get(pk=sheet.pk)


class FactSheetFieldTests(TestCase):
    """The choice lists, defaults and display of a fact sheet."""

    def test_ratings(self):
        """The ratings are False, Misleading and Unsupported, stored in lower case."""
        self.assertEqual(FactSheet.Rating.values, ["false", "misleading", "unsupported"])
        self.assertEqual(FactSheet.Rating.labels, ["False", "Misleading", "Unsupported"])

    def test_empty_draft_is_valid(self):
        """A draft may be saved with nothing filled in (rule 3)."""
        FactSheet().full_clean()

    def test_date_is_shown_as_far_as_it_is_known(self):
        """The precision decides how much of the date of the statement is shown."""
        sheet = FactSheet(said_on=date(2023, 3, 5))
        for precision, expected in (("day", "5 March 2023"), ("month", "March 2023"), ("year", "2023")):
            with self.subTest(precision=precision):
                sheet.said_on_precision = precision
                self.assertEqual(sheet.said_on_display(), expected)

    def test_partial_date_is_stored_as_typed(self):
        """With year precision the stored day and month are left exactly as entered (rule 16)."""
        sheet = make_draft(said_on=date(2023, 3, 17), said_on_precision="year")
        sheet.refresh_from_db()
        self.assertEqual(sheet.said_on, date(2023, 3, 17))

    def test_draft_is_shown_by_its_summary(self):
        """Without a number, the label is the start of the summary, in either language."""
        self.assertEqual(str(FactSheet(statement_en="Roads were repaired")), "Roads were repaired")
        self.assertEqual(str(FactSheet(statement_ml=PENSION_ML)), PENSION_ML)
        self.assertEqual(str(FactSheet()), "(no summary yet)")

    def test_long_summary_is_shortened_in_labels(self):
        """Lists and choosers show at most 80 characters of the summary."""
        self.assertEqual(len(str(FactSheet(statement_en="word " * 40))), 80)

    def test_summaries_are_trimmed(self):
        """Spaces around a summary are removed during validation."""
        sheet = FactSheet(statement_en="  Roads were repaired ", statement_ml=f" {PENSION_ML}  ")
        sheet.full_clean()
        self.assertEqual((sheet.statement_en, sheet.statement_ml), ("Roads were repaired", PENSION_ML))


class SlugTests(TestCase):
    """The English slug: generated when empty, always editable."""

    def test_slug_is_made_from_the_english_summary(self):
        """An empty slug is filled in from the English summary when the sheet is validated."""
        sheet = FactSheet(statement_en="Pension arrears have been paid in full!")
        sheet.full_clean()
        self.assertEqual(sheet.slug, "pension-arrears-have-been-paid-in-full")

    def test_typed_slug_is_kept(self):
        """A slug that was typed in is not replaced."""
        sheet = FactSheet(statement_en="Pension arrears have been paid", slug="pension-arrears")
        sheet.full_clean()
        self.assertEqual(sheet.slug, "pension-arrears")

    def test_malayalam_summary_alone_gives_no_slug(self):
        """The slug is English, so a sheet with only a Malayalam summary needs one typed in."""
        sheet = FactSheet(statement_ml=PENSION_ML)
        sheet.full_clean()
        self.assertEqual(sheet.slug, "")

    def test_long_slug_is_cut_at_a_whole_word(self):
        """The generated slug fits the field (100 characters) and ends with a whole word."""
        sheet = FactSheet(statement_en="abcdefghi " * 15)
        sheet.full_clean()
        self.assertLessEqual(len(sheet.slug), 100)
        self.assertEqual(sheet.slug, "-".join(["abcdefghi"] * 10))

    def test_slug_can_be_changed_after_publishing(self):
        """The owner's decision: the slug stays editable once the sheet is public."""
        sheet = publish(make_draft(slug="first-slug"))
        sheet.slug = "second-slug"
        sheet.full_clean()
        publish(sheet)
        self.assertEqual(FactSheet.objects.get(pk=sheet.pk).slug, "second-slug")

    def test_slug_need_not_be_unique(self):
        """Two fact sheets may have the same slug; the address pattern is not decided yet."""
        make_draft(slug="same-slug")
        make_draft(slug="same-slug").full_clean()


class PublicIdTests(TestCase):
    """Rule 1: a number on first publish, one sequence per kind, never changed."""

    def test_draft_has_no_number(self):
        """A draft that was never published has no number and no ID."""
        sheet = make_draft()
        self.assertIsNone(sheet.public_id)
        self.assertEqual(sheet.display_id(), "")

    def test_first_publish_gives_the_next_number(self):
        """The first published sheet is C-1 and the next one C-2, in the order of publishing."""
        first, second = make_draft(), make_draft()
        second = publish(second)
        first = publish(first)
        self.assertEqual((second.public_id, first.public_id), (1, 2))
        self.assertEqual((second.display_id(), first.display_id()), ("C-1", "C-2"))

    def test_label_starts_with_the_id_once_published(self):
        """A published sheet is shown as its ID and its summary."""
        sheet = publish(make_draft(statement_en="Roads were repaired"))
        self.assertEqual(str(sheet), "C-1 · Roads were repaired")

    def test_number_stays_when_published_again(self):
        """Publishing new changes keeps the number."""
        sheet = publish(make_draft())
        sheet.statement_en = "Changed summary"
        sheet = publish(sheet)
        self.assertEqual(sheet.public_id, 1)

    def test_number_stays_when_an_older_version_is_published(self):
        """
        A version saved before the first publish holds no number; publishing it later keeps the number.

        This is what happens when an editor goes back to an older version in the history.
        """
        sheet = make_draft()
        older_version = sheet.save_revision()
        sheet = publish(sheet)
        older_version.publish()
        self.assertEqual(FactSheet.objects.get(pk=sheet.pk).public_id, 1)

    def test_scheduled_publish_gets_its_number_when_it_goes_live(self):
        """A publish set for a future time gives no number until then."""
        sheet = make_draft(go_live_at=timezone.now() + timedelta(days=1))
        sheet.save_revision().publish()
        self.assertIsNone(FactSheet.objects.get(pk=sheet.pk).public_id)

    def test_numbers_are_unique(self):
        """The database refuses two fact sheets with the same number."""
        publish(make_draft())
        with self.assertRaises(IntegrityError), transaction.atomic():
            FactSheet.objects.create(live=False, public_id=1)

    def test_id_uses_the_letters_from_the_settings(self):
        """Changing the letters before anything is published changes how IDs are written."""
        settings = PublicIdSettings.load()
        settings.fact_sheet_prefix = "FS"
        settings.save()
        self.assertEqual(publish(make_draft()).display_id(), "FS-1")


class RepeatTests(TestCase):
    """Rule 5: a repeat points to the first sheet, which is not itself a repeat."""

    def errors_of(self, sheet):
        """Validate a sheet that is expected to fail, and return its errors by field name."""
        with self.assertRaises(ValidationError) as caught:
            sheet.full_clean()
        return caught.exception.message_dict

    def test_repeat_of_a_first_sheet_is_valid(self):
        """A sheet may point to a sheet that is not a repeat."""
        first = make_draft()
        FactSheet(repeat_of=first).full_clean()

    def test_repeat_of_a_repeat_is_refused(self):
        """Pointing to a repeat is refused, and the message names the first sheet."""
        first = make_draft(statement_en="First time it was said")
        repeat = make_draft(repeat_of=first)
        errors = self.errors_of(FactSheet(repeat_of=repeat))
        self.assertIn("First time it was said", errors["repeat_of"][0])

    def test_sheet_cannot_repeat_itself(self):
        """A sheet pointing to itself is refused."""
        sheet = make_draft()
        sheet.repeat_of = sheet
        self.assertIn("repeat_of", self.errors_of(sheet))

    def test_sheet_with_repeats_cannot_become_a_repeat(self):
        """A sheet that others repeat cannot itself be made a repeat of another sheet."""
        first = make_draft()
        make_draft(repeat_of=first)
        first.repeat_of = make_draft()
        self.assertIn("repeat_of", self.errors_of(first))

    def test_draft_may_repeat_an_unpublished_sheet(self):
        """The owner's decision: a repeat may be saved as a draft before its first sheet is published."""
        FactSheet(repeat_of=make_draft()).full_clean()


class RetractionAndExpiryTests(TestCase):
    """Rule 2: retraction needs a date and a reason; nothing expires or is unpublished."""

    def test_retraction_with_date_and_reason_is_valid(self):
        """A date and a reason in either language make a retraction."""
        FactSheet(retracted_on=date(2026, 11, 1), retraction_reason_ml="തെറ്റായ ഉറവിടം").full_clean()

    def test_retraction_date_without_a_reason_is_refused(self):
        """A retraction date needs a reason."""
        with self.assertRaises(ValidationError) as caught:
            FactSheet(retracted_on=date(2026, 11, 1), retraction_reason_en="  ").full_clean()
        self.assertIn("retraction_reason_en", caught.exception.message_dict)

    def test_reason_without_a_date_is_refused(self):
        """A reason without a date is refused."""
        with self.assertRaises(ValidationError) as caught:
            FactSheet(retraction_reason_en="Wrong source").full_clean()
        self.assertIn("retracted_on", caught.exception.message_dict)

    def test_retracted_sheet_stays_live(self):
        """Retracting and publishing again keeps the sheet public and its number."""
        sheet = publish(make_draft())
        sheet.retracted_on = date(2026, 11, 1)
        sheet.retraction_reason_en = "The quote was misattributed."
        sheet = publish(sheet)
        self.assertTrue(sheet.live)
        self.assertTrue(sheet.is_retracted())
        self.assertEqual(sheet.retraction_display(), "Retracted")
        self.assertEqual(sheet.public_id, 1)

    def test_expiry_date_is_refused(self):
        """A fact sheet cannot be scheduled to go offline."""
        with self.assertRaises(ValidationError) as caught:
            FactSheet(expire_at=timezone.now() + timedelta(days=1)).full_clean()
        self.assertIn("expire_at", caught.exception.message_dict)

    def test_unpublish_is_refused(self):
        """Code that tries to unpublish a fact sheet is stopped."""
        sheet = publish(make_draft())
        with self.assertRaises(PermissionDenied):
            sheet.unpublish()
        self.assertTrue(FactSheet.objects.get(pk=sheet.pk).live)


class DeletionTests(TestCase):
    """Rule 2 and the owner's decisions: what may and may not be deleted."""

    def test_draft_never_published_can_be_deleted(self):
        """A draft that was never published may be deleted, with its versions."""
        sheet = make_draft()
        sheet.save_revision()
        sheet.delete()
        self.assertFalse(FactSheet.objects.exists())
        self.assertFalse(sheet.revisions.exists())

    def test_published_sheet_cannot_be_deleted(self):
        """Deleting a published sheet, alone or in a list, is refused."""
        sheet = publish(make_draft())
        # transaction.atomic() keeps each refused deletion from breaking the test's own transaction.
        with self.assertRaises(ProtectedError), transaction.atomic():
            sheet.delete()
        with self.assertRaises(ProtectedError), transaction.atomic():
            FactSheet.objects.all().delete()
        self.assertTrue(FactSheet.objects.filter(pk=sheet.pk).exists())

    def test_speaker_of_a_fact_sheet_cannot_be_deleted(self):
        """A speaker that a fact sheet uses is protected, even by a draft."""
        speaker = Speaker.objects.create(name_en="A minister")
        make_draft(speaker=speaker)
        with self.assertRaises(ProtectedError), transaction.atomic():
            speaker.delete()

    def test_topic_of_a_fact_sheet_cannot_be_deleted(self):
        """A topic that a fact sheet uses is protected; an unused topic can be deleted."""
        used, unused = Topic.objects.create(name_en="Health"), Topic.objects.create(name_en="Roads")
        sheet = make_draft()
        sheet.topics.set([used])
        sheet.save()
        with self.assertRaises(ProtectedError), transaction.atomic():
            used.delete()
        unused.delete()
        self.assertEqual(list(Topic.objects.all()), [used])

    def test_first_sheet_of_a_repeat_cannot_be_deleted(self):
        """A draft that another sheet repeats is protected."""
        first = make_draft()
        make_draft(repeat_of=first)
        with self.assertRaises(ProtectedError), transaction.atomic():
            first.delete()


class CorrectionTests(TestCase):
    """The public corrections log."""

    def test_kinds(self):
        """The kinds are correction, clarification and update."""
        self.assertEqual(FactSheetCorrection.Kind.values, ["correction", "clarification", "update"])

    def test_note_in_one_language_is_enough(self):
        """A correction needs a kind and a note in English, Malayalam or both."""
        sheet = make_draft()
        FactSheetCorrection(fact_sheet=sheet, kind="update", note_ml="പുതിയ കണക്കുകൾ").full_clean()

    def test_note_is_required(self):
        """A correction with no note, or only spaces, is refused."""
        sheet = make_draft()
        with self.assertRaises(ValidationError) as caught:
            FactSheetCorrection(fact_sheet=sheet, kind="correction", note_en=" ").full_clean()
        self.assertIn("note_en", caught.exception.message_dict)

    def test_database_refuses_a_correction_without_a_note(self):
        """Even without validation, the database rejects a correction with no note."""
        sheet = make_draft()
        with self.assertRaises(IntegrityError), transaction.atomic():
            FactSheetCorrection.objects.create(fact_sheet=sheet, kind="correction")

    def test_date_starts_as_today_in_indian_time(self):
        """A new correction is dated today unless changed."""
        self.assertEqual(FactSheetCorrection().corrected_on, timezone.localdate())

    def test_correction_is_shown_by_kind_and_date(self):
        """The label names the kind and the date."""
        correction = FactSheetCorrection(kind="clarification", corrected_on=date(2026, 3, 5))
        self.assertEqual(str(correction), "Clarification, 5 March 2026")

    def test_corrections_are_part_of_the_published_version(self):
        """Corrections are saved and published together with their sheet."""
        sheet = make_draft()
        sheet.corrections.add(FactSheetCorrection(kind="correction", note_en="Date corrected."))
        sheet = publish(sheet)
        self.assertEqual([c.note_en for c in sheet.corrections.all()], ["Date corrected."])


class PublishingErrorTests(TestCase):
    """Rule 3, as far as it can be tested without citations."""

    def test_empty_sheet_lists_everything_that_is_missing(self):
        """An empty draft names every field that publishing needs."""
        errors = FactSheet().publishing_errors()
        self.assertEqual(
            set(errors),
            {
                "slug",
                "statement_en",
                "rating",
                "speaker",
                "said_on",
                "quote_original",
                "quote_language",
                "statement_citations",
                "truth_citations",
            },
        )

    def test_unsupported_rating_needs_no_truth_citation(self):
        """With the rating Unsupported, a missing truth citation is not listed."""
        errors = FactSheet(rating="unsupported").publishing_errors()
        self.assertNotIn("truth_citations", errors)
        self.assertIn("statement_citations", errors)

    def test_validate_publishable_raises_with_every_reason(self):
        """validate_publishable raises one error listing the same fields."""
        with self.assertRaises(ValidationError) as caught:
            FactSheet().validate_publishable()
        self.assertIn("speaker", caught.exception.message_dict)
