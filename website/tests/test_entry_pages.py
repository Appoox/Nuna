"""
Tests for the public page of a fact sheet and of an action, and their addresses.
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from entries.models import ChartPart, FactSheet, FactSheetCorrection, PublicIdSettings
from entries.previews import public_page_for
from entries.tests.utils import TemporaryMediaMixin
from evidence.models import Capture, StatementCitation, TruthCitation
from evidence.tests.test_fact_sheet_admin import citation_row
from evidence.tests.test_fact_sheet_admin import form_data as fact_sheet_form_data
from website.presenters import file_size_text, youtube_at

from .utils import QUOTE_ML, SUMMARY_ML, WAYBACK_URL, add_wayback_copy, make_action, make_sheet, make_source, make_topic


class AddressTests(TestCase):
    """An entry's address: its ID and slug, and every other form forwarding to it."""

    def setUp(self):
        """One published fact sheet, C-1, and one published action, A-1."""
        self.sheet = make_sheet()
        self.action = make_action()

    def test_page_is_at_its_id_and_slug(self):
        """The page answers at /C-1/mri-scanners/."""
        response = self.client.get("/C-1/mri-scanners/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "website/fact_sheet.html")

    def test_other_forms_forward_to_the_page(self):
        """The short form, lower case, leading zeros and an old slug all forward to the page."""
        for address in ("/C-1/", "/c-1/", "/C-0001/", "/C-1/an-old-slug/"):
            with self.subTest(address=address):
                response = self.client.get(address)
                self.assertRedirects(response, "/C-1/mri-scanners/", fetch_redirect_response=False)
        # Without the final slash, as in the short form of a citation:
        # Django first adds the slash, then the page forwards as above.
        response = self.client.get("/C-1", follow=True)
        self.assertEqual(response.redirect_chain[-1][0], "/C-1/mri-scanners/")
        self.assertEqual(response.status_code, 200)

    def test_action_is_found_by_its_letters(self):
        """A-1 is the action, not a fact sheet."""
        response = self.client.get("/A-1/bus-pass-fee/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "website/action.html")

    def test_letters_follow_the_settings(self):
        """With other ID letters, the old ones no longer lead anywhere."""
        PublicIdSettings.objects.update_or_create(pk=PublicIdSettings.load().pk, defaults={"fact_sheet_prefix": "FS"})
        self.assertEqual(self.client.get("/FS-1/mri-scanners/").status_code, 200)
        self.assertEqual(self.client.get("/C-1/mri-scanners/").status_code, 404)

    def test_drafts_and_unknown_ids_have_no_page(self):
        """A draft, a number never given and unknown letters all give "not found"."""
        draft = make_sheet(published=False, slug="a-draft")
        self.assertIsNone(draft.public_id)
        for address in ("/C-2/a-draft/", "/C-99/", "/X-1/"):
            with self.subTest(address=address):
                self.assertEqual(self.client.get(address).status_code, 404)


class FactSheetPageTests(TemporaryMediaMixin, TestCase):
    """What the page of a fact sheet shows."""

    def test_both_languages_quote_verdict_and_sources(self):
        """The summary and quote in both languages, the verdict, and the numbered sources with their copies."""
        sheet = make_sheet(topics=[make_topic()])
        add_wayback_copy(sheet.statement_citations.get().source)
        response = self.client.get("/C-1/mri-scanners/")
        for text in (
            "Says every district hospital now has a working MRI scanner.",
            SUMMARY_ML,
            QUOTE_ML,
            "Today an MRI scanner is working in every district hospital in the state.",
            "Translation from Malayalam",
            "മൂലരൂപം · മലയാളം",
            "Only 6 of the 14 district hospitals have a working MRI scanner.",
            "Press briefing",
            "from 12:40",
            "Equipment list",
            "Saved copy (Internet Archive)",
            WAYBACK_URL,
            "2026 നവംബർ 4",
            '<span class="source-card__num">2</span>',
            "More on Health",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        # The rating, in English with its Malayalam beside it.
        self.assertContains(response, "badge--false")
        self.assertContains(response, "· തെറ്റ്")

    def test_wayback_screenshot_and_pending_copies(self):
        """
        A Wayback screenshot is linked as one; a copy the Wayback job has not
        finished yet is not linked at all.
        """
        sheet = make_sheet()
        source = sheet.statement_citations.get().source
        screenshot = "https://web.archive.org/screenshot/https://example.org/briefing"
        Capture.objects.create(source=source, method=Capture.Method.WAYBACK_SCREENSHOT, url=screenshot)
        Capture.objects.create(
            source=source,
            method=Capture.Method.WAYBACK,
            status=Capture.Status.PENDING,
            requested_url="https://example.org/briefing",
        )
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "Screenshot (Internet Archive)")
        self.assertContains(response, screenshot)
        self.assertNotContains(response, "Saved copy (Internet Archive)")

    def test_stored_file_is_linked_with_its_type_and_size(self):
        """A saved file shows what it is and how big."""
        sheet = make_sheet()
        source = sheet.truth_citations.get().source
        Capture.objects.create(
            source=source, method=Capture.Method.STORED_FILE, file=SimpleUploadedFile("list.pdf", b"%PDF-1.4" + b"x" * 2048)
        )
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "Saved file · PDF, 2 KB")

    def test_chart_is_drawn_with_its_key(self):
        """The chart has one square per unit and a key in both languages."""
        sheet = make_sheet(chart_title_en="14 district hospitals", published=False)
        ChartPart.objects.create(fact_sheet=sheet, count=6, label_en="with a working scanner", label_ml="ഉള്ളത്", sort_order=0)
        ChartPart.objects.create(fact_sheet=sheet, count=8, label_en="with none", style="outline", sort_order=1)
        FactSheet.objects.get(pk=sheet.pk).save_revision().publish()
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "14 district hospitals")
        self.assertContains(response, "6 with a working scanner")
        self.assertContains(response, "ഉള്ളത് 6")
        self.assertContains(response, 'aria-label="14 district hospitals: 6 with a working scanner, 8 with none"')
        # Both drawings of the chart (wide screens and phones) have 14 squares.
        self.assertEqual(response.content.decode().count('class="square square--solid"'), 12)
        self.assertEqual(response.content.decode().count('class="square square--outline"'), 16)

    def test_no_chart_without_parts(self):
        """A sheet without chart parts shows no chart."""
        make_sheet()
        response = self.client.get("/C-1/mri-scanners/")
        self.assertNotContains(response, 'class="chart"')

    def test_corrections_and_the_updated_date(self):
        """A correction note is listed, and the title block says when it was updated."""
        sheet = make_sheet(published=False)
        FactSheetCorrection.objects.create(
            fact_sheet=sheet, corrected_on=date(2026, 11, 14), kind="update", note_en="Added source 4.", note_ml="ചേർത്തു."
        )
        FactSheet.objects.get(pk=sheet.pk).save_revision().publish()
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "Updated 14 November 2026")
        self.assertContains(response, "Update · 14 November 2026")
        self.assertContains(response, "പുതുക്കൽ · 2026 നവംബർ 14")
        self.assertContains(response, "Added source 4.")
        self.assertContains(response, "updated 14 November 2026.")

    def test_without_corrections(self):
        """No notes: "No corrections so far", and no "Updated"."""
        make_sheet()
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "No corrections so far.")
        self.assertNotContains(response, "Updated ")

    def test_citation_and_sharing(self):
        """The ready-made citation, the WhatsApp link and the copy buttons."""
        make_sheet()
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(
            response, "നുണയുഗം, “Says every district hospital now has a working MRI scanner”, C-1, published"
        )
        self.assertContains(response, "testserver/C-1")
        self.assertContains(response, "https://wa.me/?text=")
        self.assertContains(response, 'data-copy="http://testserver/C-1/mri-scanners/"')
        self.assertContains(response, '<link rel="canonical" href="http://testserver/C-1/mri-scanners/">')

    def test_repeats_are_shown_as_a_timeline(self):
        """Each sheet of a repeated statement shows all of them, its own place marked."""
        first = make_sheet(said_on=date(2026, 8, 12), slug="first")
        make_sheet(said_on=date(2026, 9, 30), slug="second", repeat_of=first)
        make_sheet(said_on=date(2026, 11, 4), slug="third", repeat_of=first)
        response = self.client.get("/C-3/third/")
        self.assertContains(response, "This is the third time this statement has been made.")
        self.assertContains(response, "ഇത് മൂന്നാം തവണയാണ് ഈ പ്രസ്താവന.")
        self.assertContains(response, "C-1 · first time")
        self.assertContains(response, "C-3 · this page")
        response = self.client.get("/C-1/first/")
        self.assertContains(response, "This is the first of 3 times this statement has been made.")

    def test_withdrawn_sheet_stays_with_its_notice(self):
        """A withdrawn (retracted) sheet is still shown, with the date and reason."""
        make_sheet(retracted_on=date(2026, 10, 2), retraction_reason_en="Newer figures showed it was accurate.")
        response = self.client.get("/C-1/mri-scanners/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This check was withdrawn on 2 October 2026.")
        self.assertContains(response, "Newer figures showed it was accurate.")

    def test_watch_button_opens_youtube_at_the_moment(self):
        """With a YouTube source, the button opens the video at the cited time."""
        sheet = make_sheet(published=False)
        StatementCitation.objects.filter(fact_sheet=sheet).delete()
        video = make_source(kind="video", title="Briefing", original_url="https://www.youtube.com/watch?v=abc")
        StatementCitation.objects.create(fact_sheet=sheet, source=video, start_seconds=760)
        FactSheet.objects.get(pk=sheet.pk).save_revision().publish()
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "Watch it being said (12:40)")
        self.assertContains(response, "https://www.youtube.com/watch?v=abc&amp;t=760")

    def test_actions_that_went_against_it_are_listed(self):
        """A published action linked to the sheet appears on the sheet's page."""
        sheet = make_sheet()
        make_action(contradicted_fact_sheet=sheet)
        response = self.client.get("/C-1/mri-scanners/")
        self.assertContains(response, "Then the government acted")
        self.assertContains(response, "/A-1/bus-pass-fee/")

    def test_notes_of_a_source_are_never_shown(self):
        """A source's internal notes stay internal (rule 10)."""
        sheet = make_sheet()
        TruthCitation.objects.filter(fact_sheet=sheet).update(page=14)
        sheet.truth_citations.get().source.__class__.objects.update(notes="INTERNAL NOTE")
        response = self.client.get("/C-1/mri-scanners/")
        self.assertNotContains(response, "INTERNAL NOTE")
        self.assertContains(response, "page 14")


class ActionPageTests(TestCase):
    """What the page of an action shows."""

    def test_said_and_did_with_the_days_between(self):
        """The stored statement, what was done, and the 128 days between them."""
        make_action()
        response = self.client.get("/A-1/bus-pass-fee/")
        for text in (
            "ഒരു രൂപ പോലും ഈടാക്കില്ല.",
            "Not a single rupee will be charged.",
            "Said · 3 March 2026",
            "Did · 9 July 2026",
            # The first paragraph of the description, as the "did" line.
            '<p class="did-line" lang="en">A government order sets a fee of ₹150 a year.</p>',
            "128 days between the words and the order",
            "പറഞ്ഞതിനും ഉത്തരവിനുമിടയിൽ 128 ദിവസം",
            "Press meet",
            "The order",
            "The pass was to be free.",
            '<span lang="en">Government order</span> · <span lang="ml">സർക്കാർ ഉത്തരവ്</span>',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_no_day_count_without_full_dates(self):
        """When a date is known only to the month, no number of days is shown."""
        make_action(contradicted_said_on_precision="month")
        response = self.client.get("/A-1/bus-pass-fee/")
        self.assertNotContains(response, "days between")
        self.assertContains(response, "Said · March 2026")

    def test_linked_fact_sheet_is_quoted_and_linked(self):
        """An action that links to a fact sheet shows that sheet's quote and links to it."""
        sheet = make_sheet()
        make_action(contradicted_fact_sheet=sheet)
        response = self.client.get("/A-1/bus-pass-fee/")
        self.assertContains(response, QUOTE_ML)
        self.assertContains(response, "See the check of this statement: C-1")
        self.assertContains(response, 'href="/C-1/mri-scanners/"')


class PreviewTests(TestCase):
    """The admin's preview shows the public page by default."""

    def setUp(self):
        """Log in to the admin."""
        user = get_user_model().objects.create_superuser("editor", "editor@example.com", "not-a-real-password")
        self.client.force_login(user)

    def test_public_pages_are_registered(self):
        """The website registered both public pages with the entries app."""
        self.assertEqual(public_page_for(FactSheet).template, "website/fact_sheet.html")

    def test_preview_of_a_draft_is_the_public_page(self):
        """A draft's preview draws the public page, marked as a preview, without an ID."""
        sheet = make_sheet(published=False)
        url = reverse("wagtailsnippets_entries_factsheet:preview_on_edit", args=[sheet.pk])
        # The preview shows what the form holds: the form is sent first.
        statement, truth = sheet.statement_citations.get(), sheet.truth_citations.get()
        data = fact_sheet_form_data(
            initial={"statement_citations": 1, "truth_citations": 1},
            statement_en=sheet.statement_en,
            rating="false",
            speaker=sheet.speaker_id,
            said_on="2026-11-04",
            quote_original=sheet.quote_original,
            quote_language="ml",
            slug=sheet.slug,
            statement_citations=[citation_row(statement.source, id=statement.pk)],
            truth_citations=[citation_row(truth.source, id=truth.pk)],
        )
        self.assertEqual(self.client.post(url, data).json(), {"is_valid": True, "is_available": True})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "website/fact_sheet.html")
        self.assertContains(response, "Preview of the public page.")
        self.assertContains(response, "Draft: no ID yet")
        # The plain record is the other view.
        response = self.client.get(url, {"mode": "plain"})
        self.assertTemplateUsed(response, "entries/previews/fact_sheet.html")


class HelperTests(TestCase):
    """Small helpers of the pages."""

    def test_file_sizes(self):
        """Sizes as people read them."""
        self.assertEqual(file_size_text(380 * 1024), "380 KB")
        self.assertEqual(file_size_text(int(1.4 * 1024 * 1024)), "1.4 MB")
        self.assertEqual(file_size_text(184 * 1024 * 1024), "184 MB")

    def test_youtube_time_only_for_youtube(self):
        """The time is added to YouTube links only, replacing one already there."""
        self.assertEqual(youtube_at("https://youtu.be/abc", 75), "https://youtu.be/abc?t=75")
        self.assertEqual(youtube_at("https://www.youtube.com/watch?v=abc&t=5", 75), "https://www.youtube.com/watch?v=abc&t=75")
        self.assertEqual(youtube_at("https://example.org/video", 75), "https://example.org/video")
        self.assertEqual(youtube_at("https://www.youtube.com/watch?v=abc", None), "https://www.youtube.com/watch?v=abc")


@override_settings(DEBUG=False)
class NotFoundTests(TestCase):
    """The site's own "not found" page."""

    def test_unknown_address(self):
        """An address that leads nowhere gives the site's page, with a 404."""
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
