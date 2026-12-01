"""
The building blocks of the editable pages' text (Wagtail "StreamField" blocks).

The owner decided (29 November 2026) that the text of the home page, "How we
check", "About this site" and the corrections page is edited in the admin.
These blocks let a page's body be put together from the parts the mock-up's
"How we check" page uses: sections with headings, paragraphs, the rating
cards, numbered steps, small cards, a list of terms, and a dashed note for
text still to be written.

Each page has one body per language (`body_en` and `body_ml`), built from
the same blocks.
"""

from wagtail import blocks

from entries.models import FactSheet


class SectionBlock(blocks.StructBlock):
    """
    A heading that starts a new section of the page.

    Every section is listed in the page's "On this page" menu. The anchor is
    the end of the section's own address, such as /how-we-check/#ratings, so
    other pages can link to it; the "How we rate" link next to every rating
    goes to the section whose anchor is "ratings".
    """

    heading = blocks.CharBlock(max_length=200)
    anchor = blocks.RegexBlock(
        regex=r"^[a-z0-9-]*$",
        required=False,
        max_length=60,
        help_text="Optional. Lower-case letters, digits and hyphens, for example: ratings.",
        error_messages={"invalid": "Use only lower-case letters, digits and hyphens."},
    )

    class Meta:
        icon = "title"
        label = "Section heading"
        template = "website/blocks/section.html"


class RatingCardBlock(blocks.StructBlock):
    """One rating explained: its badge, what it means, and an example."""

    rating = blocks.ChoiceBlock(choices=FactSheet.Rating.choices)
    meaning = blocks.TextBlock(help_text="What the rating means, in one or two sentences.")
    example = blocks.TextBlock(required=False, help_text="Optional. An example.")


class StepBlock(blocks.StructBlock):
    """One numbered step: a short title and a line or two of text."""

    title = blocks.CharBlock(max_length=200)
    text = blocks.TextBlock(required=False)


class CardBlock(blocks.StructBlock):
    """One small card: a title and a line or two of text."""

    title = blocks.CharBlock(max_length=200)
    text = blocks.TextBlock(required=False)


class TermBlock(blocks.StructBlock):
    """One term and its meaning, in a list of terms."""

    term = blocks.CharBlock(max_length=200)
    meaning = blocks.TextBlock()
    # The mock-up prints the three kinds of correction in blue and
    # "Withdrawn" in black.
    colour = blocks.ChoiceBlock(choices=[("blue", "Blue"), ("black", "Black")], default="blue")


class PageBodyBlock(blocks.StreamBlock):
    """The blocks a page's body may be made of, in any order."""

    section = SectionBlock()
    paragraph = blocks.RichTextBlock(
        features=["bold", "italic", "link", "document-link", "ol", "ul"],
        template="website/blocks/paragraph.html",
    )
    ratings = blocks.ListBlock(RatingCardBlock(), label="Rating cards", template="website/blocks/ratings.html")
    steps = blocks.ListBlock(StepBlock(), label="Numbered steps", template="website/blocks/steps.html")
    cards = blocks.ListBlock(CardBlock(), label="Small cards", template="website/blocks/cards.html")
    terms = blocks.ListBlock(TermBlock(), label="Terms", template="website/blocks/terms.html")
    note = blocks.TextBlock(
        label="Note (dashed box)",
        help_text="A boxed note, for example for text that is still to be written.",
        template="website/blocks/note.html",
    )


class HomeStepBlock(blocks.StructBlock):
    """One of the home page's numbered points ("The exact words", …), in both languages."""

    title_en = blocks.CharBlock(label="title (English)", max_length=200)
    title_ml = blocks.CharBlock(label="title (Malayalam)", max_length=200, required=False)
    text_en = blocks.TextBlock(label="text (English)")
    text_ml = blocks.TextBlock(label="text (Malayalam)", required=False)


class HeroPointBlock(blocks.StructBlock):
    """One of the short points under the home page's opening, with its small icon."""

    icon = blocks.ChoiceBlock(
        choices=[("archive", "Archive box"), ("languages", "Two languages"), ("pen", "Pen")],
        default="archive",
    )
    text_en = blocks.CharBlock(label="text (English)", max_length=100)
    text_ml = blocks.CharBlock(label="text (Malayalam)", max_length=100, required=False)
