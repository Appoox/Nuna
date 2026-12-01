"""
What fact sheets and actions have in common: the abstract `Entry` model.

An entry is drafted, previewed and published in the Wagtail admin, and keeps
a version history. Its rules, from the specification:

- It gets a public number the first time it is published, and from then on
  is known by an ID such as C-123 (rule 1). Drafts have no number.
- Once published it is never deleted, unpublished or set to expire.
  Withdrawing it means retracting it: a date and a reason, and the entry
  stays public with a notice (rule 2).
- Drafts may be saved with anything missing. Publishing checks that the
  entry is complete (rules 3 and 4, see `publishing_errors`). A few checks
  hold for every save, drafts included (see `clean` and `saving_errors`).
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.db.models import Max
from django.utils.text import slugify
from modelcluster.fields import ParentalManyToManyField
from modelcluster.models import ClusterableModel
from wagtail.admin.panels import PublishingPanel
from wagtail.models import DraftStateMixin, PreviewableMixin, RevisionMixin
from wagtail.search import index

from ..previews import public_page_for
from .covers import Cover
from .public_ids import PublicIdSettings


class GoLivePanel(PublishingPanel):
    """
    Wagtail's publishing-schedule panel with "go live" only.

    Scheduling a future publish stays possible. The "expiry" date is left
    out, because an entry must never go offline by itself (rule 2).
    """

    def __init__(self, **kwargs):
        """Build Wagtail's panel, then drop its expiry field."""
        super().__init__(**kwargs)
        self.children = [child for child in self.children if child.field_name != "expire_at"]


class Entry(DraftStateMixin, RevisionMixin, PreviewableMixin, Cover, index.Indexed, ClusterableModel):
    """
    The fields and rules shared by fact sheets and actions.

    Abstract: it has no table of its own. The mixins come from Wagtail:
    DraftStateMixin gives drafts and publishing, RevisionMixin the version
    history, PreviewableMixin the preview button. ClusterableModel lets the
    citations and corrections be edited, saved and versioned together with
    the entry. Cover adds the optional image and video.
    """

    # The number in the public ID. Assigned by `save` the first time the
    # entry goes live, never typed in, never changed afterwards. Unique within
    # each kind of entry, so fact sheets and actions count separately.
    public_id = models.PositiveIntegerField("public number", null=True, blank=True, unique=True, editable=False)
    # The English text part of the page's address, /C-142/<slug>/ (decided
    # 29 November 2026). The address also holds the ID, which is what finds
    # the entry, so the slug does not have to be unique, and an old slug
    # still leads to the page. When left empty it is filled in from the
    # English summary of a fact sheet, or the English title of an action
    # (see `clean`).
    slug = models.SlugField(
        max_length=100,
        blank=True,
        help_text=(
            "Lower-case English words joined by hyphens, for the page's address, after its ID. "
            "Filled in from the English summary or title when left empty; you can change it at any time. "
            "Needed to publish."
        ),
    )
    # ParentalManyToManyField keeps the chosen topics with the draft and its
    # versions, like the inline citations. %(class)s gives each kind of entry
    # its own name on the topic, for example `topic.factsheet_set`.
    topics = ParentalManyToManyField("entries.Topic", blank=True, related_name="%(class)s_set")
    # Retraction (rule 2): both a date and a reason in at least one language.
    retracted_on = models.DateField(
        "retracted on",
        null=True,
        blank=True,
        help_text="Retracting keeps the entry public, with a notice. A published entry is never deleted.",
    )
    retraction_reason_en = models.TextField("reason for the retraction (English)", blank=True)
    retraction_reason_ml = models.TextField("reason for the retraction (Malayalam)", blank=True)

    # Set by each subclass: the field of PublicIdSettings that holds the
    # letters of its IDs, for example "fact_sheet_prefix".
    id_prefix_field = None

    # Set by each subclass: the field the slug is made from when it is empty,
    # and what that field is called in messages, for example "English summary".
    slug_source_field = None
    slug_source_label = None

    # Set by each subclass: the template of the "Plain record" view of the
    # admin's preview (see `get_preview_template`).
    plain_preview_template = None

    # The two views of the admin's preview, as (name, label) pairs. The
    # public page comes first, so it is the one the preview opens with.
    # See entries/previews.py.
    preview_modes = [("", "Public page"), ("plain", "Plain record")]

    class Meta:
        abstract = True

    # --- Public ID ---------------------------------------------------------

    def display_id(self):
        """
        The public ID, for example "C-123". A draft that was never published
        has no number, and gives an empty string.
        """
        if self.public_id is None:
            return ""
        prefix = getattr(PublicIdSettings.load(), self.id_prefix_field)
        return f"{prefix}-{self.public_id}"

    # Column heading in the admin list.
    display_id.short_description = "ID"

    @classmethod
    def next_public_id(cls):
        """
        The number the next entry of this kind gets when it is first published.

        One more than the highest number given so far, so numbers are never
        reused. There is one editor, so two entries are not published at the
        same moment; the unique constraint on `public_id` refuses a duplicate
        if that ever happens.
        """
        highest = cls.objects.aggregate(highest=Max("public_id"))["highest"]
        return (highest or 0) + 1

    def save(self, *args, **kwargs):
        """Give the entry its public number the first time it is saved as live."""
        if self.live and self.public_id is None:
            # A copy of the entry built from an old version may not know the
            # number the entry already has, so the stored row is asked first.
            stored = None
            if self.pk is not None:
                stored = type(self).objects.filter(pk=self.pk).values_list("public_id", flat=True).first()
            self.public_id = stored if stored is not None else self.next_public_id()
            # A save limited to some fields must also write the new number.
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "public_id"}
        super().save(*args, **kwargs)

    def with_content_json(self, content):
        """
        Rebuild the entry from a stored version, keeping its public number.

        Wagtail calls this when it publishes or shows an older version. A
        version saved before the first publish holds no number, so without
        this the entry would get a new number every time such a version was
        published. Wagtail keeps `live` and the publication dates the same way.
        """
        obj = super().with_content_json(content)
        obj.public_id = self.public_id
        return obj

    # --- Never unpublished (rule 2) -----------------------------------------

    def unpublish(self, *args, **kwargs):
        """
        Refuse: a published entry stays public. Retract it instead.

        The admin's Unpublish button and screen are removed as well (see
        entries/wagtail_hooks.py); this stops any other code from doing it.
        """
        raise PermissionDenied(f"A published {self._meta.verbose_name} cannot be unpublished. Retract it instead.")

    # --- Validation ---------------------------------------------------------

    def clean(self):
        """
        The rules that hold for every save, drafts included.

        - No expiry date: an entry cannot be scheduled to go offline.
        - A retraction needs both its date and a reason.
        - An empty slug is filled in from the English text.
        """
        super().clean()
        errors = {}

        # Wagtail's scheduled expiry would take a published entry offline.
        # The admin form does not offer it; this refuses it anyway.
        if self.expire_at:
            errors["expire_at"] = "An entry cannot expire. Retract it instead."

        # Spaces alone do not count as a reason.
        self.retraction_reason_en = self.retraction_reason_en.strip()
        self.retraction_reason_ml = self.retraction_reason_ml.strip()
        has_reason = bool(self.retraction_reason_en or self.retraction_reason_ml)
        if self.retracted_on and not has_reason:
            errors["retraction_reason_en"] = "Enter the reason for the retraction in English, in Malayalam, or in both."
        elif has_reason and not self.retracted_on:
            errors["retracted_on"] = "Enter the date of the retraction, or remove the reason."

        if not self.slug:
            self.slug = self.slug_from_text(getattr(self, self.slug_source_field))

        if errors:
            raise ValidationError(errors)

    @classmethod
    def slug_from_text(cls, text):
        """
        Make a slug from English text: lower case, hyphens, only a-z and 0-9.

        It is cut at a whole word to fit the field. Malayalam letters are
        dropped (the slug is English), so Malayalam text alone gives "".
        """
        slug = slugify(text or "")
        limit = cls._meta.get_field("slug").max_length
        if len(slug) > limit:
            # Cut at the last hyphen that fits, so no word is broken.
            slug = slug[: limit + 1].rsplit("-", 1)[0]
        return slug

    def saving_errors(self):
        """
        Return what stops this entry from being saved at all, by field name.

        For rules that `clean` cannot check because they involve the inline
        rows (citations and the like), which the admin form only attaches to
        the entry after `clean` has run. The admin runs this on every save,
        drafts included. None by default; each kind of entry may add some.
        """
        return {}

    def publishing_errors(self):
        """
        Return what stops this entry from being published, by field name.

        Each kind of entry adds its own checks (rules 3 and 4). The result is
        an empty dictionary when the entry may be published. Drafts never
        need any of this.
        """
        errors = {}
        # The owner's decision: publishing needs a slug.
        if not self.slug:
            errors["slug"] = (
                f"To publish, enter a slug (it is filled in for you when there is an {self.slug_source_label})."
            )
        return errors

    def validate_publishable(self):
        """Raise ValidationError listing every reason the entry cannot be published yet."""
        errors = self.publishing_errors()
        if errors:
            raise ValidationError(errors)

    # --- The admin's preview ------------------------------------------------

    def get_preview_template(self, request, mode_name):
        """
        The template of the admin's preview.

        The "Plain record" view, or any view while no public page is
        registered for this kind of entry, uses the plain template. The
        default view uses the public page's own template, which belongs to
        the "website" app (see entries/previews.py).
        """
        page = public_page_for(type(self))
        if mode_name == "plain" or page is None:
            return self.plain_preview_template
        return page.template

    def get_preview_context(self, request, mode_name):
        """
        What the preview's template is given.

        Wagtail's own context holds the entry as `object`. The public page
        adds whatever its template needs, worked out by the "website" app
        from the entry as it stands in the form.
        """
        context = super().get_preview_context(request, mode_name)
        page = public_page_for(type(self))
        if mode_name != "plain" and page is not None:
            context.update(page.context(self, request))
        return context

    # --- Shown in lists -----------------------------------------------------

    def is_retracted(self):
        """True when the entry has been retracted (it stays public, with a notice)."""
        return self.retracted_on is not None

    def retraction_display(self):
        """For the admin list: "Retracted" for a retracted entry, otherwise nothing."""
        return "Retracted" if self.is_retracted() else ""

    # Column heading in the admin list.
    retraction_display.short_description = "retraction"
