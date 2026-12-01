"""
Tests for the fact sheet screens in the Wagtail admin, used as a superuser.

They live in the "evidence" tests because a fact sheet's form includes its
citations, which are models of this app.
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from wagtail.test.utils.form_data import inline_formset, nested_form_data, rich_text

from entries.models import FactSheet, PublicIdSettings, Speaker, Topic
from evidence.models import Capture, StatementCitation

from .test_citations import make_complete_draft
from .test_sources import WAYBACK_URL, TemporaryMediaMixin, make_source, upload

# The admin's addresses for fact sheets, by name.
LIST_URL_NAME = "wagtailsnippets_entries_factsheet:list"
ADD_URL_NAME = "wagtailsnippets_entries_factsheet:add"
EDIT_URL_NAME = "wagtailsnippets_entries_factsheet:edit"
DELETE_URL_NAME = "wagtailsnippets_entries_factsheet:delete"
UNPUBLISH_URL_NAME = "wagtailsnippets_entries_factsheet:unpublish"
COPY_URL_NAME = "wagtailsnippets_entries_factsheet:copy"

# The quote used in the forms: "Pension arrears have been paid in full".
QUOTE_ML = "പെൻഷൻ കുടിശ്ശിക മുഴുവനായി നൽകി"


def citation_row(source, **fields):
    """One citation as its row of the form posts it."""
    row = {
        "source": source.pk,
        "page": "",
        "start_seconds": "",
        "end_seconds": "",
        "locator_note": "",
        "excerpt_original": "",
        "excerpt_translation": "",
    }
    row.update(fields)
    return row


def form_data(statement_citations=(), truth_citations=(), corrections=(), chart_parts=(), initial=None, **fields):
    """
    Return what the browser posts from the fact sheet form.

    `fields` override the fact sheet's own fields; everything else is empty.
    The four lists hold one dictionary per inline row. `initial` gives, per
    inline section, how many of its rows already exist (for the edit form).
    """
    initial = initial or {}
    # The chosen topics are a list of values under one name. nested_form_data
    # would turn a list into numbered fields, so they are added after it.
    topics = fields.pop("topics", [])
    data = {
        "statement_en": "",
        "statement_ml": "",
        "rating": "",
        "speaker": "",
        "speaker_title_en": "",
        "speaker_title_ml": "",
        "said_on": "",
        "said_on_precision": "day",
        "quote_original": "",
        "quote_language": "",
        "quote_translation": "",
        "verdict_en": "",
        "verdict_ml": "",
        # The rich text editor posts its own format, made by rich_text().
        "truth_en": rich_text(""),
        "truth_ml": rich_text(""),
        "truth_as_of": "",
        # The optional chart (see entries.models.charts).
        "chart_title_en": "",
        "chart_title_ml": "",
        "chart_note_en": "",
        "chart_note_ml": "",
        "repeat_of": "",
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
    data["statement_citations"] = inline_formset(
        list(statement_citations), initial=initial.get("statement_citations", 0)
    )
    data["truth_citations"] = inline_formset(list(truth_citations), initial=initial.get("truth_citations", 0))
    data["corrections"] = inline_formset(list(corrections), initial=initial.get("corrections", 0))
    data["chart_parts"] = inline_formset(list(chart_parts), initial=initial.get("chart_parts", 0))
    data = nested_form_data(data)
    data["topics"] = topics
    return data


class FactSheetAdminTests(TemporaryMediaMixin, TestCase):
    """Adding, publishing, editing and protecting fact sheets in the admin."""

    def setUp(self):
        """Log in as a superuser, and make a speaker and two sources to choose from."""
        user = get_user_model().objects.create_superuser(
            username="editor", email="editor@example.com", password="not-a-real-password"
        )
        self.client.force_login(user)
        self.speaker = Speaker.objects.create(name_en="A minister")
        self.press_meet = make_source(kind="video", title="Press meet recording")
        self.treasury = make_source(kind="official_document", title="Treasury figures")

    def complete_fields(self, **fields):
        """The fields of a fact sheet that may be published, with one citation of each kind."""
        values = {
            "statement_en": "Pension arrears have been paid in full",
            "rating": "false",
            "speaker": self.speaker.pk,
            "said_on": "2026-03-05",
            "quote_original": QUOTE_ML,
            "quote_language": "ml",
            "truth_en": rich_text("<p>The treasury figures show arrears still owed.</p>"),
            "statement_citations": [citation_row(self.press_meet, start_seconds="75", end_seconds="90")],
            "truth_citations": [citation_row(self.treasury, page="4")],
        }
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
        """The list of fact sheets opens, and the main menu links to it."""
        self.assertEqual(self.client.get(reverse(LIST_URL_NAME)).status_code, 200)
        self.assertContains(self.client.get(reverse("wagtailadmin_home")), reverse(LIST_URL_NAME))

    def test_add_form_has_every_section(self):
        """The add screen offers the statement, the evidence, the chart, the corrections, the retraction and the cover."""
        response = self.client.get(reverse(ADD_URL_NAME))
        self.assertEqual(response.status_code, 200)
        for text in (
            "Who said it, when, and the exact words",
            "Where the statement was made",
            "What is true",
            "Evidence for what is true",
            "Chart: what the record shows",
            'name="chart_parts-TOTAL_FORMS"',
            "Corrections",
            "Retraction",
            "Cover",
            'name="statement_citations-TOTAL_FORMS"',
            'name="truth_citations-TOTAL_FORMS"',
            'name="corrections-TOTAL_FORMS"',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_form_can_schedule_a_publish_but_not_an_expiry(self):
        """The form has a go-live time, and no expiry time (rule 2)."""
        response = self.client.get(reverse(ADD_URL_NAME))
        self.assertContains(response, 'name="go_live_at"')
        self.assertNotContains(response, 'name="expire_at"')

    # --- Drafts and publishing -------------------------------------------------

    def test_empty_draft_can_be_saved(self):
        """Saving a draft with nothing filled in creates a draft with no public number."""
        response = self.post_add()
        sheet = FactSheet.objects.get()
        self.assertRedirects(response, reverse(EDIT_URL_NAME, args=[sheet.pk]))
        self.assertFalse(sheet.live)
        self.assertIsNone(sheet.public_id)

    def test_incomplete_sheet_is_not_published(self):
        """Pressing Publish on an empty form names what is missing and saves nothing."""
        response = self.post_add(publish=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(FactSheet.objects.count(), 0)
        for text in (
            "This fact sheet cannot be published yet.",
            "To publish, choose a rating.",
            "To publish, choose the speaker.",
            "To publish, enter the exact quote.",
            "To publish, add at least one citation for where the statement was made.",
            "To publish, add at least one citation for what is true, or rate the statement Unsupported.",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_complete_sheet_is_published_with_the_first_number(self):
        """Publishing a complete sheet makes it live as C-1, with its citations and generated slug."""
        response = self.post_add(publish=True, **self.complete_fields())
        self.assertRedirects(response, reverse(LIST_URL_NAME))
        sheet = FactSheet.objects.get()
        self.assertTrue(sheet.live)
        self.assertEqual(sheet.display_id(), "C-1")
        self.assertEqual(sheet.slug, "pension-arrears-have-been-paid-in-full")
        self.assertEqual([c.source for c in sheet.statement_citations.all()], [self.press_meet])
        self.assertEqual(sheet.statement_citations.get().locator_display(), "1:15–1:30")
        self.assertEqual([c.page for c in sheet.truth_citations.all()], [4])

    def test_unsupported_sheet_is_published_without_a_truth_citation(self):
        """With the rating Unsupported, a statement citation is enough."""
        self.post_add(publish=True, **self.complete_fields(rating="unsupported", truth_citations=[]))
        self.assertTrue(FactSheet.objects.get().live)

    def test_malayalam_only_sheet_needs_a_typed_slug(self):
        """Without an English summary no slug is generated, so Publish asks for one."""
        fields = self.complete_fields(statement_en="", statement_ml=QUOTE_ML)
        response = self.post_add(publish=True, **fields)
        self.assertContains(response, "To publish, enter a slug")
        self.assertEqual(FactSheet.objects.count(), 0)
        self.post_add(publish=True, slug="pension-arrears", **fields)
        self.assertEqual(FactSheet.objects.get().slug, "pension-arrears")

    def test_repeat_of_an_unpublished_sheet_is_saved_but_not_published(self):
        """A repeat may be a draft before its first sheet is published, but cannot be published yet."""
        first = make_complete_draft()
        response = self.post_add(publish=True, **self.complete_fields(repeat_of=first.pk))
        self.assertContains(response, "To publish a repeat, first publish the fact sheet it repeats.")
        self.post_add(**self.complete_fields(repeat_of=first.pk))
        self.assertEqual(FactSheet.objects.get(repeat_of=first).live, False)

    def test_editing_and_publishing_again_keeps_the_number(self):
        """A published sheet edited and published again is still C-1."""
        self.post_add(publish=True, **self.complete_fields())
        sheet = FactSheet.objects.get()
        statement_row = citation_row(self.press_meet, id=sheet.statement_citations.get().pk)
        truth_row = citation_row(self.treasury, id=sheet.truth_citations.get().pk)
        data = form_data(
            initial={"statement_citations": 1, "truth_citations": 1},
            **self.complete_fields(
                verdict_en="The arrears were not paid.",
                slug=sheet.slug,
                statement_citations=[statement_row],
                truth_citations=[truth_row],
            ),
        )
        data["action-publish"] = "action-publish"
        response = self.client.post(reverse(EDIT_URL_NAME, args=[sheet.pk]), data)
        self.assertRedirects(response, reverse(LIST_URL_NAME))
        sheet = FactSheet.objects.get()
        self.assertEqual((sheet.public_id, sheet.verdict_en), (1, "The arrears were not paid."))

    def test_sheet_is_saved_with_topics_and_a_correction(self):
        """Topics and a correction are saved with the sheet."""
        health = Topic.objects.create(name_en="Health")
        self.post_add(
            topics=[health.pk],
            corrections=[{"corrected_on": "2026-11-18", "kind": "correction", "note_en": "Date fixed.", "note_ml": ""}],
            **self.complete_fields(),
        )
        sheet = FactSheet.objects.get()
        self.assertEqual(list(sheet.topics.all()), [health])
        self.assertEqual([c.note_en for c in sheet.corrections.all()], ["Date fixed."])

    def test_sheet_is_saved_with_a_chart(self):
        """The chart's title and parts are saved with the sheet, in their order."""
        self.post_add(
            chart_title_en="14 district hospitals",
            chart_parts=[
                {"count": "6", "label_en": "with a working scanner", "label_ml": "", "style": "solid"},
                {"count": "8", "label_en": "with none", "label_ml": "", "style": "outline"},
            ],
            **self.complete_fields(),
        )
        sheet = FactSheet.objects.get()
        self.assertEqual(sheet.chart_title_en, "14 district hospitals")
        self.assertEqual([(part.count, part.style) for part in sheet.chart_parts.all()], [(6, "solid"), (8, "outline")])

    def test_chart_with_too_many_squares_is_not_saved(self):
        """A chart of more than 100 squares stops even a draft from being saved."""
        response = self.post_add(
            chart_parts=[{"count": "101", "label_en": "too many", "label_ml": "", "style": "solid"}],
            **self.complete_fields(),
        )
        self.assertContains(response, "The chart has 101 squares in all.")
        self.assertFalse(FactSheet.objects.exists())

    def test_chart_part_without_a_label_is_refused(self):
        """A part needs a label in at least one language."""
        response = self.post_add(
            chart_parts=[{"count": "3", "label_en": "", "label_ml": "", "style": "solid"}],
            **self.complete_fields(),
        )
        self.assertContains(response, "Enter the label in English, in Malayalam, or in both.")
        self.assertFalse(FactSheet.objects.exists())

    def test_copy_of_a_published_sheet_is_a_new_draft(self):
        """The copy screen opens, and saving it gives a draft without a number."""
        self.post_add(publish=True, **self.complete_fields())
        original = FactSheet.objects.get()
        self.assertEqual(self.client.get(reverse(COPY_URL_NAME, args=[original.pk])).status_code, 200)
        # The copy form posts to the add screen.
        self.post_add(**self.complete_fields(statement_en="Repeated: pension arrears paid"))
        copy = FactSheet.objects.exclude(pk=original.pk).get()
        self.assertEqual((copy.live, copy.public_id), (False, None))

    # --- Rule 2: never unpublished, never deleted ---------------------------

    def test_edit_screen_of_a_live_sheet_has_no_unpublish_button(self):
        """The save menu of a published sheet offers no Unpublish."""
        self.post_add(publish=True, **self.complete_fields())
        sheet = FactSheet.objects.get()
        response = self.client.get(reverse(EDIT_URL_NAME, args=[sheet.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, reverse(UNPUBLISH_URL_NAME, args=[sheet.pk]))

    def test_unpublish_screen_refuses(self):
        """Going to the unpublish address leaves the sheet live and explains why."""
        self.post_add(publish=True, **self.complete_fields())
        sheet = FactSheet.objects.get()
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                response = method(reverse(UNPUBLISH_URL_NAME, args=[sheet.pk]), follow=True)
                self.assertContains(response, "cannot be unpublished")
                self.assertTrue(FactSheet.objects.get().live)

    def test_published_sheet_cannot_be_deleted(self):
        """The delete screen of a published sheet refuses, and the sheet stays."""
        self.post_add(publish=True, **self.complete_fields())
        sheet = FactSheet.objects.get()
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                response = method(reverse(DELETE_URL_NAME, args=[sheet.pk]), follow=True)
                self.assertContains(response, "Published entries are never deleted")
                self.assertTrue(FactSheet.objects.filter(pk=sheet.pk).exists())

    def test_published_sheet_cannot_be_deleted_from_the_list(self):
        """Choosing a published sheet in the list and deleting it is refused too."""
        self.post_add(publish=True, **self.complete_fields())
        sheet = FactSheet.objects.get()
        url = reverse("wagtail_bulk_action", args=["entries", "factsheet", "delete"]) + f"?id={sheet.pk}"
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Published entries are never deleted")
        self.assertTrue(FactSheet.objects.filter(pk=sheet.pk).exists())

    def test_unpublished_draft_can_be_deleted(self):
        """A draft that was never published is deleted from its delete screen."""
        self.post_add()
        sheet = FactSheet.objects.get()
        response = self.client.post(reverse(DELETE_URL_NAME, args=[sheet.pk]))
        self.assertRedirects(response, reverse(LIST_URL_NAME))
        self.assertFalse(FactSheet.objects.exists())

    def test_used_topic_cannot_be_deleted(self):
        """The delete screen of a topic that a fact sheet uses refuses."""
        health = Topic.objects.create(name_en="Health")
        self.post_add(topics=[health.pk])
        response = self.client.post(reverse("wagtailsnippets_entries_topic:delete", args=[health.pk]), follow=True)
        self.assertContains(response, "Topics that entries use cannot be deleted")
        self.assertTrue(Topic.objects.filter(pk=health.pk).exists())

    def test_used_speaker_and_source_cannot_be_deleted(self):
        """Wagtail refuses to delete a speaker or a source that a fact sheet uses."""
        # Wagtail records who uses what once the save is committed to the
        # database. Tests never commit, so this runs that step by hand.
        with self.captureOnCommitCallbacks(execute=True):
            self.post_add(**self.complete_fields())
        for url_name, item in (
            ("wagtailsnippets_entries_speaker:delete", self.speaker),
            ("wagtailsnippets_evidence_source:delete", self.press_meet),
        ):
            with self.subTest(url_name=url_name):
                # The delete screen explains why, without a delete button...
                response = self.client.get(reverse(url_name, args=[item.pk]))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "prevent it from being deleted")
                self.assertNotContains(response, 'type="submit"')
                # ...and a deletion sent anyway is refused: Wagtail answers
                # with its "no permission" message and deletes nothing.
                response = self.client.post(reverse(url_name, args=[item.pk]), follow=True)
                self.assertContains(response, "Sorry, you do not have permission")
                self.assertTrue(type(item).objects.filter(pk=item.pk).exists())

    def test_retracted_sheet_is_republished_and_stays_live(self):
        """Retracting through the form, then publishing, keeps the sheet public with its notice."""
        self.post_add(publish=True, **self.complete_fields())
        sheet = FactSheet.objects.get()
        data = form_data(
            initial={"statement_citations": 1, "truth_citations": 1},
            **self.complete_fields(
                slug=sheet.slug,
                retracted_on="2026-11-18",
                retraction_reason_en="The quote was misattributed.",
                statement_citations=[citation_row(self.press_meet, id=sheet.statement_citations.get().pk)],
                truth_citations=[citation_row(self.treasury, id=sheet.truth_citations.get().pk)],
            ),
        )
        data["action-publish"] = "action-publish"
        self.client.post(reverse(EDIT_URL_NAME, args=[sheet.pk]), data)
        sheet = FactSheet.objects.get()
        self.assertTrue(sheet.live)
        self.assertEqual(sheet.retracted_on, date(2026, 11, 18))
        response = self.client.get(reverse(LIST_URL_NAME))
        self.assertContains(response, "Retracted")

    # --- Preview ---------------------------------------------------------------

    def test_preview_shows_the_sheet_with_its_evidence(self):
        """The preview of an unsaved sheet shows both languages, the quote, the citations and saved copies."""
        Capture.objects.create(source=self.treasury, method="stored_file", file=upload("figures.pdf"))
        Capture.objects.create(source=self.press_meet, method="wayback", url=WAYBACK_URL)
        preview_url = reverse("wagtailsnippets_entries_factsheet:preview_on_add")
        fields = self.complete_fields(statement_ml="പെൻഷൻ കുടിശ്ശിക")
        response = self.client.post(preview_url, form_data(**fields))
        self.assertEqual(response.json(), {"is_valid": True, "is_available": True})
        # The preview's "Plain record" view; the public page is tested in the website app.
        response = self.client.get(preview_url, {"mode": "plain"})
        self.assertEqual(response.status_code, 200)
        for text in (
            "Draft: no ID yet",
            "Pension arrears have been paid in full",
            '<h1 lang="ml">പെൻഷൻ കുടിശ്ശിക</h1>',
            QUOTE_ML,
            "Press meet recording",
            "Where to look: 1:15–1:30",
            "Treasury figures",
            "Where to look: page 4",
            WAYBACK_URL,
            Capture.objects.get(method="stored_file").sha256,
            "The treasury figures show arrears still owed.",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_preview_of_a_published_sheet_shows_its_id_and_repeats(self):
        """The preview of a saved sheet shows its ID and the sheets that repeat it."""
        first = make_complete_draft(statement_en="First time it was said")
        first.save_revision().publish()
        first = FactSheet.objects.get(pk=first.pk)
        make_complete_draft(statement_en="Said again", repeat_of=first)
        preview_url = reverse("wagtailsnippets_entries_factsheet:preview_on_edit", args=[first.pk])
        data = form_data(
            initial={"statement_citations": 1, "truth_citations": 1},
            **self.complete_fields(
                statement_en="First time it was said",
                slug=first.slug,
                statement_citations=[citation_row(first.statement_citations.get().source, id=first.statement_citations.get().pk)],
                truth_citations=[citation_row(first.truth_citations.get().source, id=first.truth_citations.get().pk)],
            ),
        )
        self.client.post(preview_url, data)
        # The preview's "Plain record" view.
        response = self.client.get(preview_url, {"mode": "plain"})
        self.assertContains(response, "C-1")
        self.assertContains(response, "It was repeated in:")
        self.assertContains(response, "Said again")

    def test_list_shows_the_id_rating_and_status(self):
        """The list shows the ID with the summary, the rating, and whether each sheet is live or a draft."""
        self.post_add(publish=True, **self.complete_fields())
        self.post_add(statement_en="Roads were repaired")
        response = self.client.get(reverse(LIST_URL_NAME))
        self.assertContains(response, "C-1 · Pension arrears have been paid in full")
        self.assertContains(response, "False")
        self.assertContains(response, "Status")
        # Wagtail's status tags: one live sheet and one draft. html=True
        # compares the tags themselves, ignoring the spaces around the words.
        self.assertContains(response, '<span class="w-status w-status--primary">live</span>', html=True)
        self.assertContains(response, '<span class="w-status">draft</span>', html=True)

    def test_id_follows_the_letters_in_the_settings(self):
        """With other letters set before the first publish, the list shows them."""
        settings = PublicIdSettings.load()
        settings.fact_sheet_prefix = "FS"
        settings.save()
        self.post_add(publish=True, **self.complete_fields())
        self.assertContains(self.client.get(reverse(LIST_URL_NAME)), "FS-1 · ")

    def test_statement_citation_rows_keep_their_order(self):
        """Two statement citations keep the order they had on the form."""
        self.post_add(
            **self.complete_fields(
                statement_citations=[citation_row(self.treasury), citation_row(self.press_meet)],
            )
        )
        sheet = FactSheet.objects.get()
        self.assertEqual(
            list(StatementCitation.objects.filter(fact_sheet=sheet).values_list("source__title", flat=True)),
            ["Treasury figures", "Press meet recording"],
        )
