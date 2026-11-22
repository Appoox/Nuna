"""Tests for covers: the optional image and video of speakers, topics and fact sheets."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from entries.models import FactSheet, Speaker, Topic
from entries.models.covers import validate_cover_video

from .utils import TemporaryMediaMixin, make_image, make_superuser

# The contents of a pretend video. Only its bytes matter, not its format.
VIDEO_BYTES = b"pretend video for the tests"

# The names of every cover field, in the order the form shows them.
COVER_FIELDS = [
    "cover_image",
    "cover_video",
    "cover_alt_en",
    "cover_alt_ml",
    "cover_caption_en",
    "cover_caption_ml",
    "cover_credit",
    "cover_origin_url",
]


def video(name="clip.mp4", content=VIDEO_BYTES):
    """Return a video file as the browser would send it in an upload."""
    return SimpleUploadedFile(name, content)


class CoverFieldTests(TestCase):
    """Every model with a cover has the same fields, and none of them is required."""

    def test_models_with_a_cover_have_every_cover_field(self):
        """Speakers, topics and fact sheets all carry the eight cover fields."""
        for model in (Speaker, Topic, FactSheet):
            names = [field.name for field in model._meta.get_fields()]
            for field_name in COVER_FIELDS:
                with self.subTest(model=model.__name__, field=field_name):
                    self.assertIn(field_name, names)

    def test_cover_is_optional(self):
        """A speaker and a topic with only a name, and an empty draft, pass validation."""
        Speaker(name_en="Finance Department").full_clean()
        Topic(name_en="Health").full_clean()
        FactSheet().full_clean()

    def test_video_types_are_mp4_and_webm(self):
        """The agreed list of cover video types."""
        self.assertEqual(settings.COVER_VIDEO_EXTENSIONS, ["mp4", "webm"])


class CoverVideoRuleTests(TestCase):
    """What a newly uploaded cover video may be. Nothing is saved to disk here."""

    def test_allowed_types_pass_in_any_letter_case(self):
        """MP4 and WebM files are accepted, with small or capital letters."""
        for name in ("clip.mp4", "CLIP.MP4", "clip.webm", "Clip.WebM"):
            with self.subTest(name=name):
                validate_cover_video(video(name))

    def test_other_types_are_refused(self):
        """Other video types, other files and files without an extension are refused."""
        for name in ("clip.mov", "clip.mkv", "photo.jpg", "program.exe", "noextension"):
            with self.subTest(name=name), self.assertRaises(ValidationError) as caught:
                validate_cover_video(video(name))
            self.assertIn("cannot be a cover video", caught.exception.messages[0])

    @override_settings(STORED_FILE_MAX_MB=1)
    def test_video_over_the_size_limit_is_refused(self):
        """The stored-file limit applies: exactly 1 MB passes, one byte more is refused."""
        one_megabyte = 1024 * 1024
        validate_cover_video(video(content=b"x" * one_megabyte))
        with self.assertRaises(ValidationError) as caught:
            validate_cover_video(video(content=b"x" * (one_megabyte + 1)))
        self.assertEqual(caught.exception.messages, ["The video is larger than the limit of 1 MB."])

    def test_wrong_type_is_reported_on_the_video_field(self):
        """Validating a speaker with a .mov cover video puts the error on cover_video."""
        speaker = Speaker(name_en="Finance Department", cover_video=video("clip.mov"))
        with self.assertRaises(ValidationError) as caught:
            speaker.full_clean()
        self.assertIn("cover_video", caught.exception.message_dict)


class StoredCoverTests(TemporaryMediaMixin, TestCase):
    """Covers that are actually written to disk."""

    def test_video_keeps_its_name_in_a_dated_folder(self):
        """The video goes to covers/<year>/<month>/ under its own name."""
        speaker = Speaker.objects.create(name_en="Finance Department", cover_video=video("press_meet.mp4"))
        self.assertRegex(speaker.cover_video.name, r"^covers/\d{4}/\d{2}/press_meet\.mp4$")

    def test_stored_video_is_not_refused_when_the_rules_change(self):
        """A video already stored stays valid even if its type is later taken off the list."""
        speaker = Speaker.objects.create(name_en="Finance Department", cover_video=video())
        speaker = Speaker.objects.get(pk=speaker.pk)
        with override_settings(COVER_VIDEO_EXTENSIONS=["webm"], STORED_FILE_MAX_MB=0):
            speaker.full_clean()

    def test_deleting_the_image_removes_it_from_the_cover(self):
        """Deleting an image from Wagtail's library leaves the topic, without a cover image."""
        image = make_image()
        topic = Topic.objects.create(name_en="Health", cover_image=image)
        image.delete()
        topic.refresh_from_db()
        self.assertIsNone(topic.cover_image)


class CoverAdminTests(TemporaryMediaMixin, TestCase):
    """The cover section of the admin forms, used as a superuser."""

    def setUp(self):
        """Log in as a superuser."""
        self.client.force_login(make_superuser())

    def test_forms_have_a_cover_section(self):
        """The add screens of speakers, topics and fact sheets offer the cover fields."""
        for url_name in (
            "wagtailsnippets_entries_speaker:add",
            "wagtailsnippets_entries_topic:add",
            "wagtailsnippets_entries_factsheet:add",
        ):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Cover")
                for field_name in COVER_FIELDS:
                    self.assertContains(response, f'name="{field_name}"')

    def test_speaker_can_be_saved_with_a_full_cover(self):
        """Every cover field typed into the speaker form is stored."""
        image = make_image()
        response = self.client.post(
            reverse("wagtailsnippets_entries_speaker:add"),
            {
                "kind": "person",
                "name_en": "A minister",
                "name_ml": "",
                "cover_image": image.pk,
                "cover_video": video("speech.webm"),
                "cover_alt_en": "The minister at a lectern",
                "cover_alt_ml": "പ്രസംഗപീഠത്തിൽ മന്ത്രി",
                "cover_caption_en": "At the budget speech",
                "cover_caption_ml": "ബജറ്റ് പ്രസംഗത്തിൽ",
                "cover_credit": "Kerala Daily",
                "cover_origin_url": "https://news.example.org/photo",
            },
        )
        self.assertRedirects(response, reverse("wagtailsnippets_entries_speaker:list"))
        speaker = Speaker.objects.get()
        self.assertEqual(speaker.cover_image, image)
        self.assertTrue(speaker.cover_video.name.endswith("/speech.webm"))
        self.assertEqual(speaker.cover_alt_ml, "പ്രസംഗപീഠത്തിൽ മന്ത്രി")
        self.assertEqual(speaker.cover_credit, "Kerala Daily")
        self.assertEqual(speaker.cover_origin_url, "https://news.example.org/photo")

    def test_speaker_form_refuses_a_video_of_the_wrong_type(self):
        """A .mov cover video shows an error and saves nothing."""
        response = self.client.post(
            reverse("wagtailsnippets_entries_speaker:add"),
            {"kind": "person", "name_en": "A minister", "name_ml": "", "cover_video": video("speech.mov")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This type of file (.mov) cannot be a cover video.")
        self.assertEqual(Speaker.objects.count(), 0)
