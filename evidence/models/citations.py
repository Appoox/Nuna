"""
Citations: the link from an entry to a source, saying where in it to look.

Every citation points to one source and may say where in it the evidence is:
a page, a start and end time, a note, or the exact excerpt. One source can be
cited by any number of entries. A source that a citation uses cannot be
deleted.

Each kind of citation is edited inside the form of its entry. Fact sheets
and actions have two kinds each:

- statement citations: where a fact sheet's statement was made;
- truth citations: the evidence for what is actually true;
- action citations: the evidence of what an action did;
- contradicted citations: where a statement stored inside an action was
  made (only when the action does not link to a fact sheet).
"""

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel, FieldRowPanel
from wagtail.models import Orderable

from .sources import Source


class Citation(Orderable):
    """
    The fields and rules every kind of citation shares.

    Abstract: it has no table of its own. Each subclass adds a ParentalKey to
    its entry. Orderable gives the citations a fixed order inside their
    entry, which can be changed in the form.
    """

    # PROTECT: a source that any citation uses cannot be deleted.
    # %(class)s gives each kind of citation its own name on the source, for
    # example `source.statementcitation_set`.
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="%(class)s_set")
    # Where in the source to look. All optional.
    page = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    start_seconds = models.PositiveIntegerField(
        "from (seconds)", null=True, blank=True, help_text="For a video or recording: where the part starts, in seconds."
    )
    end_seconds = models.PositiveIntegerField(
        "to (seconds)", null=True, blank=True, help_text="Where the part ends, in seconds."
    )
    locator_note = models.CharField(
        "where to look", max_length=500, blank=True, help_text="Any other pointer, for example a paragraph or a table."
    )
    # The exact words of the source, and a translation into the other language.
    excerpt_original = models.TextField("excerpt", blank=True, help_text="Word for word, in the source's language.")
    excerpt_translation = models.TextField("translation of the excerpt", blank=True)

    # The fields of one citation on the entry's form, in order.
    panels = [
        FieldPanel("source"),
        # Page and times sit side by side.
        FieldRowPanel([FieldPanel("page"), FieldPanel("start_seconds"), FieldPanel("end_seconds")]),
        FieldPanel("locator_note"),
        FieldPanel("excerpt_original"),
        FieldPanel("excerpt_translation"),
    ]

    class Meta(Orderable.Meta):
        abstract = True

    def clean(self):
        """An end time needs a start time, and may not come before it."""
        super().clean()
        if self.end_seconds is not None:
            if self.start_seconds is None:
                raise ValidationError({"start_seconds": "Enter where the part starts, as well as where it ends."})
            if self.end_seconds < self.start_seconds:
                raise ValidationError({"end_seconds": "The end cannot come before the start."})

    def __str__(self):
        """A citation is shown by its source's title."""
        return str(self.source) if self.source_id else "Citation"

    def locator_display(self):
        """
        Where to look, in one line: for example "page 4 · 1:15–1:30 · second table".

        Times are written as minutes:seconds, or hours:minutes:seconds from
        one hour on. Parts that are not filled in are left out.
        """
        parts = []
        if self.page is not None:
            parts.append(f"page {self.page}")
        if self.start_seconds is not None:
            span = format_seconds(self.start_seconds)
            if self.end_seconds is not None:
                span += f"–{format_seconds(self.end_seconds)}"
            parts.append(span)
        if self.locator_note:
            parts.append(self.locator_note)
        return " · ".join(parts)


def format_seconds(total):
    """Write a number of seconds as m:ss, or h:mm:ss from one hour on: 75 gives "1:15"."""
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


class StatementCitation(Citation):
    """Where a fact sheet's statement was made: the speech, the post, the report."""

    # ParentalKey ties the citation to its fact sheet, so they are saved,
    # versioned and previewed together. The fact sheet is named by string, as
    # "entries" must not import "evidence".
    fact_sheet = ParentalKey("entries.FactSheet", on_delete=models.CASCADE, related_name="statement_citations")

    class Meta(Citation.Meta):
        verbose_name = "statement citation"
        verbose_name_plural = "statement citations"


class TruthCitation(Citation):
    """The evidence for what is actually true."""

    # See StatementCitation.fact_sheet.
    fact_sheet = ParentalKey("entries.FactSheet", on_delete=models.CASCADE, related_name="truth_citations")

    class Meta(Citation.Meta):
        verbose_name = "truth citation"
        verbose_name_plural = "truth citations"


class ActionCitation(Citation):
    """The evidence of an action: the order, the gazette, the news report."""

    # See StatementCitation.fact_sheet. The action is named by string, as
    # "entries" must not import "evidence".
    action = ParentalKey("entries.Action", on_delete=models.CASCADE, related_name="action_citations")

    class Meta(Citation.Meta):
        verbose_name = "action citation"
        verbose_name_plural = "action citations"


class ContradictedCitation(Citation):
    """Where a statement stored inside an action was made."""

    # See ActionCitation.action. Shown on the form as "Statement citation",
    # inside the section that stores the statement.
    action = ParentalKey("entries.Action", on_delete=models.CASCADE, related_name="contradicted_citations")

    class Meta(Citation.Meta):
        verbose_name = "contradicted statement citation"
        verbose_name_plural = "contradicted statement citations"
