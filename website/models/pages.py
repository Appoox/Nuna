"""
The editable pages of the site: the home page, text pages and the corrections page.

They are Wagtail pages, edited under "Pages" in the admin, with drafts,
version history and preview. The entries themselves (fact sheets and
actions) are not pages: they have their own screens, and their public pages
are drawn by website/views.py.

- HomePage is the site's front page, at the address "/". It holds the home
  page's own text in both languages, the pinned entries, and which pages the
  header and footer link to. There is only one.
- TextPage is a page of text, such as "How we check" and "About this site".
- CorrectionsPage lists every correction and withdrawal on the site, with an
  editable introduction. There is only one.

The data migration 0002 creates the home page, "How we check", "About this
site" and "Corrections", filled with the mock-up's text.
"""

from django.core.exceptions import ValidationError
from django.db import models
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import (
    FieldPanel,
    InlinePanel,
    MultiFieldPanel,
    ObjectList,
    PageChooserPanel,
    TabbedInterface,
)
from wagtail.fields import StreamField
from wagtail.models import Orderable, Page

from ..home import corrections_log, home_context
from ..text import interface_language, other_language
from .blocks import HeroPointBlock, HomeStepBlock, PageBodyBlock


def pair(name, heading, help_text=""):
    """The two fields of one text, English then Malayalam, under one heading."""
    return MultiFieldPanel([FieldPanel(f"{name}_en"), FieldPanel(f"{name}_ml")], heading=heading, help_text=help_text)


class HomePage(Page):
    """The front page, with its editable text, its pinned entries and the site's links."""

    # --- The opening ---------------------------------------------------------
    hero_kicker_en = models.CharField("small line above (English)", max_length=200, blank=True)
    hero_kicker_ml = models.CharField("small line above (Malayalam)", max_length=200, blank=True)
    hero_title_en = models.CharField("headline (English)", max_length=200, blank=True)
    hero_title_ml = models.CharField("headline (Malayalam)", max_length=200, blank=True)
    hero_text_en = models.TextField("introduction (English)", blank=True)
    hero_text_ml = models.TextField("introduction (Malayalam)", blank=True)
    hero_points = StreamField(
        [("point", HeroPointBlock())],
        blank=True,
        verbose_name="short points",
        help_text="The short points under the buttons, each with a small icon.",
    )

    # --- Pinned entries ---------------------------------------------------------
    # The main pinned fact sheet, shown large beside the opening. SET_NULL:
    # if it were ever deleted (only never-published drafts can be), the
    # newest published sheet takes its place.
    main_pin = models.ForeignKey(
        "entries.FactSheet",
        verbose_name="main pinned fact sheet",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Shown large at the top. Leave empty to show the newest published fact sheet.",
    )

    # --- The count ------------------------------------------------------------------
    count_text_en = models.CharField("after the number of statements (English)", max_length=200, blank=True)
    count_text_ml = models.CharField("after the number of statements (Malayalam)", max_length=200, blank=True)
    count_actions_text_en = models.CharField("after the number of actions (English)", max_length=200, blank=True)
    count_actions_text_ml = models.CharField("after the number of actions (Malayalam)", max_length=200, blank=True)
    count_sources_text_en = models.CharField("after the number of sources (English)", max_length=200, blank=True)
    count_sources_text_ml = models.CharField("after the number of sources (Malayalam)", max_length=200, blank=True)

    # --- The section headings ---------------------------------------------------------
    actions_title_en = models.CharField("words vs actions heading (English)", max_length=200, blank=True)
    actions_title_ml = models.CharField("words vs actions heading (Malayalam)", max_length=200, blank=True)
    recent_title_en = models.CharField("recent statements heading (English)", max_length=200, blank=True)
    recent_title_ml = models.CharField("recent statements heading (Malayalam)", max_length=200, blank=True)
    topics_title_en = models.CharField("topics heading (English)", max_length=200, blank=True)
    topics_title_ml = models.CharField("topics heading (Malayalam)", max_length=200, blank=True)
    method_title_en = models.CharField("how it works heading (English)", max_length=200, blank=True)
    method_title_ml = models.CharField("how it works heading (Malayalam)", max_length=200, blank=True)
    method_steps = StreamField(
        [("step", HomeStepBlock())],
        blank=True,
        verbose_name="how it works, in steps",
        help_text="The numbered points under the heading.",
    )
    quote_title_en = models.CharField("citing heading (English)", max_length=200, blank=True)
    quote_title_ml = models.CharField("citing heading (Malayalam)", max_length=200, blank=True)
    quote_text_en = models.TextField(
        "citing text (English)",
        blank=True,
        help_text="An example citation, from the main pinned fact sheet, is shown under it.",
    )
    quote_text_ml = models.TextField("citing text (Malayalam)", blank=True)
    closing_text_en = models.CharField("closing line (English)", max_length=300, blank=True)
    closing_text_ml = models.CharField("closing line (Malayalam)", max_length=300, blank=True)

    # --- The links in the header and footer --------------------------------------------
    # SET_NULL: deleting one of these pages only removes its link.
    how_we_check_page = models.ForeignKey(
        "wagtailcore.Page",
        verbose_name="“How we check” page",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    about_page = models.ForeignKey(
        "wagtailcore.Page",
        verbose_name="“About this site” page",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    corrections_page = models.ForeignKey(
        "wagtailcore.Page",
        verbose_name="corrections page",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    footer_text_en = models.CharField("footer line (English)", max_length=300, blank=True)
    footer_text_ml = models.CharField("footer line (Malayalam)", max_length=300, blank=True)

    # The edit screen, in tabs.
    content_panels = Page.content_panels + [
        pair("hero_kicker", "Small line above the headline"),
        pair("hero_title", "Headline"),
        pair("hero_text", "Introduction"),
        FieldPanel("hero_points"),
    ]
    pinned_panels = [
        FieldPanel("main_pin"),
        InlinePanel(
            "pins",
            heading="Also pinned",
            label="Pinned entry",
            max_num=3,
            help_text="Up to three fact sheets or actions, shown under the opening. Leave empty to show the newest.",
        ),
    ]
    sections_panels = [
        pair("count_text", "The count: after the number of statements", "For example: statements checked since …"),
        pair("count_actions_text", "The count: after the number of actions"),
        pair("count_sources_text", "The count: after the number of sources"),
        pair("actions_title", "Words vs actions: heading"),
        pair("recent_title", "Recently checked: heading"),
        pair("topics_title", "Topics: heading"),
        pair("method_title", "How it works: heading"),
        FieldPanel("method_steps"),
        pair("quote_title", "Citing: heading"),
        pair("quote_text", "Citing: text"),
        pair("closing_text", "Closing line"),
    ]
    links_panels = [
        PageChooserPanel("how_we_check_page"),
        PageChooserPanel("about_page"),
        PageChooserPanel("corrections_page"),
        pair("footer_text", "Footer line"),
    ]
    edit_handler = TabbedInterface(
        [
            ObjectList(content_panels, heading="Opening"),
            ObjectList(pinned_panels, heading="Pinned"),
            ObjectList(sections_panels, heading="Sections"),
            ObjectList(links_panels, heading="Header and footer"),
            ObjectList(Page.promote_panels, heading="Promote"),
            ObjectList(Page.settings_panels, heading="Settings"),
        ]
    )

    # Only one home page, directly under Wagtail's root; its children are
    # the text pages and the corrections page.
    max_count = 1
    parent_page_types = ["wagtailcore.Page"]
    subpage_types = ["website.TextPage", "website.CorrectionsPage"]

    class Meta:
        verbose_name = "home page"

    def get_context(self, request, *args, **kwargs):
        """Add the pinned entries, the counts and the lists (see website/home.py)."""
        context = super().get_context(request, *args, **kwargs)
        context.update(home_context(self, request))
        return context


class HomePin(Orderable):
    """One of the home page's "Also pinned" entries: a fact sheet or an action."""

    # ParentalKey ties the pin to the home page, so they are saved and
    # versioned together.
    page = ParentalKey(HomePage, on_delete=models.CASCADE, related_name="pins")
    # One of the two, not both. CASCADE: deleting the entry (only a
    # never-published draft can be deleted) removes the pin.
    fact_sheet = models.ForeignKey(
        "entries.FactSheet", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    action = models.ForeignKey("entries.Action", null=True, blank=True, on_delete=models.CASCADE, related_name="+")

    # The fields of one pin on the home page's form.
    panels = [FieldPanel("fact_sheet"), FieldPanel("action")]

    class Meta(Orderable.Meta):
        verbose_name = "pinned entry"

    def clean(self):
        """A pin is a fact sheet or an action: exactly one of the two."""
        super().clean()
        if bool(self.fact_sheet_id) == bool(self.action_id):
            raise ValidationError({"fact_sheet": "Choose a fact sheet or an action, one of the two."})

    @property
    def entry(self):
        """The pinned fact sheet or action."""
        return self.fact_sheet or self.action


class TextPage(Page):
    """
    A page of text, in both languages: for example "How we check" and "About this site".

    Wagtail's own title is the English title. The page shows the body in the
    reader's chosen interface language, and the other body when that one is
    empty.
    """

    title_ml = models.CharField("title (Malayalam)", max_length=255, blank=True)
    intro_en = models.TextField("introduction (English)", blank=True)
    intro_ml = models.TextField("introduction (Malayalam)", blank=True)
    body_en = StreamField(PageBodyBlock(), blank=True, verbose_name="body (English)")
    body_ml = StreamField(PageBodyBlock(), blank=True, verbose_name="body (Malayalam)")

    content_panels = Page.content_panels + [
        FieldPanel("title_ml"),
        pair("intro", "Introduction"),
        FieldPanel("body_en"),
        FieldPanel("body_ml"),
    ]

    # Text pages hang under the home page and have no pages of their own.
    parent_page_types = ["website.HomePage"]
    subpage_types = []

    class Meta:
        verbose_name = "text page"

    def get_context(self, request, *args, **kwargs):
        """Choose the body to show, and list its sections for "On this page"."""
        context = super().get_context(request, *args, **kwargs)
        language = interface_language(request)
        body, body_lang = getattr(self, f"body_{language}"), language
        if not len(body):
            other = other_language(language)
            body, body_lang = getattr(self, f"body_{other}"), other
        context["body"] = body
        context["body_lang"] = body_lang
        context["sections"] = [
            block.value for block in body if block.block_type == "section" and block.value.get("anchor")
        ]
        return context


class CorrectionsPage(Page):
    """The list of every correction and withdrawal on the site, with an editable introduction."""

    title_ml = models.CharField("title (Malayalam)", max_length=255, blank=True)
    intro_en = models.TextField("introduction (English)", blank=True)
    intro_ml = models.TextField("introduction (Malayalam)", blank=True)

    content_panels = Page.content_panels + [
        FieldPanel("title_ml"),
        pair("intro", "Introduction"),
    ]

    max_count = 1
    parent_page_types = ["website.HomePage"]
    subpage_types = []

    class Meta:
        verbose_name = "corrections page"

    def get_context(self, request, *args, **kwargs):
        """Add every correction and withdrawal of the published entries, newest first."""
        context = super().get_context(request, *args, **kwargs)
        context["log"] = corrections_log()
        return context
