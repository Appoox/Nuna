"""
Tests for actions with their citations, and for their admin screens.

They live in the "evidence" tests because an action's citations are models
of this app (see test_fact_sheet_admin.py for the same reason).
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from wagtail.test.utils.form_data import inline_formset, nested_form_data, rich_text

from entries.models import Action, FactSheet, Speaker
from evidence.models import ActionCitation, ContradictedCitation

from .test_citations import make_complete_draft
from .test_fact_sheet_admin import citation_row
from .test_fact_sheet_admin import form_data as fact_sheet_form_data
from .test_sources import TemporaryMediaMixin, make_source

# The admin's addresses for actions, by name.
LIST_URL_NAME = "wagtailsnippets_entries_action:list"
ADD_URL_NAME = "wagtailsnippets_entries_action:add"
EDIT_URL_NAME = "wagtailsnippets_entries_action:edit"
DELETE_URL_NAME = "wagtailsnippets_entries_action:delete"
UNPUBLISH_URL_NAME = "wagtailsnippets_entries_action:unpublish"

# A stored statement's quote: "Pension arrears have been paid in full".
QUOTE_ML = "പെൻഷൻ കുടിശ്ശിക മുഴുവനായി നൽകി"


def published_fact_sheet(**fields):
    """Create a complete fact sheet, publish it, and return it as stored."""
    sheet = make_complete_draft(**fields)
    sheet.save_revision().publish()
    return FactSheet.objects.get(pk=sheet.pk)


def make_complete_action(contradicted_fact_sheet=None, **fields):
    """
    Create and return a saved draft action with everything publishing needs.

    It has one action citation. With `contradicted_fact_sheet` it links to
    that sheet; without, it stores the statement, with one citation for it.
    """
    values = {
        "title_en": "Pension scheme withdrawn",
        "action_type": Action.ActionType.GOVERNMENT_ORDER,
        "actor": Speaker.objects.create(name_en="Finance Department", kind="body"),
        "acted_on": date(2026, 7, 9),
        "description_en": "<p>The order withdrew the arrears scheme.</p>",
        "significance_en": "<p>It shows the arrears were not paid.</p>",
        "slug": "pension-scheme-withdrawn",
        "contradicted_fact_sheet": contradicted_fact_sheet,
    }
    if contradicted_fact_sheet is None:
        values.update(
            contradicted_speaker=Speaker.objects.create(name_en="A minister"),
            contradicted_said_on=date(2026, 3, 5),
            contradicted_quote_original=QUOTE_ML,
        )
    values.update(fields)
    action = Action.objects.create(live=False, **values)
    ActionCitation.objects.create(action=action, source=make_source(title="Government order"))
    if contradicted_fact_sheet is None:
        ContradictedCitation.objects.create(action=action, source=make_source(title="Assembly record"))
    return Action.objects.get(pk=action.pk)


class ActionPublishingRuleTests(TestCase):
    """Rule 4: what an action needs before it can be published."""

    def test_complete_action_with_a_linked_sheet_may_be_published(self):
        """An action linking to a published fact sheet, with an action citation, has no publishing errors."""
        self.assertEqual(make_complete_action(published_fact_sheet()).publishing_errors(), {})

    def test_complete_action_with_a_stored_statement_may_be_published(self):
        """A stored statement with speaker, date, quote and a citation is enough; its language is optional."""
        action = make_complete_action()
        self.assertEqual(action.contradicted_quote_language, "")
        self.assertEqual(action.publishing_errors(), {})

    def test_action_citation_is_needed(self):
        """Without a citation for the action itself, it cannot be published."""
        action = make_complete_action()
        action.action_citations.all().delete()
        self.assertEqual(list(action.publishing_errors()), ["action_citations"])

    def test_stored_statement_needs_a_citation(self):
        """A stored statement without a citation for it cannot be published."""
        action = make_complete_action()
        action.contradicted_citations.all().delete()
        self.assertEqual(list(action.publishing_errors()), ["contradicted_citations"])

    def test_description_and_significance_in_malayalam_only_are_enough(self):
        """Either language is enough for the title, the description and why it matters."""
        action = make_complete_action(
            title_en="",
            title_ml="പെൻഷൻ പദ്ധതി പിൻവലിച്ചു",
            description_en="",
            description_ml="<p>ഉത്തരവ് പദ്ധതി പിൻവലിച്ചു.</p>",
            significance_en="<p></p>",
            significance_ml="<p>കുടിശ്ശിക നൽകിയില്ല.</p>",
        )
        self.assertEqual(action.publishing_errors(), {})

    def test_stored_citation_next_to_a_linked_sheet_is_refused_on_every_save(self):
        """A linked fact sheet with a citation for a stored statement cannot even be saved."""
        action = make_complete_action(published_fact_sheet())
        ContradictedCitation.objects.create(action=action, source=make_source(title="Assembly record"))
        self.assertIn("contradicted_citations", action.saving_errors())
        self.assertEqual(make_complete_action().saving_errors(), {})


def form_data(action_citations=(), contradicted_citations=(), corrections=(), initial=None, **fields):
    """
    Return what the browser posts from the action form.

    Works like form_data in test_fact_sheet_admin.py: `fields` override the
    action's own fields, the three lists hold one dictionary per inline row,
    and `initial` gives how many rows of each section already exist.
    """
    initial = initial or {}
    # Topics are added after nested_form_data, which would number a list.
    topics = fields.pop("topics", [])
    data = {
        "title_en": "",
        "title_ml": "",
        "action_type": "",
        "actor": "",
        "acted_on": "",
        "acted_on_precision": "day",
        # The rich text editor posts its own format, made by rich_text().
        "description_en": rich_text(""),
        "description_ml": rich_text(""),
        "significance_en": rich_text(""),
        "significance_ml": rich_text(""),
        "contradicted_fact_sheet": "",
        "contradicted_speaker": "",
        "contradicted_speaker_title_en": "",
        "contradicted_speaker_title_ml": "",
        "contradicted_said_on": "",
        "contradicted_said_on_precision": "day",
        "contradicted_quote_original": "",
        "contradicted_quote_language": "",
        "contradicted_quote_translation": "",
        "slug": "",
        "retracted_on": "",
        "retraction_reason_en": "",
        "retraction_reason_ml": "",
        "cover_image": "",
        "cover_alt_en": "",
        "cover_alt_ml": "",
        "cover_caption_en": "",
        "cover_caption_ml": "",
        "cover_credit": "",
        "cover_origin_url": "",
        "go_live_at": "",
    }
    data.update(fields)
    data["action_citations"] = inline_formset(list(action_citations), initial=initial.get("action_citations", 0))
    data["contradicted_citations"] = inline_formset(
        list(contradicted_citations), initial=initial.get("contradicted_citations", 0)
    )
    data["corrections"] = inline_formset(list(corrections), initial=initial.get("corrections", 0))
    data = nested_form_data(data)
    data["topics"] = topics
    return data


class ActionAdminTests(TemporaryMediaMixin, TestCase):
    """Adding, publishing and protecting actions in the admin."""

    def setUp(self):
        """Log in as a superuser, and make a speaker, two sources and a published fact sheet."""
        user = get_user_model().objects.create_superuser(
            username="editor", email="editor@example.com", password="not-a-real-password"
        )
        self.client.force_login(user)
        self.department = Speaker.objects.create(name_en="Finance Department", kind="body")
        self.order = make_source(kind="official_document", title="Government order")
        self.assembly = make_source(kind="official_document", title="Assembly record")
        self.sheet = published_fact_sheet(statement_en="Pension arrears have been paid in full")

    def complete_fields(self, **fields):
        """The fields of an action that may be published, linked to the published fact sheet."""
        values = {
            "title_en": "Pension scheme withdrawn",
            "action_type": "government_order",
            "actor": self.department.pk,
            "acted_on": "2026-07-09",
            "description_en": rich_text("<p>The order withdrew the arrears scheme.</p>"),
            "significance_en": rich_text("<p>It shows the arrears were not paid.</p>"),
            "contradicted_fact_sheet": self.sheet.pk,
            "action_citations": [citation_row(self.order, page="2")],
        }
        values.update(fields)
        return values

    def stored_statement_fields(self, **fields):
        """Complete fields with the statement stored in the action instead of a linked sheet."""
        values = self.complete_fields(
            contradicted_fact_sheet="",
            contradicted_speaker=Speaker.objects.create(name_en="A minister").pk,
            contradicted_said_on="2026-03-05",
            contradicted_quote_original=QUOTE_ML,
            contradicted_citations=[citation_row(self.assembly, page="14")],
        )
        values.update(fields)
        return values

    def post_add(self, publish=False, **fields):
        """Post the add form, pressing Publish or saving a draft. Returns the response."""
        data = form_data(**fields)
        if publish:
            data["action-publish"] = "action-publish"
        return self.client.post(reverse(ADD_URL_NAME), data)

    # --- The screens ---------------------------------------------------------

    def test_list_screen_loads_and_is_in_the_main_menu(self):
        """The list of actions opens, and the main menu links to it."""
        self.assertEqual(self.client.get(reverse(LIST_URL_NAME)).status_code, 200)
        self.assertContains(self.client.get(reverse("wagtailadmin_home")), reverse(LIST_URL_NAME))

    def test_add_form_has_both_ways_to_give_the_statement(self):
        """The add screen offers the fact sheet chooser and the folded stored-statement section."""
        response = self.client.get(reverse(ADD_URL_NAME))
        self.assertEqual(response.status_code, 200)
        for text in (
            "Evidence of the action",
            "The statement it contradicts: a fact sheet",
            "Or: the statement, stored here",
            'name="action_citations-TOTAL_FORMS"',
            'name="contradicted_citations-TOTAL_FORMS"',
            'name="corrections-TOTAL_FORMS"',
            'name="contradicted_fact_sheet"',
            'name="contradicted_quote_original"',
            "Contradiction",
            'name="go_live_at"',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        # The kind is shown but cannot be changed, and there is no expiry.
        self.assertNotContains(response, 'name="kind"')
        self.assertNotContains(response, 'name="expire_at"')

    # --- Drafts and publishing -------------------------------------------------

    def test_empty_draft_can_be_saved(self):
        """Saving a draft with nothing filled in, and no statement chosen, creates a draft."""
        response = self.post_add()
        action = Action.objects.get()
        self.assertRedirects(response, reverse(EDIT_URL_NAME, args=[action.pk]))
        self.assertEqual((action.live, action.public_id, action.kind), (False, None, "contradiction"))

    def test_incomplete_action_is_not_published(self):
        """Pressing Publish on an empty form names what is missing and saves nothing."""
        response = self.post_add(publish=True)
        self.assertEqual(Action.objects.count(), 0)
        for text in (
            "This action cannot be published yet.",
            "To publish, enter the title in English, in Malayalam, or in both.",
            "To publish, choose who acted.",
            "To publish, say why it matters, in English, in Malayalam, or in both.",
            "To publish, add at least one citation for the action.",
            "To publish, choose the fact sheet of the statement this action contradicts",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_action_linked_to_a_fact_sheet_is_published_as_a_1(self):
        """A complete action linking to a published sheet goes live as A-1, with a generated slug."""
        response = self.post_add(publish=True, **self.complete_fields())
        self.assertRedirects(response, reverse(LIST_URL_NAME))
        action = Action.objects.get()
        self.assertTrue(action.live)
        self.assertEqual(action.display_id(), "A-1")
        self.assertEqual(action.slug, "pension-scheme-withdrawn")
        self.assertEqual(action.contradicted_fact_sheet, self.sheet)
        self.assertEqual([c.source for c in action.action_citations.all()], [self.order])

    def test_action_with_a_stored_statement_is_published(self):
        """A complete stored statement, without its quote's language, can be published."""
        self.post_add(publish=True, **self.stored_statement_fields())
        action = Action.objects.get()
        self.assertTrue(action.live)
        self.assertEqual([c.source for c in action.contradicted_citations.all()], [self.assembly])

    def test_action_linked_to_an_unpublished_sheet_waits(self):
        """Linking to an unpublished sheet saves as a draft, but Publish is refused."""
        draft_sheet = make_complete_draft(statement_en="Roads were repaired")
        fields = self.complete_fields(contradicted_fact_sheet=draft_sheet.pk)
        response = self.post_add(publish=True, **fields)
        self.assertContains(response, "To publish, first publish the fact sheet this action contradicts.")
        self.assertEqual(Action.objects.count(), 0)
        self.post_add(**fields)
        self.assertFalse(Action.objects.get().live)

    def test_both_ways_at_once_are_refused_even_for_a_draft(self):
        """A linked sheet with a stored quote, or with a stored statement's citation, cannot be saved."""
        for extra in (
            {"contradicted_quote_original": QUOTE_ML},
            {"contradicted_citations": [citation_row(self.assembly)]},
        ):
            with self.subTest(extra=list(extra)):
                response = self.post_add(**self.complete_fields(**extra))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "not both")
                self.assertEqual(Action.objects.count(), 0)

    def test_list_shows_the_id_and_the_contradicted_sheet(self):
        """The list shows the action's ID and title, and the ID of the sheet it contradicts."""
        self.post_add(publish=True, **self.complete_fields())
        response = self.client.get(reverse(LIST_URL_NAME))
        self.assertContains(response, "A-1 · Pension scheme withdrawn")
        self.assertContains(response, "C-1")
        self.assertContains(response, "Government order")

    # --- Rule 2 --------------------------------------------------------------------

    def test_published_action_is_never_unpublished_or_deleted(self):
        """No Unpublish button; the unpublish and delete screens refuse; the action stays live."""
        self.post_add(publish=True, **self.complete_fields())
        action = Action.objects.get()
        response = self.client.get(reverse(EDIT_URL_NAME, args=[action.pk]))
        self.assertNotContains(response, reverse(UNPUBLISH_URL_NAME, args=[action.pk]))
        response = self.client.post(reverse(UNPUBLISH_URL_NAME, args=[action.pk]), follow=True)
        self.assertContains(response, "cannot be unpublished")
        response = self.client.post(reverse(DELETE_URL_NAME, args=[action.pk]), follow=True)
        self.assertContains(response, "Published entries are never deleted")
        self.assertTrue(Action.objects.get().live)

    def test_fact_sheet_linked_by_an_action_cannot_be_deleted(self):
        """Wagtail refuses to delete a draft fact sheet that an action points to."""
        draft_sheet = make_complete_draft(statement_en="Roads were repaired")
        # Wagtail records who uses what once the save is committed; tests
        # never commit, so this runs that step by hand.
        with self.captureOnCommitCallbacks(execute=True):
            self.post_add(**self.complete_fields(contradicted_fact_sheet=draft_sheet.pk))
        url = reverse("wagtailsnippets_entries_factsheet:delete", args=[draft_sheet.pk])
        self.assertContains(self.client.get(url), "prevent it from being deleted")
        self.client.post(url)
        self.assertTrue(FactSheet.objects.filter(pk=draft_sheet.pk).exists())

    # --- Preview ---------------------------------------------------------------

    def test_preview_shows_the_action_and_its_stored_statement(self):
        """The preview of an unsaved action shows its text, its evidence and the stored statement."""
        preview_url = reverse("wagtailsnippets_entries_action:preview_on_add")
        fields = self.stored_statement_fields(title_ml="പെൻഷൻ പദ്ധതി പിൻവലിച്ചു")
        response = self.client.post(preview_url, form_data(**fields))
        self.assertEqual(response.json(), {"is_valid": True, "is_available": True})
        # The preview's "Plain record" view; the public page is tested in the website app.
        response = self.client.get(preview_url, {"mode": "plain"})
        for text in (
            "Draft: no ID yet",
            "Pension scheme withdrawn",
            '<h1 lang="ml">പെൻഷൻ പദ്ധതി പിൻവലിച്ചു</h1>',
            "Government order",
            "The order withdrew the arrears scheme.",
            "It shows the arrears were not paid.",
            "Stored in this action (no fact sheet).",
            QUOTE_ML,
            "Assembly record",
            "Where to look: page 14",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_fact_sheet_preview_lists_the_actions_that_contradict_it(self):
        """Once an action links to a sheet, the sheet's preview names the action."""
        make_complete_action(self.sheet, title_en="Pension scheme withdrawn")
        preview_url = reverse("wagtailsnippets_entries_factsheet:preview_on_edit", args=[self.sheet.pk])
        statement = self.sheet.statement_citations.get()
        truth = self.sheet.truth_citations.get()
        data = fact_sheet_form_data(
            initial={"statement_citations": 1, "truth_citations": 1},
            statement_en=self.sheet.statement_en,
            rating="false",
            speaker=self.sheet.speaker_id,
            said_on="2026-03-05",
            quote_original=self.sheet.quote_original,
            quote_language="ml",
            slug=self.sheet.slug,
            statement_citations=[citation_row(statement.source, id=statement.pk)],
            truth_citations=[citation_row(truth.source, id=truth.pk)],
        )
        self.client.post(preview_url, data)
        # The preview's "Plain record" view.
        response = self.client.get(preview_url, {"mode": "plain"})
        self.assertContains(response, "Actions that contradict this statement")
        self.assertContains(response, "Pension scheme withdrawn")
