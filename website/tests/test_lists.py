"""
Tests for the two lists (statements, words vs actions) and the search page.
"""

from datetime import date
from unittest import mock

from django.test import TestCase

from .utils import make_action, make_sheet, make_speaker, make_topic


class StatementListTests(TestCase):
    """The list of all checked statements, its filters and its order."""

    def setUp(self):
        """Three published sheets (two speakers, two topics, two ratings) and a draft."""
        self.health = make_topic("Health", "ആരോഗ്യം")
        self.finance = make_topic("Finance", "ധനകാര്യം")
        self.minister = make_speaker("Minister A", "മന്ത്രി എ")
        self.first = make_sheet(
            statement_en="Says the hospitals all have scanners.", topics=[self.health], speaker=self.minister, slug="one"
        )
        make_sheet(
            statement_en="Says the debt has fallen.",
            statement_ml="കടം കുറഞ്ഞെന്ന് പറയുന്നു.",
            rating="unsupported",
            topics=[self.finance],
            speaker=self.minister,
            slug="two",
        )
        make_sheet(statement_en="Says it was said again.", repeat_of=self.first, slug="three")
        make_sheet(statement_en="A draft nobody may see.", published=False, slug="draft")

    def titles(self, response):
        """The summaries in the list, in order."""
        return [card.summary_en for card in response.context["rows"]]

    def test_published_sheets_newest_first(self):
        """Every published sheet, newest first; drafts never."""
        response = self.client.get("/statements/")
        self.assertEqual(
            self.titles(response),
            ["Says it was said again.", "Says the debt has fallen.", "Says the hospitals all have scanners."],
        )
        self.assertNotContains(response, "A draft nobody may see.")
        self.assertContains(response, "Showing 3 of 3 statements, newest first")

    def test_rating_buttons_filter_and_count(self):
        """The rating buttons are links that filter; each shows its number."""
        response = self.client.get("/statements/")
        counts = {button["key"]: button["count"] for button in response.context["rating_buttons"]}
        self.assertEqual(counts, {"": 3, "false": 2, "misleading": 0, "unsupported": 1})
        response = self.client.get("/statements/", {"rating": "unsupported"})
        self.assertEqual(self.titles(response), ["Says the debt has fallen."])

    def test_topic_and_speaker_filters(self):
        """A topic or a speaker narrows the list; the address holds the choice."""
        response = self.client.get("/statements/", {"topic": self.finance.pk})
        self.assertEqual(self.titles(response), ["Says the debt has fallen."])
        response = self.client.get("/statements/", {"speaker": self.minister.pk})
        self.assertEqual(len(response.context["rows"]), 2)

    def test_search_in_either_language_and_by_id(self):
        """Search finds words in English or Malayalam, names, topics and IDs."""
        for query, expected in (
            ("debt", ["Says the debt has fallen."]),
            ("കടം", ["Says the debt has fallen."]),
            ("ധനകാര്യം", ["Says the debt has fallen."]),
            ("C-1", ["Says the hospitals all have scanners."]),
            ("nothing-like-this", []),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.titles(self.client.get("/statements/", {"q": query})), expected)

    def test_other_orders(self):
        """Oldest first, and most repeated first."""
        response = self.client.get("/statements/", {"sort": "oldest"})
        self.assertEqual(self.titles(response)[0], "Says the hospitals all have scanners.")
        response = self.client.get("/statements/", {"sort": "repeated"})
        # The two sheets of the repeated statement come first, newest of them first.
        self.assertEqual(
            self.titles(response)[:2], ["Says it was said again.", "Says the hospitals all have scanners."]
        )
        self.assertContains(response, "Said 2 times")

    def test_show_more(self):
        """With more rows than a page, "Show more" shows more of the same list."""
        with mock.patch("website.views.PAGE_SIZE", 2):
            response = self.client.get("/statements/")
            self.assertEqual(len(response.context["rows"]), 2)
            self.assertEqual(response.context["more_url"], "/statements/?shown=4#row-3")
            response = self.client.get("/statements/", {"shown": 4})
            self.assertEqual(len(response.context["rows"]), 3)
            self.assertIsNone(response.context["more_url"])

    def test_withdrawn_sheets_are_listed_and_marked(self):
        """A withdrawn sheet stays in the list, marked with its date and reason."""
        make_sheet(
            statement_en="Says unemployment has halved.",
            retracted_on=date(2026, 10, 2),
            retraction_reason_en="Newer figures showed it was accurate.",
            slug="withdrawn",
        )
        response = self.client.get("/statements/")
        self.assertContains(response, "Withdrawn · 2 Oct 2026: Newer figures showed it was accurate")

    def test_bad_values_in_the_address_are_ignored(self):
        """Nonsense filters give the whole list, not an error."""
        response = self.client.get("/statements/", {"rating": "true", "topic": "x", "sort": "random", "shown": "-5"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 3)


class ActionListTests(TestCase):
    """The words-vs-actions list."""

    def test_list_and_filters(self):
        """Published actions, filtered by type and found by search."""
        roads = make_topic("Roads and transport", "")
        make_action(topics=[roads])
        make_action(title_en="A cabinet decision", action_type="cabinet_decision", slug="cabinet")
        make_action(title_en="An unpublished action", published=False, slug="draft")
        response = self.client.get("/words-vs-actions/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["rows"]), 2)
        self.assertNotContains(response, "An unpublished action")
        response = self.client.get("/words-vs-actions/", {"type": "cabinet_decision"})
        self.assertEqual([card.title_en for card in response.context["rows"]], ["A cabinet decision"])
        response = self.client.get("/words-vs-actions/", {"topic": roads.pk})
        self.assertEqual(len(response.context["rows"]), 1)
        response = self.client.get("/words-vs-actions/", {"q": "rupee"})
        self.assertEqual(len(response.context["rows"]), 2)
        self.assertContains(response, "128 days later")


class SearchPageTests(TestCase):
    """The search page, across both lists."""

    def test_finds_statements_and_actions(self):
        """One search, two groups of results, each linking to its full list."""
        make_sheet(statement_en="Says the bus pass is free.")
        make_action()
        response = self.client.get("/search/", {"q": "bus"})
        self.assertContains(response, "Statements · 1")
        self.assertContains(response, "Words vs actions · 1")
        self.assertContains(response, "Says the bus pass is free.")

    def test_empty_search(self):
        """Without a query the page only offers the search box."""
        response = self.client.get("/search/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Nothing found.")
        response = self.client.get("/search/", {"q": "zzzz"})
        self.assertContains(response, "Nothing found.")
