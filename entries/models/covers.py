"""
Covers: the optional image, and optional video, shown with an item.

Fact sheets, sources, speakers and topics can each have a cover (actions get
one when they are built). Nothing about a cover is required: an item without
one is simply shown without it.

- The image is chosen from, or uploaded to, Wagtail's own image library,
  which makes resized copies for lists and share previews.
- The video is a file uploaded to this server. When both are set, the image
  serves as the video's still frame.
- Alt text and caption are in both languages; the credit and the link to
  where the image or video came from are not translated.

This module is in "entries" because "evidence" imports from "entries" and
not the other way round, so both apps can use it from here.
"""

from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.images import get_image_model_string


def validate_cover_video(file):
    """
    Refuse a newly uploaded cover video of the wrong type or over the size limit.

    Only a new upload is checked, as with stored files: a video that is
    already stored is never refused later because the rules changed.
    Django marks a stored file with `_committed = True`; a new upload has
    `_committed = False`, or no such marker at all before it is attached to
    a model.
    """
    if getattr(file, "_committed", False):
        return
    # The type is judged by the file name's extension, in any letter case.
    extension = Path(file.name).suffix.lower().lstrip(".")
    if extension not in settings.COVER_VIDEO_EXTENSIONS:
        allowed = ", ".join(settings.COVER_VIDEO_EXTENSIONS)
        shown = f".{extension}" if extension else "no extension"
        raise ValidationError(f"This type of file ({shown}) cannot be a cover video. Allowed: {allowed}.")
    # The same limit as stored files. 1 MB is counted as 1024 x 1024 bytes.
    if file.size > settings.STORED_FILE_MAX_MB * 1024 * 1024:
        raise ValidationError(f"The video is larger than the limit of {settings.STORED_FILE_MAX_MB} MB.")


class Cover(models.Model):
    """
    The cover fields, added to every model that inherits from this one.

    Abstract: it has no table of its own. Every field may stay empty.
    """

    # A picture from Wagtail's image library. related_name="+" means the
    # library does not get a list of the items that use each image. Deleting
    # an image from the library removes it from the covers that used it.
    cover_image = models.ForeignKey(
        get_image_model_string(),
        verbose_name="cover image",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Also used as the video's still frame when there is a cover video.",
    )
    # A video file kept on this server, in a folder for the year and month of
    # the upload, for example covers/2026/11/press_meet.mp4. Its type and
    # size are checked by validate_cover_video, above.
    cover_video = models.FileField(
        "cover video",
        upload_to="covers/%Y/%m/",
        max_length=500,
        blank=True,
        validators=[validate_cover_video],
        help_text="Optional. An MP4 or WebM file.",
    )
    # A description of the cover for screen readers and slow connections.
    cover_alt_en = models.CharField("alt text (English)", max_length=500, blank=True)
    cover_alt_ml = models.CharField("alt text (Malayalam)", max_length=500, blank=True)
    # A visible line under the cover saying what it shows.
    cover_caption_en = models.TextField("caption (English)", blank=True)
    cover_caption_ml = models.TextField("caption (Malayalam)", blank=True)
    # Who made or owns the image or video. Plain text, not translated.
    cover_credit = models.CharField(
        "credit",
        max_length=200,
        blank=True,
        help_text="Who made or owns the image or video, for example a photographer or a news outlet.",
    )
    # Long enough for real addresses, as with a source's original URL.
    cover_origin_url = models.URLField(
        "origin link",
        max_length=2000,
        blank=True,
        help_text="The web address the image or video was taken from.",
    )

    class Meta:
        abstract = True


def cover_panel():
    """
    Return the "Cover" section of an admin form.

    A function rather than one shared panel, so that each model's form gets
    its own copy. The section starts folded, because a cover is optional.
    """
    return MultiFieldPanel(
        [
            FieldPanel("cover_image"),
            FieldPanel("cover_video"),
            FieldPanel("cover_alt_en"),
            FieldPanel("cover_alt_ml"),
            FieldPanel("cover_caption_en"),
            FieldPanel("cover_caption_ml"),
            FieldPanel("cover_credit"),
            FieldPanel("cover_origin_url"),
        ],
        heading="Cover",
        classname="collapsed",
    )
