"""
Tests for the editable pages (home, text pages, corrections), the header and
footer, and the language switch.
"""

import json
from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from wagtail.models import Page, Site

from entries.models import ActionCorrection, FactSheet, FactSheetCorrection
from website.models import CorrectionsPage, HomePage, HomePin, TextPage
from website.text import LANGUAGE_COOKIE

from .utils import make_action, make_sheet, make_topic


class SitePagesTests(TestCase):
    """The pages that migration 0002 creates."""

    def test_home_page_is_the_root_of_the_site(self):
        """The home page replaced Wagtail's welcome page, and has its three pages under it."""
        home = HomePage.objects.get()
        self.assertEqual(Site.objects.get(is_default_site=True).root_page.specific, home)
        self.assertFalse(Page.objects.filter(depth=2).exclude(pk=home.pk).exists())
        self.assertEqual(
            sorted(page.slug for page in home.get_children()), ["about", "corrections", "how-we-check"]
        )
        self.assertEqual(home.how_we_check_page.slug, "how-we-check")
        self.assertEqual(home.corrections_page.slug, "corrections")

    def test_pages_answer_at_their_addresses(self):
        """Home, How we check, About and Corrections all show."""
        for address, text in (
            ("/", "What was said, and what the record shows."),
            ("/how-we-check/", "How we check a statement"),
            ("/about/", "[ABOUT THIS SITE — for you to write]"),
            ("/corrections/", "No corrections or withdrawals so far."),
        ):
            with self.subTest(address=address):
                self.assertContains(self.client.get(address), text)

    def test_header_and_footer_link_the_pages(self):
        """The menu links to How we check; the footer to the corrections and About pages."""
        response = self.client.get("/statements/")
        self.assertContains(response, 'href="/how-we-check/"')
        self.assertContains(response, 'href="/corrections/"')
        self.assertContains(response, 'href="/about/"')
        self.assertContains(response, "നുണയുഗം")


class AdminScreenTests(TestCase):
    """The pages' edit screens in the admin (Pages)."""

    def test_edit_screens_open(self):
        """The home page and a text page can be opened for editing, with their sections."""
        user = get_user_model().objects.create_superuser("editor", "editor@example.com", "not-a-real-password")
        self.client.force_login(user)
        home = HomePage.objects.get()
        response = self.client.get(reverse("wagtailadmin_pages:edit", args=[home.pk]))
        self.assertEqual(response.status_code, 200)
        for text in ("Opening", "Pinned", "Sections", "Header and footer", "main pinned fact sheet"):
            with self.subTest(text=text):
                self.assertContains(response, text)
        page = TextPage.objects.get(slug="how-we-check")
        response = self.client.get(reverse("wagtailadmin_pages:edit", args=[page.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Body (Malayalam)")


class HomePageTests(TestCase):
    """What the home page shows around its own text."""

    def test_newest_sheet_is_shown_when_nothing_is_pinned(self):
        """Without a pin, the newest published sheet is shown, labelled "Latest"."""
        make_sheet(statement_en="An older statement.", slug="older")
        make_sheet(statement_en="The newest statement.", slug="newer")
        response = self.client.get("/")
        self.assertEqual(response.context["main"].obj.statement_en, "The newest statement.")
        self.assertContains(response, "Latest")

    def test_chosen_pins(self):
        """The chosen main pin and "also pinned" entries are shown, in their order."""
        pinned = make_sheet(statement_en="The pinned statement.", slug="pinned")
        make_sheet(statement_en="A newer statement.", slug="newer")
        action = make_action()
        home = HomePage.objects.get()
        home.main_pin = pinned
        home.save()
        HomePin.objects.create(page=home, action=action, sort_order=0)
        response = self.client.get("/")
        self.assertEqual(response.context["main"].obj, pinned)
        self.assertTrue(response.context["main"].pinned)
        self.assertEqual([card.obj for card in response.context["also"]], [action])
        self.assertContains(response, "Also pinned")

    def test_counts_leave_out_withdrawn_sheets(self):
        """The count so far is of sheets not withdrawn, by rating."""
        make_sheet(slug="one")
        make_sheet(rating="unsupported", slug="two")
        make_sheet(rating="misleading", retracted_on=date(2026, 10, 2), retraction_reason_en="Wrong.", slug="three")
        response = self.client.get("/")
        self.assertEqual(response.context["counted_total"], 2)
        self.assertEqual(response.context["rating_counts"], {"false": 1, "misleading": 0, "unsupported": 1})
        # The button counts everything in the list, which shows withdrawn sheets too.
        self.assertContains(response, "See all 3 checked statements")

    def test_topics_and_recent_actions(self):
        """Topics in use are listed with their numbers; the newest actions are shown."""
        make_sheet(topics=[make_topic("Health", "ആരോഗ്യം")])
        make_action()
        response = self.client.get("/")
        self.assertContains(response, "ആരോഗ്യം")
        self.assertContains(response, "Sometimes the clearest check is what happened next.")
        self.assertContains(response, "128 days later")

    def test_empty_site(self):
        """With nothing published, the home page still shows."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["main"])

    def test_pin_is_a_sheet_or_an_action(self):
        """A pin needs exactly one of the two."""
        home = HomePage.objects.get()
        with self.assertRaises(ValidationError):
            HomePin(page=home).clean()
        with self.assertRaises(ValidationError):
            HomePin(page=home, fact_sheet=make_sheet(slug="a"), action=make_action()).clean()


class TextPageTests(TestCase):
    """A text page: its sections, and the body in the reader's language."""

    def test_sections_are_listed(self):
        """"On this page" lists the sections that have an anchor."""
        response = self.client.get("/how-we-check/")
        self.assertContains(response, '<a href="#ratings">The three ratings</a>', html=True)
        self.assertContains(response, 'id="ratings"')
        self.assertNotContains(response, '<a href="#">What we look at</a>', html=True)
        self.assertContains(response, "The public record shows the statement is not true.")

    def test_body_follows_the_interface_language(self):
        """With Malayalam chosen, the Malayalam body is shown when there is one."""
        page = TextPage.objects.get(slug="how-we-check")
        page.body_ml = json.dumps([{"type": "paragraph", "value": "<p>മലയാളത്തിലുള്ള വിശദീകരണം</p>"}])
        page.save_revision().publish()
        self.assertNotContains(self.client.get("/how-we-check/"), "മലയാളത്തിലുള്ള വിശദീകരണം")
        self.client.cookies[LANGUAGE_COOKIE] = "ml"
        response = self.client.get("/how-we-check/")
        self.assertContains(response, "മലയാളത്തിലുള്ള വിശദീകരണം")
        # The about page has no Malayalam body, so English is shown.
        self.assertContains(self.client.get("/about/"), "[ABOUT THIS SITE")


class CorrectionsPageTests(TestCase):
    """The site-wide list of corrections and withdrawals."""

    def test_lists_notes_and_withdrawals_newest_first(self):
        """Correction notes and withdrawals of published entries, newest first."""
        sheet = make_sheet(published=False)
        FactSheetCorrection.objects.create(fact_sheet=sheet, corrected_on=date(2026, 11, 1), kind="correction", note_en="Fixed a date.")
        FactSheet.objects.get(pk=sheet.pk).save_revision().publish()
        action = make_action(retracted_on=date(2026, 11, 20), retraction_reason_en="The order was misread.")
        ActionCorrection.objects.create(action=action, corrected_on=date(2026, 11, 5), kind="update", note_en="Added a source.")
        response = self.client.get("/corrections/")
        log = response.context["log"]
        self.assertEqual([item.kind_key for item in log], ["withdrawn", "correction_update", "correction_correction"])
        self.assertContains(response, "Fixed a date.")
        self.assertContains(response, "The order was misread.")
        self.assertIsInstance(CorrectionsPage.objects.get(), CorrectionsPage)


class LanguageSwitchTests(TestCase):
    """The header's switch between English and Malayalam menus and labels."""

    def test_switch_sets_the_cookie_and_returns(self):
        """Choosing Malayalam remembers it and goes back to the page."""
        response = self.client.get("/language/ml/", {"next": "/statements/?topic=1"})
        self.assertRedirects(response, "/statements/?topic=1", fetch_redirect_response=False)
        self.assertEqual(response.cookies[LANGUAGE_COOKIE].value, "ml")
        response = self.client.get("/statements/")
        # The menu's labels that have Malayalam now show it.
        self.assertContains(response, "പറഞ്ഞതും ചെയ്തതും")
        self.assertContains(response, 'aria-current="true">മലയാളം</a>')

    def test_switch_only_returns_to_this_site(self):
        """An address elsewhere is not followed; an unknown language is not found."""
        response = self.client.get("/language/en/", {"next": "https://example.com/"})
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/language/fr/").status_code, 404)
