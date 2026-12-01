"""
Fact sheets: one statement by one speaker on one date, and the truth.

A fact sheet records who said it and when, the exact quote, a one-line
summary, the rating (False, Misleading or Unsupported) and what the record
actually shows. The evidence for both sides is attached as citations: the
`StatementCitation` and `TruthCitation` models of the "evidence" app point
back here through `statement_citations` and `truth_citations`. They are used
by those names only, so this app never imports "evidence".

A repeat of an earlier statement is a fact sheet of its own whose
`repeat_of` points to the first sheet.

A fact sheet may also carry a small chart of what the record shows: its
title and note are fields here, its parts are `ChartPart` rows (see
charts.py).
"""

from django import forms
from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import Truncator
from wagtail.admin.panels import FieldPanel, FieldRowPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField
from wagtail.search import index

from ..choices import DatePrecision, Language, format_partial_date
from .charts import CHART_MAX_SQUARES
from .covers import cover_panel
from .entries import Entry, GoLivePanel


class FactSheet(Entry):
    """One statement that is false, misleading or unsupported."""

    class Rating(models.TextChoices):
        """The three ratings. A statement checked and found accurate is not recorded."""

        FALSE = "false", "False"
        MISLEADING = "misleading", "Misleading"
        UNSUPPORTED = "unsupported", "Unsupported"

    # The one-line summary of the statement, in either or both languages.
    statement_en = models.TextField(
        "statement summary (English)", blank=True, help_text="One line saying what was stated."
    )
    statement_ml = models.TextField("statement summary (Malayalam)", blank=True)
    # Blank only so that a draft can be saved without it.
    rating = models.CharField(max_length=20, choices=Rating.choices, blank=True)
    # PROTECT: a speaker that a fact sheet uses cannot be deleted.
    speaker = models.ForeignKey(
        "entries.Speaker",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="fact_sheets",
    )
    # The speaker's title at the time, which may differ from today's.
    speaker_title_en = models.CharField("speaker's title then (English)", max_length=200, blank=True)
    speaker_title_ml = models.CharField("speaker's title then (Malayalam)", max_length=200, blank=True)
    said_on = models.DateField(
        "said on",
        null=True,
        blank=True,
        help_text="If only the month or the year is known, pick any day in it and set the precision.",
    )
    said_on_precision = models.CharField(
        "precision",
        max_length=10,
        choices=DatePrecision.choices,
        default=DatePrecision.DAY,
        help_text="How much of the date is known. The rest of it is not shown.",
    )
    # The exact words, in the language they were spoken or written in.
    quote_original = models.TextField("exact quote", blank=True, help_text="Word for word, in its original language.")
    quote_language = models.CharField("language of the quote", max_length=10, choices=Language.choices, blank=True)
    quote_translation = models.TextField(
        "translation of the quote", blank=True, help_text="Into the other language. Optional."
    )
    # The finding in one line, and the full explanation of what is true.
    verdict_en = models.TextField("verdict (English)", blank=True, help_text="One line. Optional.")
    verdict_ml = models.TextField("verdict (Malayalam)", blank=True)
    # Rich text with Wagtail's full default set of formatting (the owner's
    # decision): headings, bold, italic, lists, links, images, embeds, etc.
    truth_en = RichTextField("what is true (English)", blank=True)
    truth_ml = RichTextField("what is true (Malayalam)", blank=True)
    truth_as_of = models.DateField(
        "facts checked on", null=True, blank=True, help_text="The date the explanation was last checked."
    )
    # The optional chart of what the record shows (the owner's decision of
    # 29 November 2026). Its parts are the ChartPart rows, `chart_parts`; the
    # chart is drawn only when there is at least one part.
    chart_title_en = models.CharField(
        "chart title (English)",
        max_length=200,
        blank=True,
        help_text="What the squares stand for, as a whole. For example: 14 district hospitals.",
    )
    chart_title_ml = models.CharField("chart title (Malayalam)", max_length=200, blank=True)
    chart_note_en = models.CharField(
        "chart note (English)",
        max_length=300,
        blank=True,
        help_text="A small line under the chart. For example: From sources 3 and 4, just below.",
    )
    chart_note_ml = models.CharField("chart note (Malayalam)", max_length=300, blank=True)
    # A repeat points to the first sheet (rule 5). PROTECT: a sheet that
    # others repeat cannot be deleted.
    repeat_of = models.ForeignKey(
        "self",
        verbose_name="repeat of",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="repeats",
        help_text="If this statement repeats an earlier one, choose the first fact sheet.",
    )

    # Ties the fact sheet's versions to it, so that deleting a draft that was
    # never published also deletes its versions (Wagtail's recommended set-up
    # for version history on a snippet). Wagtail itself still reads them
    # through `revisions`.
    _revisions = GenericRelation("wagtailcore.Revision", related_query_name="fact_sheet")

    # See Entry: where the ID letters and the generated slug come from.
    id_prefix_field = "fact_sheet_prefix"
    slug_source_field = "statement_en"
    slug_source_label = "English summary"

    # The add/edit form in the Wagtail admin, in order. The inline sections'
    # own fields are listed in the citation and correction models.
    panels = [
        MultiFieldPanel(
            [
                FieldPanel("statement_en"),
                FieldPanel("statement_ml"),
                FieldPanel("rating"),
            ],
            heading="Statement",
        ),
        MultiFieldPanel(
            [
                FieldPanel("speaker"),
                FieldPanel("speaker_title_en"),
                FieldPanel("speaker_title_ml"),
                # The date and its precision sit side by side.
                FieldRowPanel([FieldPanel("said_on"), FieldPanel("said_on_precision")], heading="Date of the statement"),
                FieldPanel("quote_original"),
                FieldPanel("quote_language"),
                FieldPanel("quote_translation"),
            ],
            heading="Who said it, when, and the exact words",
        ),
        InlinePanel(
            "statement_citations",
            heading="Where the statement was made",
            label="Statement citation",
            help_text="At least one is needed to publish.",
        ),
        MultiFieldPanel(
            [
                FieldPanel("verdict_en"),
                FieldPanel("verdict_ml"),
                FieldPanel("truth_en"),
                FieldPanel("truth_ml"),
                FieldPanel("truth_as_of"),
            ],
            heading="What is true",
        ),
        InlinePanel(
            "truth_citations",
            heading="Evidence for what is true",
            label="Truth citation",
            help_text="At least one is needed to publish, unless the rating is Unsupported.",
        ),
        # The optional chart, folded as it is optional. Its parts are rows
        # inside the section (see charts.ChartPart for their own fields).
        MultiFieldPanel(
            [
                FieldPanel("chart_title_en"),
                FieldPanel("chart_title_ml"),
                InlinePanel(
                    "chart_parts",
                    heading="Parts",
                    label="Chart part",
                    help_text=(
                        "Each part is a number of squares with a label. The squares are drawn in this order. "
                        f"At most {CHART_MAX_SQUARES} squares in all. Leave this empty for no chart."
                    ),
                ),
                FieldPanel("chart_note_en"),
                FieldPanel("chart_note_ml"),
            ],
            heading="Chart: what the record shows",
            classname="collapsed",
        ),
        FieldPanel("repeat_of"),
        FieldPanel("topics", widget=forms.CheckboxSelectMultiple),
        FieldPanel("slug"),
        InlinePanel("corrections", heading="Corrections", label="Correction"),
        MultiFieldPanel(
            [
                FieldPanel("retracted_on"),
                FieldPanel("retraction_reason_en"),
                FieldPanel("retraction_reason_ml"),
            ],
            heading="Retraction",
            classname="collapsed",
        ),
        cover_panel(),
        # Lets a publish be scheduled for later. It appears in Wagtail's
        # status panel, not in the form itself.
        GoLivePanel(),
    ]

    # What the admin's search box looks at. SearchField matches whole words,
    # AutocompleteField matches as you type, FilterField allows filtering.
    search_fields = [
        index.SearchField("statement_en"),
        index.SearchField("statement_ml"),
        index.AutocompleteField("statement_en"),
        index.AutocompleteField("statement_ml"),
        index.SearchField("quote_original"),
        index.SearchField("quote_translation"),
        index.FilterField("rating"),
        index.FilterField("speaker"),
        index.FilterField("live"),
    ]

    class Meta:
        verbose_name = "fact sheet"
        verbose_name_plural = "fact sheets"
        # Newest added first, as with sources.
        ordering = ["-id"]

    def __str__(self):
        """
        Shown in lists and choosers: the ID, if any, and the start of the summary.

        For example "C-12 · Pension arrears have been paid in full".
        """
        summary = self.statement_en or self.statement_ml or "(no summary yet)"
        summary = Truncator(summary).chars(80)
        if self.public_id is None:
            return summary
        return f"{self.display_id()} · {summary}"

    def said_on_display(self):
        """The date of the statement as far as it is known, for example "March 2023"."""
        return format_partial_date(self.said_on, self.said_on_precision)

    # Column heading in the admin list, and the field the column sorts by.
    said_on_display.short_description = "said on"
    said_on_display.admin_order_field = "said_on"

    def clean(self):
        """
        The rules that hold for every save, drafts included.

        Besides the shared ones (see Entry.clean): tidy the summaries, and
        rule 5 for repeats. A repeat points to the first sheet, so the sheet
        it points to may not itself be a repeat, and a sheet that others
        repeat may not become a repeat.
        """
        # Spaces alone do not count as a summary.
        self.statement_en = self.statement_en.strip()
        self.statement_ml = self.statement_ml.strip()

        errors = {}
        try:
            super().clean()
        except ValidationError as error:
            errors.update(error.message_dict)

        first = self.repeat_of
        if first is not None:
            if self.pk is not None and first.pk == self.pk:
                errors["repeat_of"] = ["A fact sheet cannot be a repeat of itself."]
            elif first.repeat_of_id is not None:
                errors["repeat_of"] = [
                    f"That fact sheet is itself a repeat. Choose the first one it repeats: {first.repeat_of}."
                ]
            elif self.pk is not None and self.repeats.exists():
                errors["repeat_of"] = [
                    "Other fact sheets are repeats of this one, so it cannot be a repeat itself."
                ]

        if errors:
            raise ValidationError(errors)

    def saving_errors(self):
        """
        Refuse, on every save, a chart with more squares than CHART_MAX_SQUARES.

        The parts are counted as they are in memory, as the form attaches
        them only after `clean` has run (see Entry.saving_errors).
        """
        errors = super().saving_errors()
        total = self.chart_total()
        if total > CHART_MAX_SQUARES:
            errors["chart_parts"] = (
                f"The chart has {total} squares in all. It can have at most {CHART_MAX_SQUARES}; "
                "use smaller numbers, for example per hundred or in percent."
            )
        return errors

    def publishing_errors(self):
        """
        Return what stops this fact sheet from being published (rule 3).

        Publishing needs the summary in at least one language, a rating, a
        speaker, a date, the exact quote and its language, a slug, and at least
        one statement citation; and at least one truth citation unless the
        rating is Unsupported. A repeat can only be published once the sheet
        it repeats has been published.

        The citations are counted as they are in memory, so this also works
        on a fact sheet that the admin form has filled in but not yet saved.
        """
        errors = super().publishing_errors()
        if not (self.statement_en.strip() or self.statement_ml.strip()):
            errors["statement_en"] = "To publish, enter the summary in English, in Malayalam, or in both."
        if not self.rating:
            errors["rating"] = "To publish, choose a rating."
        if self.speaker_id is None:
            errors["speaker"] = "To publish, choose the speaker."
        if self.said_on is None:
            errors["said_on"] = "To publish, enter the date of the statement."
        if not self.quote_original.strip():
            errors["quote_original"] = "To publish, enter the exact quote."
        if not self.quote_language:
            errors["quote_language"] = "To publish, choose the language of the quote."
        if not list(self.statement_citations.all()):
            errors["statement_citations"] = "To publish, add at least one citation for where the statement was made."
        if self.rating != self.Rating.UNSUPPORTED and not list(self.truth_citations.all()):
            errors["truth_citations"] = (
                "To publish, add at least one citation for what is true, or rate the statement Unsupported."
            )
        if self.repeat_of is not None and not self.repeat_of.live:
            errors["repeat_of"] = "To publish a repeat, first publish the fact sheet it repeats."
        return errors

    def repeat_list(self):
        """
        The fact sheets that repeat this one, as a list.

        A sheet that has not been saved yet (as in the preview of a new one)
        cannot be repeated, and gives an empty list.
        """
        if self.pk is None:
            return []
        return list(self.repeats.all())

    def contradicting_action_list(self):
        """
        The actions that link to this fact sheet as the statement they contradict.

        As with repeats, a sheet that has not been saved yet has none.
        """
        if self.pk is None:
            return []
        return list(self.contradicting_actions.all())

    def chart_part_list(self):
        """The parts of the chart, in order, as they are in memory (the preview's form included)."""
        return list(self.chart_parts.all())

    def chart_total(self):
        """The number of squares in the chart: the sum of its parts. Rows left empty count as none."""
        return sum(part.count or 0 for part in self.chart_part_list())

    # The admin's preview: the "Plain record" view is a plain page with every
    # public field, the preview used before there was a front end. The
    # default view is the public page (see Entry.get_preview_template).
    plain_preview_template = "entries/previews/fact_sheet.html"
