"""Tests for the admin setting that holds the letters of public IDs."""

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from entries.models import Action, FactSheet, PublicIdSettings

from .utils import make_superuser


def publish_a_fact_sheet():
    """Create a fact sheet and publish it, so that it gets a public number."""
    sheet = FactSheet.objects.create(live=False, statement_en="Roads were repaired")
    sheet.save_revision().publish()


def publish_an_action():
    """Create an action and publish it, so that it gets a public number."""
    action = Action.objects.create(live=False, title_en="Road repair order withdrawn")
    action.save_revision().publish()


class PublicIdSettingTests(TestCase):
    """The letters: a default, a format, and a lock after the first publish."""

    def test_default_letter_is_c(self):
        """Unless changed, fact sheet IDs start with C."""
        self.assertEqual(PublicIdSettings.load().fact_sheet_prefix, "C")

    def test_default_action_letter_is_a(self):
        """Unless changed, action IDs start with A."""
        self.assertEqual(PublicIdSettings.load().action_prefix, "A")

    def test_kinds_need_different_letters(self):
        """Fact sheets and actions cannot share letters, or C-1 could mean either."""
        with self.assertRaises(ValidationError) as caught:
            PublicIdSettings(fact_sheet_prefix="C", action_prefix="C").full_clean()
        self.assertIn("action_prefix", caught.exception.message_dict)

    def test_letters_must_be_one_to_five_capitals(self):
        """Small letters, digits, hyphens and more than five letters are refused."""
        for value in ("c", "C1", "C-", "ABCDEF", ""):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                PublicIdSettings(fact_sheet_prefix=value).full_clean()
        PublicIdSettings(fact_sheet_prefix="FACT").full_clean()

    def test_letters_can_change_before_anything_is_published(self):
        """With no published fact sheet, the letters may be changed freely."""
        settings = PublicIdSettings.load()
        settings.fact_sheet_prefix = "FS"
        settings.full_clean()

    def test_letters_are_locked_after_the_first_publish(self):
        """Once a fact sheet has a number, changing the letters is refused."""
        settings = PublicIdSettings.load()
        publish_a_fact_sheet()
        settings.fact_sheet_prefix = "FS"
        with self.assertRaises(ValidationError) as caught:
            settings.full_clean()
        self.assertIn("C-…", caught.exception.message_dict["fact_sheet_prefix"][0])

    def test_each_kind_is_locked_on_its_own(self):
        """A published fact sheet locks only the fact sheet letters; a published action locks the action letters."""
        settings = PublicIdSettings.load()
        publish_a_fact_sheet()
        settings.action_prefix = "ACT"
        settings.full_clean()
        settings.save()
        publish_an_action()
        settings.action_prefix = "B"
        with self.assertRaises(ValidationError) as caught:
            settings.full_clean()
        self.assertEqual(
            caught.exception.message_dict["action_prefix"],
            ["An action has already been published as ACT-…, so these letters can no longer be changed."],
        )

    def test_saving_the_same_letters_after_publishing_is_fine(self):
        """The lock only stops a change; saving the settings unchanged still works."""
        settings = PublicIdSettings.load()
        publish_a_fact_sheet()
        settings.full_clean()


class PublicIdAdminTests(TestCase):
    """The setting's screen in the admin."""

    def setUp(self):
        """Log in as a superuser."""
        self.client.force_login(make_superuser())
        self.edit_url = reverse("wagtailsettings:edit", args=["entries", "publicidsettings", PublicIdSettings.load().pk])

    def test_setting_has_its_own_main_menu_item(self):
        """The main menu links to the setting, under "Public IDs"."""
        response = self.client.get(reverse("wagtailadmin_home"))
        self.assertContains(response, reverse("wagtailsettings:edit", args=["entries", "publicidsettings"]))
        self.assertContains(response, "Public IDs")

    def test_edit_screen_opens(self):
        """The edit screen shows the letters field."""
        response = self.client.get(self.edit_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="fact_sheet_prefix"')
        self.assertContains(response, 'name="action_prefix"')

    def test_change_is_refused_after_the_first_publish(self):
        """After a fact sheet is published, the screen refuses new letters and keeps the old ones."""
        publish_a_fact_sheet()
        response = self.client.post(self.edit_url, {"fact_sheet_prefix": "FS", "action_prefix": "A"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "can no longer be changed")
        self.assertEqual(PublicIdSettings.load().fact_sheet_prefix, "C")

    def test_change_is_saved_before_the_first_publish(self):
        """Before anything is published, new letters are saved."""
        self.client.post(self.edit_url, {"fact_sheet_prefix": "FS", "action_prefix": "ACT"})
        settings = PublicIdSettings.load()
        self.assertEqual((settings.fact_sheet_prefix, settings.action_prefix), ("FS", "ACT"))
