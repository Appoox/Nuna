"""
The public corrections log of fact sheets and actions.

Each entry carries a dated list of corrections, clarifications and updates
that readers can see. It is separate from Wagtail's version history, which
is internal and records every saved change.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel
from wagtail.models import Orderable

from ..choices import DatePrecision, format_partial_date


class Correction(Orderable):
    """
    One dated note in an entry's public corrections log.

    Abstract: it has no table of its own. Each kind of entry has its own
    subclass, with a ParentalKey to that entry. Orderable gives the notes a
    fixed order inside their entry, which can be changed in the form.
    """

    class Kind(models.TextChoices):
        """What sort of change the note records."""

        CORRECTION = "correction", "Correction"
        CLARIFICATION = "clarification", "Clarification"
        UPDATE = "update", "Update"

    # Starts as today's date in Indian time; change it if needed.
    corrected_on = models.DateField("date", default=timezone.localdate)
    # No default: the kind has to be chosen for every note.
    kind = models.CharField(max_length=20, choices=Kind.choices)
    note_en = models.TextField("note (English)", blank=True)
    note_ml = models.TextField("note (Malayalam)", blank=True)

    # The fields of one note on the entry's form, in order.
    panels = [
        FieldPanel("corrected_on"),
        FieldPanel("kind"),
        FieldPanel("note_en"),
        FieldPanel("note_ml"),
    ]

    class Meta(Orderable.Meta):
        abstract = True
        constraints = [
            # The database itself refuses a note with no text in either
            # language, as it does for names (see lookups.BilingualName).
            models.CheckConstraint(
                condition=~(Q(note_en="") & Q(note_ml="")),
                name="%(app_label)s_%(class)s_has_a_note",
            ),
        ]

    def clean(self):
        """Tidy the notes and require at least one of them."""
        super().clean()
        # Remove stray spaces, so "  " does not count as a note.
        self.note_en = self.note_en.strip()
        self.note_ml = self.note_ml.strip()
        if not self.note_en and not self.note_ml:
            raise ValidationError({"note_en": "Enter the note in English, in Malayalam, or in both."})

    def __str__(self):
        """A note is shown by its kind and date, for example "Correction, 5 March 2026"."""
        if not self.corrected_on:
            return self.get_kind_display()
        return f"{self.get_kind_display()}, {format_partial_date(self.corrected_on, DatePrecision.DAY)}"


class FactSheetCorrection(Correction):
    """A note in a fact sheet's corrections log."""

    # ParentalKey ties the note to its fact sheet and lets both be saved,
    # versioned and previewed together. Deleting a never-published draft
    # deletes its notes; published fact sheets cannot be deleted.
    fact_sheet = ParentalKey("entries.FactSheet", on_delete=models.CASCADE, related_name="corrections")

    class Meta(Correction.Meta):
        verbose_name = "correction"
        verbose_name_plural = "corrections"


class ActionCorrection(Correction):
    """A note in an action's corrections log."""

    # See FactSheetCorrection.fact_sheet.
    action = ParentalKey("entries.Action", on_delete=models.CASCADE, related_name="corrections")

    class Meta(Correction.Meta):
        verbose_name = "correction"
        verbose_name_plural = "corrections"
