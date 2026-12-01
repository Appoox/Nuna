"""
Actions: something the government did that contradicts a statement.

An action records what was done, by whom and when, and why it matters. It
contradicts exactly one statement, in one of two ways:

- `contradicted_fact_sheet` links to the fact sheet that holds the statement;
- or the `contradicted_*` fields store the statement inside the action: who
  said it, their title then, when, and the exact words. Its citations are
  the `ContradictedCitation` rows of the "evidence" app.

Never both (refused on every save) and never neither (refused when
publishing). The evidence for the action itself is its `ActionCitation`
rows. Like fact sheets, actions use the citations by their names only, so
this app never imports "evidence".

Only contradicting actions are recorded for now. The `kind` field leaves
room to record other notable actions later.
"""

from django import forms
from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.html import strip_tags
from django.utils.text import Truncator
from wagtail.admin.panels import FieldPanel, FieldRowPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField
from wagtail.search import index

from ..choices import DatePrecision, Language, format_partial_date
from .covers import cover_panel
from .entries import Entry, GoLivePanel


def rich_text_is_empty(value):
    """
    True when a rich text field holds nothing a reader would see.

    The editor can leave an empty paragraph behind, so the tags are removed
    before looking. An embedded item or a picture with no text around it
    still counts as content.
    """
    if not value:
        return True
    if "<embed" in value or "<img" in value:
        return False
    return not strip_tags(value).strip()


class Action(Entry):
    """A government action that contradicts a statement."""

    class Kind(models.TextChoices):
        """Why the action is recorded. Only contradictions are recorded for now."""

        CONTRADICTION = "contradiction", "Contradiction"
        NOTABLE = "notable", "Notable"

    class ActionType(models.TextChoices):
        """What sort of action it was."""

        GOVERNMENT_ORDER = "government_order", "Government order"
        CABINET_DECISION = "cabinet_decision", "Cabinet decision"
        LEGISLATION = "legislation", "Legislation"
        BUDGET_SPENDING = "budget_spending", "Budget spending"
        APPOINTMENT = "appointment", "Appointment"
        REVERSAL = "reversal", "Reversal"
        OTHER = "other", "Other"

    # Always "contradiction" for now (see `clean`); shown on the form but
    # not editable.
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.CONTRADICTION)
    title_en = models.CharField("title (English)", max_length=500, blank=True)
    title_ml = models.CharField("title (Malayalam)", max_length=500, blank=True)
    # Blank only so that a draft can be saved without it.
    action_type = models.CharField("type", max_length=30, choices=ActionType.choices, blank=True)
    # Who took the action. PROTECT: a speaker that an action uses cannot be deleted.
    actor = models.ForeignKey(
        "entries.Speaker",
        verbose_name="who acted",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="actions",
    )
    acted_on = models.DateField(
        "acted on",
        null=True,
        blank=True,
        help_text="If only the month or the year is known, pick any day in it and set the precision.",
    )
    acted_on_precision = models.CharField(
        "precision",
        max_length=10,
        choices=DatePrecision.choices,
        default=DatePrecision.DAY,
        help_text="How much of the date is known. The rest of it is not shown.",
    )
    # Rich text with Wagtail's full default set of formatting, as for the
    # fact sheet explanation (the owner's decision).
    description_en = RichTextField("what was done (English)", blank=True)
    description_ml = RichTextField("what was done (Malayalam)", blank=True)
    significance_en = RichTextField("why it matters (English)", blank=True)
    significance_ml = RichTextField("why it matters (Malayalam)", blank=True)

    # --- The contradicted statement, way 1: a linked fact sheet -------------

    # PROTECT: a fact sheet that an action links to cannot be deleted.
    contradicted_fact_sheet = models.ForeignKey(
        "entries.FactSheet",
        verbose_name="fact sheet",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="contradicting_actions",
        help_text="The fact sheet of the statement this action contradicts. Leave empty to store the statement below.",
    )

    # --- The contradicted statement, way 2: stored here ---------------------

    # PROTECT, as for the actor. related_name names the actions from the
    # speaker's side: `speaker.statements_stored_in_actions`.
    contradicted_speaker = models.ForeignKey(
        "entries.Speaker",
        verbose_name="who said it",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="statements_stored_in_actions",
    )
    contradicted_speaker_title_en = models.CharField("their title then (English)", max_length=200, blank=True)
    contradicted_speaker_title_ml = models.CharField("their title then (Malayalam)", max_length=200, blank=True)
    contradicted_said_on = models.DateField(
        "said on",
        null=True,
        blank=True,
        help_text="If only the month or the year is known, pick any day in it and set the precision.",
    )
    contradicted_said_on_precision = models.CharField(
        "precision",
        max_length=10,
        choices=DatePrecision.choices,
        default=DatePrecision.DAY,
        help_text="How much of the date is known. The rest of it is not shown.",
    )
    contradicted_quote_original = models.TextField(
        "exact quote", blank=True, help_text="Word for word, in its original language."
    )
    # Optional even for publishing (the owner's decision for actions).
    contradicted_quote_language = models.CharField(
        "language of the quote", max_length=10, choices=Language.choices, blank=True
    )
    contradicted_quote_translation = models.TextField(
        "translation of the quote", blank=True, help_text="Into the other language. Optional."
    )

    # Ties the action's versions to it, so that deleting a draft that was
    # never published also deletes its versions (see FactSheet._revisions).
    _revisions = GenericRelation("wagtailcore.Revision", related_query_name="action")

    # See Entry: where the ID letters and the generated slug come from.
    id_prefix_field = "action_prefix"
    slug_source_field = "title_en"
    slug_source_label = "English title"

    # The stored statement's own fields, which must stay empty when a fact
    # sheet is linked. The date's precision is left out: it always has a value.
    STORED_STATEMENT_FIELDS = [
        "contradicted_speaker",
        "contradicted_speaker_title_en",
        "contradicted_speaker_title_ml",
        "contradicted_said_on",
        "contradicted_quote_original",
        "contradicted_quote_language",
        "contradicted_quote_translation",
    ]

    # Shown when an action has both a linked fact sheet and a stored statement.
    BOTH_MESSAGE = (
        "An action contradicts one statement: choose a fact sheet, or store the statement below, not both. "
        "Remove the fact sheet, or empty the stored statement and its citations."
    )

    # The add/edit form in the Wagtail admin, in order. The inline sections'
    # own fields are listed in the citation and correction models.
    panels = [
        MultiFieldPanel(
            [
                FieldPanel("title_en"),
                FieldPanel("title_ml"),
                FieldPanel("kind", read_only=True),
                FieldPanel("action_type"),
                FieldPanel("actor"),
                # The date and its precision sit side by side.
                FieldRowPanel([FieldPanel("acted_on"), FieldPanel("acted_on_precision")], heading="Date of the action"),
            ],
            heading="Action",
        ),
        MultiFieldPanel([FieldPanel("description_en"), FieldPanel("description_ml")], heading="What was done"),
        MultiFieldPanel([FieldPanel("significance_en"), FieldPanel("significance_ml")], heading="Why it matters"),
        InlinePanel(
            "action_citations",
            heading="Evidence of the action",
            label="Action citation",
            help_text="At least one is needed to publish.",
        ),
        # The contradicted statement: either the linked fact sheet here...
        MultiFieldPanel(
            [FieldPanel("contradicted_fact_sheet")],
            heading="The statement it contradicts: a fact sheet",
        ),
        # ...or the statement stored in the folded section below. Saving
        # refuses an action that has both.
        MultiFieldPanel(
            [
                FieldPanel("contradicted_speaker"),
                FieldPanel("contradicted_speaker_title_en"),
                FieldPanel("contradicted_speaker_title_ml"),
                FieldRowPanel(
                    [FieldPanel("contradicted_said_on"), FieldPanel("contradicted_said_on_precision")],
                    heading="Date of the statement",
                ),
                FieldPanel("contradicted_quote_original"),
                FieldPanel("contradicted_quote_language"),
                FieldPanel("contradicted_quote_translation"),
                InlinePanel(
                    "contradicted_citations",
                    heading="Where the statement was made",
                    label="Statement citation",
                    help_text="At least one is needed to publish an action with a stored statement.",
                ),
            ],
            heading="Or: the statement, stored here",
            help_text="Only when the statement has no fact sheet. Leave this empty if a fact sheet is chosen above.",
            classname="collapsed",
        ),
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
        # Lets a publish be scheduled for later (see GoLivePanel).
        GoLivePanel(),
    ]

    # What the admin's search box looks at (see FactSheet.search_fields).
    search_fields = [
        index.SearchField("title_en"),
        index.SearchField("title_ml"),
        index.AutocompleteField("title_en"),
        index.AutocompleteField("title_ml"),
        index.SearchField("contradicted_quote_original"),
        index.FilterField("action_type"),
        index.FilterField("actor"),
        index.FilterField("live"),
    ]

    class Meta:
        verbose_name = "action"
        verbose_name_plural = "actions"
        # Newest added first, as with fact sheets and sources.
        ordering = ["-id"]

    def __str__(self):
        """
        Shown in lists and choosers: the ID, if any, and the start of the title.

        For example "A-3 · Pension arrears scheme withdrawn".
        """
        title = Truncator(self.title_en or self.title_ml or "(no title yet)").chars(80)
        if self.public_id is None:
            return title
        return f"{self.display_id()} · {title}"

    def acted_on_display(self):
        """The date of the action as far as it is known, for example "March 2023"."""
        return format_partial_date(self.acted_on, self.acted_on_precision)

    # Column heading in the admin list, and the field the column sorts by.
    acted_on_display.short_description = "acted on"
    acted_on_display.admin_order_field = "acted_on"

    def contradicted_said_on_display(self):
        """The date of the stored statement as far as it is known."""
        return format_partial_date(self.contradicted_said_on, self.contradicted_said_on_precision)

    def contradicts_display(self):
        """For the admin list: the linked fact sheet's ID, or "Stored statement"."""
        if self.contradicted_fact_sheet_id is not None:
            return self.contradicted_fact_sheet.display_id() or "Unpublished fact sheet"
        if self.stored_statement_fields_filled():
            return "Stored statement"
        return ""

    # Column heading in the admin list.
    contradicts_display.short_description = "contradicts"

    # --- The contradicted statement -----------------------------------------

    def stored_statement_fields_filled(self):
        """The names of the stored statement's fields that hold something."""
        filled = []
        for name in self.STORED_STATEMENT_FIELDS:
            field = self._meta.get_field(name)
            value = getattr(self, field.attname)
            if value not in (None, ""):
                filled.append(name)
        return filled

    def has_stored_statement(self):
        """True when any part of a stored statement is filled in, its citations included."""
        return bool(self.stored_statement_fields_filled() or list(self.contradicted_citations.all()))

    # --- Validation ---------------------------------------------------------

    def clean(self):
        """
        The rules that hold for every save, drafts included.

        Besides the shared ones (see Entry.clean): tidy the titles, keep the
        kind at "contradiction", and refuse a linked fact sheet together with
        a stored statement. The stored statement's citations are checked in
        `saving_errors`, as the form only attaches them later.
        """
        # Spaces alone do not count as a title.
        self.title_en = self.title_en.strip()
        self.title_ml = self.title_ml.strip()

        errors = {}
        try:
            super().clean()
        except ValidationError as error:
            errors.update(error.message_dict)

        if self.kind != self.Kind.CONTRADICTION:
            errors["kind"] = ["Only actions that contradict a statement can be recorded for now."]

        if self.contradicted_fact_sheet_id is not None and self.stored_statement_fields_filled():
            errors["contradicted_fact_sheet"] = [self.BOTH_MESSAGE]

        if errors:
            raise ValidationError(errors)

    def saving_errors(self):
        """
        Refuse, on every save, a linked fact sheet together with citations for a stored statement.

        The stored statement's other fields are checked in `clean`.
        """
        errors = super().saving_errors()
        if self.contradicted_fact_sheet_id is not None and list(self.contradicted_citations.all()):
            errors["contradicted_citations"] = self.BOTH_MESSAGE
        return errors

    def publishing_errors(self):
        """
        Return what stops this action from being published (rule 4).

        Publishing needs a title and a description in at least one language,
        a date, a type, who acted, why it matters, a slug and at least one
        citation for the action. And the contradicted statement: a linked
        fact sheet that has been published, or a stored statement with its
        speaker, date, exact quote and at least one citation. The stored
        quote's language, the speaker's title and the translation are
        optional.
        """
        errors = super().publishing_errors()
        if not (self.title_en or self.title_ml):
            errors["title_en"] = "To publish, enter the title in English, in Malayalam, or in both."
        if rich_text_is_empty(self.description_en) and rich_text_is_empty(self.description_ml):
            errors["description_en"] = "To publish, describe what was done, in English, in Malayalam, or in both."
        if self.acted_on is None:
            errors["acted_on"] = "To publish, enter the date of the action."
        if not self.action_type:
            errors["action_type"] = "To publish, choose the type of action."
        if self.actor_id is None:
            errors["actor"] = "To publish, choose who acted."
        if rich_text_is_empty(self.significance_en) and rich_text_is_empty(self.significance_ml):
            errors["significance_en"] = "To publish, say why it matters, in English, in Malayalam, or in both."
        if not list(self.action_citations.all()):
            errors["action_citations"] = "To publish, add at least one citation for the action."

        if self.contradicted_fact_sheet_id is not None:
            if not self.contradicted_fact_sheet.live:
                errors["contradicted_fact_sheet"] = (
                    "To publish, first publish the fact sheet this action contradicts."
                )
        elif self.has_stored_statement():
            if self.contradicted_speaker_id is None:
                errors["contradicted_speaker"] = "To publish, choose who made the stored statement."
            if self.contradicted_said_on is None:
                errors["contradicted_said_on"] = "To publish, enter the date of the stored statement."
            if not self.contradicted_quote_original.strip():
                errors["contradicted_quote_original"] = "To publish, enter the exact words of the stored statement."
            if not list(self.contradicted_citations.all()):
                errors["contradicted_citations"] = (
                    "To publish, add at least one citation for where the stored statement was made."
                )
        else:
            errors["contradicted_fact_sheet"] = (
                "To publish, choose the fact sheet of the statement this action contradicts, "
                "or store the statement in the section below it."
            )
        return errors

    # The admin's preview: the "Plain record" view is a plain page with every
    # public field, the preview used before there was a front end. The
    # default view is the public page (see Entry.get_preview_template).
    plain_preview_template = "entries/previews/action.html"
