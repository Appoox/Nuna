"""
The chart on a fact sheet: "what the record shows", drawn as squares.

A fact sheet may carry one small chart that makes its finding visible at a
glance, for example 14 squares for 14 district hospitals: 6 filled for the
6 with a working scanner, 1 striped for the broken one and 7 outlined for
the 7 with none. The owner decided on 29 November 2026 to build it.

The chart is optional. Its title and note are fields of the fact sheet
(`chart_title_en` and so on); its parts are the `ChartPart` rows below, in
order, each a number of squares with a label and a look. The total number of
squares is the sum of the parts, and is limited to CHART_MAX_SQUARES so the
chart stays readable (see FactSheet.saving_errors).
"""

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel
from wagtail.models import Orderable

# The most squares a chart may have in total. A chart of more squares than
# this stops being readable, and a different kind of chart would be needed.
CHART_MAX_SQUARES = 100


class ChartPart(Orderable):
    """
    One part of a fact sheet's chart: a number of squares, drawn one way.

    Orderable gives the parts a fixed order inside their fact sheet, which
    can be changed in the form. The squares are drawn in that order.
    """

    class Style(models.TextChoices):
        """How the part's squares are drawn. The colours are fixed by the site's design."""

        SOLID = "solid", "Solid (dark)"
        STRIPED = "striped", "Striped (red)"
        OUTLINE = "outline", "Outline (red)"

    # ParentalKey ties the part to its fact sheet, so they are saved,
    # versioned and previewed together.
    fact_sheet = ParentalKey("entries.FactSheet", on_delete=models.CASCADE, related_name="chart_parts")
    # At least one square. Blank only so an empty row in the form gives a
    # clear message rather than a database error.
    count = models.PositiveIntegerField(
        "number of squares",
        validators=[MinValueValidator(1)],
        help_text="How many of the whole this part is, for example 6.",
    )
    # What the part stands for, shown next to its sample square.
    label_en = models.CharField(
        "label (English)", max_length=200, blank=True, help_text="For example: with a working scanner."
    )
    label_ml = models.CharField("label (Malayalam)", max_length=200, blank=True)
    style = models.CharField(max_length=10, choices=Style.choices, default=Style.SOLID)

    # The fields of one part on the fact sheet's form, in order.
    panels = [
        FieldPanel("count"),
        FieldPanel("label_en"),
        FieldPanel("label_ml"),
        FieldPanel("style"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "chart part"
        verbose_name_plural = "chart parts"
        constraints = [
            # The database itself refuses a part with no label in either
            # language, as it does for correction notes.
            models.CheckConstraint(
                condition=~(Q(label_en="") & Q(label_ml="")),
                name="entries_chartpart_has_a_label",
            ),
        ]

    def clean(self):
        """Tidy the labels and require at least one of them."""
        super().clean()
        # Remove stray spaces, so "  " does not count as a label.
        self.label_en = self.label_en.strip()
        self.label_ml = self.label_ml.strip()
        if not self.label_en and not self.label_ml:
            raise ValidationError({"label_en": "Enter the label in English, in Malayalam, or in both."})

    def __str__(self):
        """A part is shown by its number and label, for example "6 with a working scanner"."""
        return f"{self.count} {self.label_en or self.label_ml}"
