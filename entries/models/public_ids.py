"""
The letters that public IDs start with, set in the admin.

A published fact sheet is known by an ID such as C-123, and a published
action by one such as A-45: a letter (or a few letters), a hyphen and a
number. The number is assigned when the entry is first published (see
entries.Entry). The letters are stored here, once for the whole site, and
each can be changed in the admin until the first entry of its kind is
published. After that it is locked, because changing it would change every
published ID and break the citations that already use them.
"""

from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from wagtail.admin.panels import FieldPanel
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting

# One to five capital letters, A to Z.
prefix_validator = RegexValidator(r"^[A-Z]{1,5}$", "Use one to five capital letters, A to Z.")


# register_setting gives the model an edit screen in the admin. Its menu
# item is moved from Wagtail's "Settings" menu to the main menu in
# entries/wagtail_hooks.py, as every model has its own main-menu item.
@register_setting(icon="clipboard-list")
class PublicIdSettings(BaseGenericSetting):
    """
    The site-wide letters of the public IDs. There is only ever one row.

    BaseGenericSetting is Wagtail's base for a setting that is the same for
    the whole site (rather than one per site): `PublicIdSettings.load()`
    returns the single row, creating it with the defaults the first time.
    """

    fact_sheet_prefix = models.CharField(
        "fact sheet letters",
        max_length=5,
        default="C",
        validators=[prefix_validator],
        help_text=(
            "The letters fact sheet IDs start with, as in C-123. "
            "They cannot be changed once the first fact sheet has been published."
        ),
    )
    action_prefix = models.CharField(
        "action letters",
        max_length=5,
        default="A",
        validators=[prefix_validator],
        help_text=(
            "The letters action IDs start with, as in A-45. "
            "They cannot be changed once the first action has been published."
        ),
    )

    # Which letters belong to which kind of entry: the field here, the model
    # (by name, see `clean`) and how one entry of the kind is called in messages.
    PREFIXES = [
        ("fact_sheet_prefix", "FactSheet", "A fact sheet"),
        ("action_prefix", "Action", "An action"),
    ]

    # The fields shown on the edit screen, in order.
    panels = [
        FieldPanel("fact_sheet_prefix"),
        FieldPanel("action_prefix"),
    ]

    class Meta:
        verbose_name = "public IDs"
        verbose_name_plural = "public IDs"

    def __str__(self):
        """Shown as the screen's subject in the admin."""
        return "Public IDs"

    def clean(self):
        """
        Check the letters.

        - Fact sheets and actions need different letters, or C-1 could mean
          either.
        - A kind's letters cannot change once an entry of that kind has a
          public ID.
        """
        super().clean()
        errors = {}
        if self.fact_sheet_prefix and self.fact_sheet_prefix == self.action_prefix:
            errors["action_prefix"] = "Use different letters for fact sheets and actions."

        # The letters as they are stored now. A row that has never been
        # saved has nothing to compare with.
        stored = type(self).objects.filter(pk=self.pk).first() if self.pk else None
        if stored is not None:
            for field_name, model_name, one_entry in self.PREFIXES:
                old = getattr(stored, field_name)
                if old == getattr(self, field_name):
                    continue
                # Looked up by name: this module is imported before the
                # entry models are defined, so it cannot import them.
                model = apps.get_model("entries", model_name)
                if model.objects.filter(public_id__isnull=False).exists():
                    errors[field_name] = (
                        f"{one_entry} has already been published as {old}-…, so these letters can no longer be changed."
                    )

        if errors:
            raise ValidationError(errors)
