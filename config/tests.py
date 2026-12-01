"""
Smoke tests for the project scaffold.

They prove that Django and Wagtail start, that the database works and that
the main routes answer. Run them with `python manage.py test`.

Since patch 0010 they also cover production's settings (ProductionSettingsTests)
and its static files (StaticFilesTests): the switches compose.prod.yaml sets,
read the way config/settings.py reads them.
"""

import os
import runpy
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

# config/settings.py, run afresh in ProductionSettingsTests.
SETTINGS_FILE = Path(__file__).resolve().parent / "settings.py"

# What every run of the settings needs, whatever else is set.
REQUIRED = {
    "DJANGO_SECRET_KEY": "test-only-key",
    "DJANGO_ALLOWED_HOSTS": "nunayugam.com",
    "POSTGRES_DB": "x",
    "POSTGRES_USER": "x",
    "POSTGRES_PASSWORD": "x",
}

# What compose.prod.yaml sets for web and worker.
PRODUCTION = {
    "DJANGO_DEBUG": "false",
    "DJANGO_BEHIND_PROXY": "true",
    "DJANGO_SECURE_COOKIES": "true",
    "DJANGO_STATIC_MANIFEST": "true",
}


class ScaffoldSmokeTests(TestCase):
    """The basics every later change relies on."""

    def test_admin_login_page_loads(self):
        """The Wagtail admin login page is served."""
        response = self.client.get(reverse("wagtailadmin_login"))
        self.assertEqual(response.status_code, 200)

    def test_admin_requires_login(self):
        """An anonymous visitor to the admin is sent to the login page."""
        response = self.client.get(reverse("wagtailadmin_home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("wagtailadmin_login"), response["Location"])

    def test_superuser_can_open_admin(self):
        """A superuser can log in and see the admin dashboard."""
        user = get_user_model().objects.create_superuser(
            username="editor", email="editor@example.com", password="not-a-real-password"
        )
        self.client.force_login(user)
        response = self.client.get(reverse("wagtailadmin_home"))
        self.assertEqual(response.status_code, 200)

    def test_public_root_is_served(self):
        """The public root address answers with Wagtail's default welcome page."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)


def read_settings(**environment):
    """
    Run config/settings.py with exactly these environment variables (and the
    required ones), and return what it defines.
    """
    names = set(PRODUCTION) | set(REQUIRED)
    clean = {key: value for key, value in os.environ.items() if key not in names}
    with mock.patch.dict(os.environ, {**clean, **REQUIRED, **environment}, clear=True):
        return runpy.run_path(str(SETTINGS_FILE))


class ProductionSettingsTests(SimpleTestCase):
    """The switches for production, on in compose.prod.yaml and off by default."""

    def test_production_switches(self):
        """Behind Caddy: the forwarded HTTPS header is trusted, cookies are secure, static files hashed."""
        values = read_settings(**PRODUCTION)
        self.assertFalse(values["DEBUG"])
        self.assertEqual(values["SECURE_PROXY_SSL_HEADER"], ("HTTP_X_FORWARDED_PROTO", "https"))
        self.assertTrue(values["SESSION_COOKIE_SECURE"])
        self.assertTrue(values["CSRF_COOKIE_SECURE"])
        self.assertEqual(
            values["STORAGES"]["staticfiles"]["BACKEND"], "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )

    def test_development_defaults(self):
        """Without the switches: no trusted header, plain cookies, plain static files."""
        values = read_settings()
        self.assertNotIn("SECURE_PROXY_SSL_HEADER", values)
        self.assertFalse(values["SESSION_COOKIE_SECURE"])
        self.assertEqual(
            values["STORAGES"]["staticfiles"]["BACKEND"], "django.contrib.staticfiles.storage.StaticFilesStorage"
        )

    def test_whitenoise_comes_before_analytics(self):
        """Static files are answered before analytics sees the request."""
        middleware = settings.MIDDLEWARE
        self.assertEqual(middleware.index("whitenoise.middleware.WhiteNoiseMiddleware"), 1)
        self.assertLess(
            middleware.index("whitenoise.middleware.WhiteNoiseMiddleware"),
            middleware.index("analytics.middleware.AnalyticsMiddleware"),
        )

    def test_no_email_and_no_reset_link(self):
        """The site sends no email (decided 1 December 2026), in production and development alike."""
        # Read from the settings file itself: Django's test runner replaces
        # the email backend while tests run.
        for values in (read_settings(**PRODUCTION), read_settings()):
            self.assertFalse(values["WAGTAIL_PASSWORD_RESET_ENABLED"])
            self.assertEqual(values["EMAIL_BACKEND"], "django.core.mail.backends.dummy.EmailBackend")


class StaticFilesTests(SimpleTestCase):
    """
    The static files collect with production's storage: every file a
    stylesheet points at (the fonts) must exist, or collectstatic, and with
    it the web container's start, would fail.
    """

    def test_collectstatic_with_hashed_compressed_files(self):
        """Every file is collected, hashed and compressed; the stylesheet's fonts are found."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        storages = {
            **settings.STORAGES,
            "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
        }
        with override_settings(STATIC_ROOT=folder, STORAGES=storages):
            call_command("collectstatic", interactive=False, verbosity=0)
            css = staticfiles_storage.stored_name("website/site.css")
        self.assertRegex(css, r"^website/site\.[0-9a-f]{12}\.css$")
        self.assertTrue((Path(folder) / css).exists())
        self.assertTrue((Path(folder) / (css + ".gz")).exists())
        # The fonts the stylesheet names point at their hashed copies.
        text = (Path(folder) / css).read_text(encoding="utf-8")
        self.assertRegex(text, r"fonts/newsreader-400-700-latin\.[0-9a-f]{12}\.woff2")
