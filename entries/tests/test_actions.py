"""
Tests for actions that need nothing from the "evidence" app.

The publishing rules that involve citations, and the admin screens, are
tested in evidence/tests/test_action_admin.py, as for fact sheets.
"""

from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from entries.models import Action, ActionCorrection, FactSheet, Speaker, Topic
from entries.models.actions import rich_text_is_empty

# A Malayalam title: "Pension scheme withdrawn".
WITHDRAWN_ML = "പെൻഷൻ പദ്ധതി പിൻവലിച്ചു"


def make_action(**fields):
    """
    Create and return a saved draft action.

    `live=False` matters: Wagtail's own default for a new row is "live", and
    a live action is given a public number.
    """
    fields.setdefault("title_en", "Pension scheme withdrawn")
    return Action.objects.create(live=False, **fields)


def publish(entry):
    """Publish the fact sheet or action as Wagtail does, and return it as now stored."""
    entry.save_revision().publish()
    return type(entry).objects.get(pk=entry.pk)


class ActionFieldTests(TestCase):
    """The choice lists, defaults and display of an action."""

    def test_action_types(self):
        """The types are the agreed list, stored in lower case with underscores."""
        self.assertEqual(
            Action.ActionType.values,
            [
                "government_order",
                "cabinet_decision",
                "legislation",
                "budget_spending",
                "appointment",
                "reversal",
                "other",
            ],
        )

    def test_kinds_and_default(self):
        """The kinds are contradiction and notable, and a new action is a contradiction."""
        self.assertEqual(Action.Kind.values, ["contradiction", "notable"])
        self.assertEqual(Action().kind, "contradiction")

    def test_notable_kind_is_refused_for_now(self):
        """Only contradicting actions can be recorded for now."""
        with self.assertRaises(ValidationError) as caught:
            Action(kind="notable").full_clean()
        self.assertIn("kind", caught.exception.message_dict)

    def test_empty_draft_is_valid(self):
        """A draft may be saved with nothing filled in, and with no contradicted statement."""
        Action().full_clean()

    def test_titles_are_trimmed(self):
        """Spaces around a title are removed during validation."""
        action = Action(title_en="  Scheme withdrawn ", title_ml=f" {WITHDRAWN_ML} ")
        action.full_clean()
        self.assertEqual((action.title_en, action.title_ml), ("Scheme withdrawn", WITHDRAWN_ML))

    def test_slug_is_made_from_the_english_title(self):
        """An empty slug is filled in from the English title; a Malayalam title alone gives none."""
        action = Action(title_en="Pension scheme withdrawn!")
        action.full_clean()
        self.assertEqual(action.slug, "pension-scheme-withdrawn")
        action = Action(title_ml=WITHDRAWN_ML)
        action.full_clean()
        self.assertEqual(action.slug, "")

    def test_date_is_shown_as_far_as_it_is_known(self):
        """The precision decides how much of the date of the action is shown."""
        action = Action(acted_on=date(2024, 7, 9), acted_on_precision="month")
        self.assertEqual(action.acted_on_display(), "July 2024")

    def test_draft_is_shown_by_its_title(self):
        """Without a number, the label is the title, in either language."""
        self.assertEqual(str(Action(title_ml=WITHDRAWN_ML)), WITHDRAWN_ML)
        self.assertEqual(str(Action()), "(no title yet)")

    def test_empty_rich_text_is_recognised(self):
        """An empty paragraph left by the editor counts as empty; text or an embed does not."""
        for value in ("", "<p></p>", "<p> </p>"):
            with self.subTest(value=value):
                self.assertTrue(rich_text_is_empty(value))
        self.assertFalse(rich_text_is_empty("<p>Order issued.</p>"))
        self.assertFalse(rich_text_is_empty('<embed embedtype="image" id="1"/>'))


class ActionPublicIdTests(TestCase):
    """Rule 1 for actions: their own sequence and letter."""

    def test_actions_count_separately_from_fact_sheets(self):
        """The first published fact sheet is C-1 and the first published action is A-1."""
        sheet = publish(FactSheet.objects.create(live=False, statement_en="Roads were repaired"))
        action = publish(make_action())
        self.assertEqual((sheet.display_id(), action.display_id()), ("C-1", "A-1"))
        self.assertEqual(str(action), "A-1 · Pension scheme withdrawn")

    def test_number_stays_when_published_again(self):
        """Publishing new changes keeps the number."""
        action = publish(make_action())
        action.title_en = "Pension scheme withdrawn in July"
        self.assertEqual(publish(action).public_id, 1)


class ContradictedStatementTests(TestCase):
    """Exactly one statement: a linked fact sheet or a stored one."""

    def setUp(self):
        """A speaker and a fact sheet to point at."""
        self.speaker = Speaker.objects.create(name_en="A minister")
        self.sheet = FactSheet.objects.create(live=False, statement_en="Pension arrears have been paid")

    def test_linked_fact_sheet_alone_is_valid(self):
        """An action may point to a fact sheet and store nothing."""
        Action(contradicted_fact_sheet=self.sheet).full_clean()

    def test_stored_statement_alone_is_valid(self):
        """An action may store the statement and point to no fact sheet."""
        Action(contradicted_speaker=self.speaker, contradicted_quote_original="Arrears are paid.").full_clean()

    def test_both_are_refused_even_in_a_draft(self):
        """A linked fact sheet together with any stored part of a statement is refused on every save."""
        for field, value in (
            ("contradicted_speaker", self.speaker),
            ("contradicted_quote_original", "Arrears are paid."),
            ("contradicted_quote_language", "ml"),
            ("contradicted_said_on", date(2026, 3, 5)),
        ):
            with self.subTest(field=field), self.assertRaises(ValidationError) as caught:
                Action(contradicted_fact_sheet=self.sheet, **{field: value}).full_clean()
            self.assertIn("not both", caught.exception.message_dict["contradicted_fact_sheet"][0])

    def test_date_precision_alone_does_not_count_as_stored(self):
        """The stored date's precision always has a value, so it is not a stored statement by itself."""
        Action(contradicted_fact_sheet=self.sheet, contradicted_said_on_precision="year").full_clean()

    def test_column_names_the_contradicted_statement(self):
        """The list column shows the linked sheet's ID, or that the statement is stored."""
        self.assertEqual(Action(contradicted_fact_sheet=self.sheet).contradicts_display(), "Unpublished fact sheet")
        publish(self.sheet)
        self.sheet.refresh_from_db()
        self.assertEqual(Action(contradicted_fact_sheet=self.sheet).contradicts_display(), "C-1")
        self.assertEqual(Action(contradicted_quote_original="Arrears are paid.").contradicts_display(), "Stored statement")
        self.assertEqual(Action().contradicts_display(), "")


class ActionPublishingErrorTests(TestCase):
    """Rule 4, as far as it can be tested without citations."""

    def test_empty_action_lists_everything_that_is_missing(self):
        """An empty draft names every field that publishing needs."""
        self.assertEqual(
            set(Action().publishing_errors()),
            {
                "slug",
                "title_en",
                "description_en",
                "acted_on",
                "action_type",
                "actor",
                "significance_en",
                "action_citations",
                "contradicted_fact_sheet",
            },
        )

    def test_part_of_a_stored_statement_asks_for_the_rest(self):
        """Once a stored statement is started, its own missing parts are named instead."""
        errors = Action(contradicted_quote_original="Arrears are paid.").publishing_errors()
        self.assertNotIn("contradicted_fact_sheet", errors)
        for name in ("contradicted_speaker", "contradicted_said_on", "contradicted_citations"):
            with self.subTest(name=name):
                self.assertIn(name, errors)
        # The owner's decision: the stored quote's language is optional.
        self.assertNotIn("contradicted_quote_language", errors)

    def test_linked_sheet_must_be_published_first(self):
        """An action linking to an unpublished fact sheet cannot be published yet."""
        sheet = FactSheet.objects.create(live=False)
        errors = Action(contradicted_fact_sheet=sheet).publishing_errors()
        self.assertEqual(errors["contradicted_fact_sheet"], "To publish, first publish the fact sheet this action contradicts.")
        publish(sheet)
        sheet.refresh_from_db()
        self.assertNotIn("contradicted_fact_sheet", Action(contradicted_fact_sheet=sheet).publishing_errors())


class ActionProtectionTests(TestCase):
    """Rule 2 for actions, and what actions protect."""

    def test_published_action_cannot_be_deleted_or_unpublished(self):
        """A published action stays: deletion and unpublishing are refused."""
        action = publish(make_action())
        with self.assertRaises(ProtectedError), transaction.atomic():
            action.delete()
        with self.assertRaises(PermissionDenied):
            action.unpublish()
        self.assertTrue(Action.objects.get(pk=action.pk).live)

    def test_draft_action_can_be_deleted(self):
        """A never-published action may be deleted."""
        make_action().delete()
        self.assertFalse(Action.objects.exists())

    def test_expiry_date_is_refused(self):
        """An action cannot be scheduled to go offline."""
        with self.assertRaises(ValidationError) as caught:
            Action(expire_at=timezone.now() + timedelta(days=1)).full_clean()
        self.assertIn("expire_at", caught.exception.message_dict)

    def test_speakers_used_by_an_action_cannot_be_deleted(self):
        """Who acted, and who made a stored statement, are both protected."""
        actor, quoted = Speaker.objects.create(name_en="Revenue Department"), Speaker.objects.create(name_en="A minister")
        make_action(actor=actor, contradicted_speaker=quoted)
        for speaker in (actor, quoted):
            with self.subTest(speaker=str(speaker)), self.assertRaises(ProtectedError), transaction.atomic():
                speaker.delete()

    def test_fact_sheet_linked_by_an_action_cannot_be_deleted(self):
        """Even a draft fact sheet is protected once an action points to it."""
        sheet = FactSheet.objects.create(live=False)
        make_action(contradicted_fact_sheet=sheet)
        with self.assertRaises(ProtectedError), transaction.atomic():
            sheet.delete()

    def test_topic_of_an_action_cannot_be_deleted(self):
        """A topic that an action uses is protected, as for fact sheets."""
        topic = Topic.objects.create(name_en="Pensions")
        action = make_action()
        action.topics.set([topic])
        action.save()
        with self.assertRaises(ProtectedError), transaction.atomic():
            topic.delete()

    def test_corrections_belong_to_the_action(self):
        """An action keeps its own corrections log."""
        action = make_action()
        action.corrections.add(ActionCorrection(kind="update", note_en="Order date corrected."))
        action = publish(action)
        self.assertEqual([c.note_en for c in action.corrections.all()], ["Order date corrected."])
