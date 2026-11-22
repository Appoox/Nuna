"""
Helpers shared by the tests of the "entries" app.

The "evidence" tests have their own copy of TemporaryMediaMixin (in
evidence/tests/test_sources.py); this one is kept separate because "entries"
never imports from "evidence", tests included.
"""

import shutil
import tempfile
from io import BytesIO

import PIL.Image
from django.contrib.auth import get_user_model
from django.core.files.images import ImageFile
from django.test import override_settings
from wagtail.images import get_image_model


class TemporaryMediaMixin:
    """
    Send uploaded files to a throw-away folder that is removed after the tests.

    Without it, test uploads would land among the real uploaded files.
    """

    @classmethod
    def setUpClass(cls):
        """Point MEDIA_ROOT at a new temporary folder for this test class."""
        media_folder = tempfile.mkdtemp()
        media_setting = override_settings(MEDIA_ROOT=media_folder)
        media_setting.enable()
        # Clean-ups run in reverse order: first restore the setting, then
        # delete the folder.
        cls.addClassCleanup(shutil.rmtree, media_folder, ignore_errors=True)
        cls.addClassCleanup(media_setting.disable)
        super().setUpClass()


def make_superuser():
    """Create and return a superuser, who may see and change everything in the admin."""
    return get_user_model().objects.create_superuser(
        username="editor", email="editor@example.com", password="not-a-real-password"
    )


def make_image(title="Cover photo"):
    """
    Create and return an image in Wagtail's image library.

    The picture is a small white PNG drawn on the spot. Use it inside a test
    class with TemporaryMediaMixin, as the file is written to disk.
    """
    picture = BytesIO()
    PIL.Image.new("RGB", (64, 48), "white").save(picture, "PNG")
    return get_image_model().objects.create(title=title, file=ImageFile(picture, name="cover.png"))
