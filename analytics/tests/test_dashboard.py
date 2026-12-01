"""
The dashboard in the admin (analytics/dashboard.py, reports.py): for
superusers only, every period and filter drawn, and CSV files that cannot
carry a spreadsheet formula.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.utils import timezone

from analytics import reports, tasks
from analytics.models import Device, PageView, ServerHit

from .utils import AnalyticsTestCase

User = get_user_model()


class DashboardTests(AnalyticsTestCase):
    """The dashboard, with four page views and a missing page."""

    def setUp(self):
        """Four confirmed page views in the last hours, one of them a crafted path."""
        super().setUp()
        self.superuser = User.objects.create_superuser("root", "root@example.com", "not-a-real-password")
        now = timezone.now()
        for n, path in enumerate(["/", "/", "/statements/", '=HYPERLINK("x")']):
            PageView.objects.create(
                created=now - timedelta(hours=n),
                path=path,
                script_ran=True,
                is_visit=True,
                country="IN",
                device=Device.PHONE,
            )
        ServerHit.objects.create(path="/old-page/", status=404, duration_ms=12)

    def test_only_superusers_see_it(self):
        """Not the public, not an admin user, not Wagtail's Editors group (decided 29 Nov 2026)."""
        self.assertEqual(self.client.get("/admin/analytics/").status_code, 302)
        plain = User.objects.create_user("plain", password="not-a-real-password")
        plain.user_permissions.add(Permission.objects.get(codename="access_admin"))
        editor = User.objects.create_user("editor", password="not-a-real-password")
        editor.groups.add(Group.objects.get(name="Editors"))
        for user in (plain, editor):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertNotEqual(self.client.get("/admin/analytics/").status_code, 200)
                self.assertNotEqual(self.client.get("/admin/analytics/export/pages.csv").status_code, 200)
                home = self.client.get("/admin/")
                self.assertNotContains(home, "Analytics: last 7 days")
                self.assertNotContains(home, 'href="/admin/analytics/"')

    def test_every_period_and_filter_renders(self):
        """Every period, both counting modes, every drill-down, and nonsense."""
        self.client.force_login(self.superuser)
        for query in [
            "",
            "?range=today",
            "?range=7d&mode=all",
            "?range=90d",
            "?range=12m",
            "?range=custom&from=2026-01-01&to=2025-12-01",
            "?range=custom&from=bad",
            "?country=IN&device=phone&page=/&source=(direct)",
            "?range=nonsense&mode=evil",
        ]:
            self.assertEqual(self.client.get("/admin/analytics/" + query).status_code, 200, query)

    def test_the_numbers_reach_the_page(self):
        """The tiles, the missing pages and the note on how countries are found."""
        self.client.force_login(self.superuser)
        response = self.client.get("/admin/analytics/?range=7d")
        self.assertEqual(response.context["headline"][0]["value"], 4)
        self.assertContains(response, "/old-page/")
        self.assertContains(response, "worked out from their browser's time zone")
        # Nothing of Simple Law's consent level: no visitors, no cities.
        self.assertNotContains(response, "accepted analytics")
        self.assertNotContains(response, 'id="list-cities"')
        self.assertNotContains(response, "DB-IP")

    def test_shares_are_of_the_whole_period(self):
        """A row's share is of every page view in the period, not of the rows listed."""
        now = timezone.now()
        PageView.objects.bulk_create(PageView(created=now, path=f"/p{n}/", script_ran=True) for n in range(16))
        filters = reports.parse_filters({"range": "7d"})
        pages = reports.top_lists(filters)[0]
        total = PageView.objects.filter(script_ran=True).count()
        top = pages.rows[0]
        self.assertEqual(top["share"], round(top["count"] / total * 100))
        self.assertLess(sum(row["share"] for row in pages.rows), 100)

    def test_the_language_the_site_was_shown_in(self):
        """The header's English / Malayalam switch is listed by the language's name."""
        PageView.objects.filter(path="/").update(locale="ml")
        PageView.objects.exclude(path="/").update(locale="en")
        lists = {top.slug: top for top in reports.top_lists(reports.parse_filters({"range": "7d"}))}
        self.assertEqual(
            [(row["label"], row["count"]) for row in lists["interface"].rows], [("English", 2), ("Malayalam", 2)]
        )
        self.client.force_login(self.superuser)
        response = self.client.get("/admin/analytics/export/interface.csv?range=7d")
        self.assertIn("Malayalam,2,50", response.content.decode("utf-8-sig"))

    def test_no_comparison_with_a_purged_year(self):
        """The year before "Last 12 months" has been deleted, so it is not compared."""
        self.assertFalse(reports.parse_filters({"range": "12m"}).comparable)
        self.assertTrue(reports.parse_filters({"range": "90d"}).comparable)
        tiles = reports.headline(reports.parse_filters({"range": "12m"}))
        self.assertIsNone(tiles[0]["change"])
        self.assertIsNone(tiles[0]["previous"])

    def test_custom_periods_stay_custom_and_within_the_records(self):
        """A broken custom period says so; one starting too early starts at the oldest rows."""
        broken = reports.parse_filters({"range": "custom", "from": "nope"})
        self.assertEqual(broken.range, "custom")
        self.assertTrue(broken.errors)
        ancient = reports.parse_filters({"range": "custom", "from": "0001-01-01", "to": "2026-10-01"})
        self.assertGreaterEqual(ancient.start, tasks.retention_cutoff() - timedelta(days=1))
        self.assertTrue(ancient.errors)

    def test_csv_export_cannot_carry_a_formula(self):
        """A crafted path reaches the spreadsheet as text; an unknown list is a 404."""
        self.client.force_login(self.superuser)
        response = self.client.get("/admin/analytics/export/pages.csv?range=7d")
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        body = response.content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", body)
        self.assertEqual(self.client.get("/admin/analytics/export/nope.csv").status_code, 404)

    def test_the_home_panel_and_the_menu(self):
        """A superuser sees the seven-day panel on the admin's home page and the menu item."""
        self.client.force_login(self.superuser)
        response = self.client.get("/admin/")
        self.assertContains(response, "Analytics: last 7 days")
        self.assertContains(response, "/admin/analytics/")
