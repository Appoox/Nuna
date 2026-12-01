"""
The globe on the dashboard (analytics/reports.py: globe), the Countries
list beside it, and the third-party files they are drawn with.

Taken from the Simple Law website's analytics tests, without the city dots
(Nuna places no visitor more finely than the country from the time zone),
so the figures are worked out again for the page views below.
"""

import json
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.http import QueryDict
from django.test import SimpleTestCase
from django.utils import timezone

from analytics import client, reports
from analytics.models import Device, PageView
from analytics.templatetags.analytics_admin import drill

from .utils import AnalyticsTestCase

User = get_user_model()


class GlobeDataTests(AnalyticsTestCase):
    """
    Ten page views in the last seven days — India 6, Germany 2, the
    United States 1 and one with no country, all on phones on "/" — and
    four in the seven days before: India 3 and Britain 1.
    """

    def setUp(self):
        """Make the page views described above."""
        super().setUp()
        now = timezone.now()
        for country, count in [("IN", 6), ("DE", 2), ("US", 1), ("", 1)]:
            for _ in range(count):
                PageView.objects.create(
                    created=now - timedelta(hours=1),
                    path="/",
                    script_ran=True,
                    is_visit=True,
                    country=country,
                    device=Device.PHONE,
                )
        for country in ["IN", "IN", "IN", "GB"]:
            PageView.objects.create(created=now - timedelta(days=8), path="/", script_ran=True, country=country)

    def filters(self, **params):
        """The last seven days, with any other filters given."""
        return reports.parse_filters({"range": "7d", **params})

    def countries_list(self, **params):
        """The Countries list for these filters."""
        return next(t for t in reports.top_lists(self.filters(**params)) if t.slug == "countries")

    def login(self):
        """Log in as a superuser, who may see the dashboard."""
        self.client.force_login(User.objects.create_superuser("root", "root@example.com", "not-a-real-password"))

    def test_every_country_even_under_a_country_drill_down(self):
        """With ?country=DE the globe and the Countries list still show the world, Germany marked."""
        data = reports.globe(self.filters(country="DE"))
        self.assertEqual(data["selected"], "DE")
        self.assertEqual([country["code"] for country in data["countries"]], ["IN", "DE", "US"])
        self.assertEqual(data["countries"][0]["name"], "India")
        self.assertEqual([row["key"] for row in self.countries_list(country="DE").rows], ["IN", "DE", "US"])

    def test_shares_use_the_countries_lists_denominator(self):
        """Shares are of all page views, those with no country included, as in the list."""
        data = reports.globe(self.filters())
        listed = {row["key"]: row["share"] for row in self.countries_list().rows}
        self.assertEqual(data["total"], 10)
        self.assertEqual(data["noCountry"], 1)
        for country in data["countries"]:
            self.assertEqual(country["shareRounded"], listed[country["code"]])
            self.assertAlmostEqual(country["share"], country["views"] / data["total"] * 100, places=2)
        india = data["countries"][0]
        self.assertEqual((india["views"], india["bin"]), (6, 4))  # 60%
        self.assertEqual(data["countries"][-1]["bin"], 3)  # US: 1 of 10, exactly 10%

    def test_previous_period_only_when_comparable(self):
        """The seven days before, the world's even under a drill-down; none for a year."""
        data = reports.globe(self.filters())
        self.assertTrue(data["comparable"])
        by_code = {country["code"]: country for country in data["countries"]}
        self.assertEqual(by_code["IN"]["previous"], 3)
        self.assertEqual(by_code["IN"]["change"], 100)
        self.assertEqual(by_code["DE"]["previous"], 0)
        self.assertIsNone(by_code["DE"]["change"])
        drilled = {country["code"]: country for country in reports.globe(self.filters(country="DE"))["countries"]}
        self.assertEqual(drilled["IN"]["previous"], 3)
        year = reports.globe(self.filters(range="12m"))
        self.assertFalse(year["comparable"])
        self.assertTrue(all(c["previous"] is None for c in year["countries"]))
        self.assertTrue(all(c["change"] is None for c in year["countries"]))

    def test_no_city_dots(self):
        """Nuna gives the globe no cities: it never places a visitor more finely than a country."""
        self.assertEqual(reports.globe(self.filters())["cities"], [])

    def test_codes_the_map_cannot_draw_are_counted_in_a_note(self):
        """A country code the map has no shape for is counted under the map, not lost."""
        for code in ["XK", "XK", "ZZ"]:
            PageView.objects.create(
                created=timezone.now() - timedelta(hours=1), path="/", script_ran=True, country=code
            )
        data = reports.globe(self.filters())
        self.assertEqual((data["offMap"], data["offMapCodes"]), (3, ["XK", "ZZ"]))
        self.login()
        response = self.client.get("/admin/analytics/?range=7d")
        self.assertContains(
            response, "3 page views from XK, ZZ are not on the map, which has no shape for those codes."
        )

    def test_shares_are_rounded_as_the_list_and_classed_exactly(self):
        """The tooltip's figure is the list's, unless that would name another colour class."""
        # 150 more in India and one in France: 161 in all, 156 in India.
        now = timezone.now()
        PageView.objects.bulk_create(
            PageView(created=now - timedelta(hours=1), path="/", script_ran=True, country=code)
            for code in ["IN"] * 150 + ["FR"]
        )
        by_code = {c["code"]: c for c in reports.globe(self.filters())["countries"]}
        # 156 of 161 is 96.9%: rounded as the list does (97), not cut (96).
        self.assertEqual(by_code["IN"]["shareRounded"], 97)
        # 1 of 161 is 0.62%: the list shows 1%, but the class is "under 1%".
        self.assertEqual((by_code["FR"]["shareRounded"], by_code["FR"]["bin"]), (1, 0))
        # So the tooltip says 0.6%; India's 97% is the list's own figure.
        self.assertEqual(by_code["FR"]["shareText"], "0.6%")
        self.assertEqual(by_code["IN"]["shareText"], "97%")

    def test_the_tooltips_share_never_names_another_class(self):
        """
        The share the tooltip shows: the Countries list's whole figure,
        unless that falls in another colour class than the exact share —
        then one decimal, rounded down where rounding would still reach the
        next class.
        """
        cases = [
            # Rounding would carry these into the next class: one decimal.
            (0.69, "0.7%"),
            (2.90, "2.9%"),
            (2.96, "2.9%"),  # 3.0 would be the next class: rounded down
            (29.97, "29.9%"),
            (0.999, "0.9%"),
            (9.96, "9.9%"),
            (9.5, "9.5%"),  # round() gives 10 (half to even)
            # The whole figure stays in the class: the list's figure.
            (0.4, "Under 1%"),
            (0.5, "Under 1%"),  # round() gives 0, as the list's does
            (1.0, "1%"),
            (2.5, "2%"),
            (3.4, "3%"),
            (67.2, "67%"),
            (100, "100%"),
            # Exactly on a break: the class it starts, and its own figure.
            (3, "3%"),
            (10, "10%"),
            (30, "30%"),
        ]
        for share, expected in cases:
            text = reports.globe_share_text(share)
            self.assertEqual(text, expected, share)
            # Whatever the figure, it reads as the class it is painted in.
            figure = 0.5 if text.startswith("Under") else float(text.rstrip("%"))
            self.assertEqual(reports.globe_bin(figure), reports.globe_bin(share), share)

    def test_the_countries_list_ignores_only_the_country_drill_down(self):
        """Under ?country= the list keeps the world's figures; the rest of the dashboard is Germany's."""
        PageView.objects.create(
            created=timezone.now() - timedelta(hours=2), path="/statements/", script_ran=True, country="DE"
        )

        def lists(**params):
            """Every list for these filters, by its slug."""
            return {t.slug: t for t in reports.top_lists(self.filters(**params))}

        world, drilled = lists(), lists(country="DE")
        self.assertEqual(
            [(r["key"], r["count"], r["share"]) for r in drilled["countries"].rows],
            [(r["key"], r["count"], r["share"]) for r in world["countries"].rows],
        )
        globe = reports.globe(self.filters(country="DE"))
        self.assertEqual(
            [(r["key"], r["count"], r["share"]) for r in drilled["countries"].rows],
            [(c["code"], c["views"], c["shareRounded"]) for c in globe["countries"]],
        )
        # Germany's row is marked, and only it; none is with no drill-down.
        self.assertEqual([r["key"] for r in drilled["countries"].rows if r["selected"]], ["DE"])
        self.assertFalse(any(r["selected"] for r in world["countries"].rows))
        # The Pages list still shows Germany only: two views of "/", one of /statements/.
        self.assertEqual([r["count"] for r in drilled["pages"].rows], [2, 1])
        # Every other filter still applies to the Countries list: phones
        # only are India's 6, Germany's 2 and the US's 1, of 10.
        phones = lists(country="DE", device="phone")["countries"].rows
        self.assertEqual(
            [(r["key"], r["count"], r["share"], r["selected"]) for r in phones],
            [("IN", 6, 60, False), ("DE", 2, 20, True), ("US", 1, 10, False)],
        )

    def test_the_countries_list_keeps_the_mode_page_and_source_filters(self):
        """
        Under ?country= the Countries list drops the country filter only:
        the count mode, a page and a source still narrow it, as they narrow
        the globe.
        """
        now = timezone.now()
        # Seen in the US by a browser whose script never ran: counted only
        # with mode=all.
        PageView.objects.create(
            created=now - timedelta(hours=1), path="/", script_ran=False, is_visit=True, country="US"
        )
        # Two visits from a referring site, on a page of their own: one
        # from Germany, one from France.
        for country in ["DE", "FR"]:
            PageView.objects.create(
                created=now - timedelta(hours=1),
                path="/statements/",
                script_ran=True,
                is_visit=True,
                referrer_domain="example.org",
                country=country,
            )

        def countries(**params):
            """The list's rows, checked against the globe's figures."""
            filters = self.filters(**params)
            listed = next(t for t in reports.top_lists(filters) if t.slug == "countries")
            globe = reports.globe(filters)
            self.assertEqual(
                [(r["key"], r["count"], r["share"]) for r in listed.rows],
                [(c["code"], c["views"], c["shareRounded"]) for c in globe["countries"]],
                params,
            )
            return [(r["key"], r["count"], r["share"], r["selected"]) for r in listed.rows]

        for params, expected in [
            # Confirmed views (the default): the US's unconfirmed view is
            # out, so of 12 (one with no country); France and the US tie
            # and go by their codes.
            ({}, [("IN", 6, 50, False), ("DE", 3, 25, True), ("FR", 1, 8, False), ("US", 1, 8, False)]),
            # Every view: the US's second one is in, of 13.
            ({"mode": "all"}, [("IN", 6, 46, False), ("DE", 3, 23, True), ("US", 2, 15, False), ("FR", 1, 8, False)]),
            # One page: the views on "/" only, of 10 (one with no country).
            ({"page": "/"}, [("IN", 6, 60, False), ("DE", 2, 20, True), ("US", 1, 10, False)]),
            # One source: the two visits from example.org only.
            ({"source": "example.org"}, [("DE", 1, 50, True), ("FR", 1, 50, False)]),
        ]:
            drilled = countries(country="DE", **params)
            self.assertEqual(drilled, expected, params)
            # The same rows as with no country picked, only Germany marked.
            self.assertEqual([row[:3] for row in drilled], [row[:3] for row in countries(**params)], params)

    def test_a_selected_country_with_no_page_views_still_has_its_row(self):
        """Drilled down to a country with no views, its row is there, at 0 and last; the CSV follows."""
        self.assertEqual(
            [
                (r["key"], r["label"], r["count"], r["share"], r["selected"])
                for r in self.countries_list(country="FR").rows
            ],
            [
                ("IN", "India", 6, 60, False),
                ("DE", "Germany", 2, 20, False),
                ("US", "United States", 1, 10, False),
                ("FR", "France", 0, 0, True),
            ],
        )
        self.login()
        csv_text = self.client.get("/admin/analytics/export/countries.csv?range=7d&country=FR").content.decode(
            "utf-8-sig"
        )
        self.assertEqual(csv_text.strip().splitlines()[-1], "France,0,0")
        html = self.client.get("/admin/analytics/?range=7d&country=FR").content.decode()
        self.assertIn('<tr data-country="FR" class="is-selected">', html)
        self.assertRegex(html, r'<a href="[^"]*country=FR[^"]*"[^>]*aria-current="true">France</a>')

    def test_the_countries_csv_and_page_under_a_country_drill_down(self):
        """The CSV has every country; the page marks the selected one, and only it."""
        self.login()
        csv_text = self.client.get("/admin/analytics/export/countries.csv?range=7d&country=DE").content.decode(
            "utf-8-sig"
        )
        self.assertEqual(
            csv_text.strip().splitlines(),
            ["Country,Count,Share (%)", "India,6,60", "Germany,2,20", "United States,1,10"],
        )
        html = self.client.get("/admin/analytics/?range=7d&country=DE").content.decode()
        self.assertIn('<tr data-country="IN">', html)
        self.assertIn('<tr data-country="DE" class="is-selected">', html)
        self.assertEqual(html.count('class="is-selected"'), 1)
        self.assertEqual(html.count('aria-current="true"'), 1)
        self.assertRegex(html, r'<a href="[^"]*country=DE[^"]*"[^>]*aria-current="true">Germany</a>')
        self.assertIn('<span class="analytics-tag analytics-tag--selected" aria-hidden="true">Selected</span>', html)
        # With no drill-down, nothing is marked.
        html = self.client.get("/admin/analytics/?range=7d").content.decode()
        self.assertNotIn("is-selected", html)
        self.assertNotIn("aria-current", html)

    def test_the_globe_is_the_same_with_or_without_a_country_drill_down(self):
        """Only the selected country differs."""
        world = reports.globe(self.filters())
        drilled = reports.globe(self.filters(country="DE"))
        self.assertEqual((world.pop("selected"), drilled.pop("selected")), ("", "DE"))
        self.assertEqual(drilled, world)

    def test_the_drill_base_keeps_every_other_filter(self):
        """A click on the globe gives the same filters as the Countries list's link."""
        filters = reports.parse_filters(
            {
                "range": "custom",
                "from": (timezone.localdate() - timedelta(days=3)).isoformat(),
                "to": timezone.localdate().isoformat(),
                "mode": "all",
                "page": "/",
                "device": "phone",
                "country": "IN",
            }
        )
        base = reports.globe(filters)["drillBase"]
        self.assertTrue(base.startswith("?"))
        self.assertNotIn("country=", base)
        by_globe = reports.parse_filters(QueryDict(base[1:] + "&country=DE"))
        by_list = reports.parse_filters(QueryDict(drill(filters, "country", "DE")[1:]))
        self.assertEqual(by_globe, by_list)
        self.assertEqual((by_globe.country, by_globe.mode, by_globe.page), ("DE", "all", "/"))

    def test_two_queries_or_one_without_a_comparison(self):
        """The world's counts, and the previous period's when it is compared."""
        with self.assertNumQueries(2):
            reports.globe(self.filters())
        with self.assertNumQueries(1):
            reports.globe(self.filters(range="12m"))

    def test_the_colour_classes_and_their_labels(self):
        """Five classes by share, log-spaced, and their legend."""
        self.assertEqual(reports.GLOBE_BREAKS, [1, 3, 10, 30])
        for share, expected in [(0.4, 0), (0.999, 0), (1, 1), (2.99, 1), (3, 2), (10, 3), (29.9, 3), (30, 4), (100, 4)]:
            self.assertEqual(reports.globe_bin(share), expected, share)
        self.assertEqual(reports.globe_classes(), ["Under 1%", "1–3%", "3–10%", "10–30%", "30% and over"])

    def test_the_section_renders_with_its_data(self):
        """The section, its notes, its data and its scripts in the order they need."""
        self.login()
        html = self.client.get("/admin/analytics/?range=7d").content.decode()
        for text in [
            "Where visitors are",
            "Boundaries: Natural Earth (India view)",
            "Under 1%",
            "30% and over",
            "No views",
            "1 page view with no country is not on the map.",
            "Drag or use the arrow keys to turn the globe.",
            "data-globe-rotate",
            'data-country="IN"',
        ]:
            self.assertIn(text, html)
        data = json.loads(
            re.search(r'<script id="analytics-globe-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        )
        self.assertTrue(data["mapUrl"].endswith("countries-ind.topo.json"))
        self.assertEqual(data["breaks"], [1, 3, 10, 30])
        order = [
            html.index(name) for name in ["d3-array.min.js", "d3-geo.min.js", "topojson-client.min.js", "js/globe.js"]
        ]
        self.assertEqual(order, sorted(order))
        # The Countries list sits in the globe's section, before the audience grid.
        places, audience = html.index('id="places-heading"'), html.index('id="audience-heading"')
        self.assertTrue(places < html.index('id="list-countries"') < audience)


class CountriesListTests(AnalyticsTestCase):
    """Every country in the list and the CSV, the first ten shown."""

    CODES = ["IN", "AE", "SG", "US", "GB", "DE", "FR", "JP", "AU", "CA", "NL", "QA"]

    def setUp(self):
        """Twelve countries with 12, 11, … 1 page views."""
        super().setUp()
        now = timezone.now()
        PageView.objects.bulk_create(
            PageView(created=now, path="/", script_ran=True, country=code)
            for position, code in enumerate(self.CODES)
            for _ in range(len(self.CODES) - position)
        )
        self.client.force_login(User.objects.create_superuser("root", "root@example.com", "not-a-real-password"))

    def test_every_country_is_listed_and_exported(self):
        """All twelve in the list and the CSV, ten shown at first."""
        countries = next(
            top for top in reports.top_lists(reports.parse_filters({"range": "7d"})) if top.slug == "countries"
        )
        self.assertEqual([row["key"] for row in countries.rows], self.CODES)
        self.assertEqual((countries.shown, countries.row_data), (10, "country"))
        csv_text = self.client.get("/admin/analytics/export/countries.csv?range=7d").content.decode("utf-8-sig")
        for name in ["India", "Netherlands", "Qatar"]:
            self.assertIn(name, csv_text)
        self.assertEqual(len(csv_text.strip().splitlines()), 1 + len(self.CODES))

    def test_rows_past_ten_are_marked_and_a_button_waits_for_the_script(self):
        """Rows past ten are marked, and "Show all" waits for the script to reveal it."""
        html = self.client.get("/admin/analytics/?range=7d").content.decode()
        self.assertIn('<tr data-country="CA">', html)
        self.assertIn('<tr data-country="NL" data-extra>', html)
        self.assertIn('<tr data-country="QA" data-extra>', html)
        self.assertRegex(html, r"<button [^>]*data-show-all[^>]*hidden>Show all 12 countries</button>")
        # Only the Countries list gets it.
        self.assertEqual(html.count("data-show-all"), 1)

    def test_a_selected_country_past_the_first_ten_stays_in_view(self):
        """The selected country is never behind "Show all", even ranked twelfth or with no views."""
        html = self.client.get("/admin/analytics/?range=7d&country=QA").content.decode()
        self.assertIn('<tr data-country="QA" class="is-selected">', html)
        self.assertIn('<tr data-country="NL" data-extra>', html)
        self.assertRegex(html, r"<button [^>]*data-show-all[^>]*hidden>Show all 12 countries</button>")
        html = self.client.get("/admin/analytics/?range=7d&country=BR").content.decode()
        self.assertIn('<tr data-country="BR" class="is-selected">', html)
        self.assertIn('<tr data-country="QA" data-extra>', html)
        self.assertRegex(html, r"<button [^>]*data-show-all[^>]*hidden>Show all 13 countries</button>")


class VendoredChartTests(SimpleTestCase):
    """See analytics/static/analytics/vendor/chartjs/README.md."""

    def test_chartjs_has_no_source_map_reference(self):
        """The version the README names, with the line that would break collectstatic removed."""
        from pathlib import Path

        script = Path(__file__).resolve().parent.parent / "static/analytics/vendor/chartjs/chart.umd.min.js"
        text = script.read_text(encoding="utf-8")
        self.assertIn("Chart.js v4.5.1", text[:200])
        self.assertNotIn("sourceMappingURL", text)


def read_readme_hash(readme, pattern):
    """The SHA-256 a README records, found by the words before it."""
    from pathlib import Path

    text = Path(readme).read_text(encoding="utf-8")
    return re.search(pattern + r"[^`]*`([0-9a-f]{64})`", text).group(1)


class VendoredGlobeLibraryTests(SimpleTestCase):
    """See the README beside each file in analytics/static/analytics/vendor/."""

    LIBRARIES = {
        "d3-array": ("d3-array.min.js", "d3-array/ v3.2.4"),
        "d3-geo": ("d3-geo.min.js", "d3-geo/ v3.1.1"),
        "topojson-client": ("topojson-client.min.js", "topojson-client v3.1.0"),
    }

    def test_published_files_with_no_source_map_reference(self):
        """Each file is the one its README describes (version, hash, licence), with no source map line."""
        import hashlib
        from pathlib import Path

        vendor = Path(__file__).resolve().parent.parent / "static/analytics/vendor"
        for folder, (name, banner) in self.LIBRARIES.items():
            with self.subTest(folder):
                script = (vendor / folder / name).read_bytes()
                self.assertIn(banner, script[:200].decode())
                self.assertNotIn(b"sourceMappingURL", script)
                self.assertEqual(
                    hashlib.sha256(script).hexdigest(),
                    read_readme_hash(
                        vendor / folder / "README.md",
                        r"SHA-256 of the file as published",
                    ),
                )
                self.assertTrue((vendor / folder / "LICENSE").exists())
        # d3-geo's licence carries GeographicLib's notice as well as its own.
        licence = (vendor / "d3-geo" / "LICENSE").read_text()
        self.assertIn("GeographicLib", licence)
        self.assertIn("Charles Karney", licence)


def decode_topojson(path):
    """
    The map file's countries and territories, decoded the way
    topojson-client does it: arcs are delta-encoded integers on a grid,
    turned back into degrees with the file's transform; a negative arc
    index (~i) means arc i reversed.
    """
    with open(path, encoding="utf-8") as handle:
        topo = json.load(handle)
    (kx, ky), (dx, dy) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        points = []
        for step_x, step_y in arc:
            x, y = x + step_x, y + step_y
            points.append((x * kx + dx, y * ky + dy))
        arcs.append(points)

    def ring(indexes):
        """One ring's points, from its arcs."""
        points = []
        for index in indexes:
            arc = arcs[index] if index >= 0 else arcs[~index][::-1]
            # Each arc starts where the last ended: drop the repeated point.
            points.extend(arc[1:] if points else arc)
        return points

    countries = []
    for geometry in topo["objects"]["countries"]["geometries"]:
        polygons = [geometry["arcs"]] if geometry["type"] == "Polygon" else geometry["arcs"]
        rings = [ring(indexes) for polygon in polygons for indexes in polygon]
        countries.append((geometry["properties"], rings))
    territories = [
        (
            geometry["properties"],
            (
                geometry["coordinates"][0] * kx + dx,
                geometry["coordinates"][1] * ky + dy,
            ),
        )
        for geometry in topo["objects"]["territories"]["geometries"]
    ]
    return countries, territories


def inside(rings, lon, lat):
    """Even-odd ray casting on longitude and latitude (holes included)."""
    hit = False
    for points in rings:
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1], strict=True):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


class CountryMapTests(SimpleTestCase):
    """See analytics/static/analytics/geo/README.md."""

    @classmethod
    def setUpClass(cls):
        """Decode the map file once for the class."""
        super().setUpClass()
        from pathlib import Path

        cls.folder = Path(__file__).resolve().parent.parent / "static/analytics/geo"
        cls.countries, cls.territories = decode_topojson(cls.folder / "countries-ind.topo.json")

    def where(self, lat, lon):
        """The codes (or names) of the shapes a point is inside."""
        return [props["iso2"] or props["name"] for props, rings in self.countries if inside(rings, lon, lat)]

    def test_the_disputed_areas_are_inside_india(self):
        """The map is Natural Earth's India view: the disputed areas are drawn inside India."""
        towns = {
            "Gilgit": (35.92, 74.31),
            "Muzaffarabad": (34.37, 73.47),
            "Aksai Chin": (35.1, 79.3),
            "Tawang": (27.59, 91.86),
            "Leh": (34.16, 77.58),
            "Siachen": (35.4, 77.1),
            "Kochi": (9.93, 76.27),
        }
        for town, (lat, lon) in towns.items():
            with self.subTest(town):
                self.assertEqual(self.where(lat, lon), ["IN"])
        self.assertEqual(self.where(31.55, 74.34), ["PK"])  # Lahore
        self.assertEqual(self.where(29.65, 91.12), ["CN"])  # Lhasa
        # The rest of the README's controls: each neighbour's capital is in
        # that neighbour, not swallowed by India's more detailed outline.
        controls = {
            "Islamabad": ((33.69, 73.05), "PK"),
            "Thimphu": ((27.47, 89.64), "BT"),
            "Kathmandu": ((27.72, 85.32), "NP"),
            "Dhaka": ((23.81, 90.41), "BD"),
            "Colombo": ((6.93, 79.85), "LK"),
        }
        for town, ((lat, lon), code) in controls.items():
            with self.subTest(town):
                self.assertEqual(self.where(lat, lon), [code])

    def test_every_country_code_has_a_shape_or_a_point(self):
        """Every country a time zone can give has a shape, or a point for the smallest."""
        self.assertEqual(len(self.countries), 248)
        self.assertEqual(
            sorted(props["iso2"] for props, _point in self.territories),
            sorted("BQ BV CC CX EH GF GP MQ RE SJ TK YT".split()),
        )
        for props, (lon, lat) in self.territories:
            self.assertTrue(props["name"])
            self.assertTrue(-180 <= lon <= 180 and -90 <= lat <= 90)
        codes = {props["iso2"] for props, _rings in self.countries}
        codes |= {props["iso2"] for props, _point in self.territories}
        self.assertLessEqual(set(client.country_names()), codes)
        self.assertEqual(set(self.countries[0][0]), {"iso2", "name", "lx", "ly"})

    def test_the_file_is_the_one_the_readme_describes(self):
        """The map file's hash is the one its README records."""
        import hashlib

        data = (self.folder / "countries-ind.topo.json").read_bytes()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            read_readme_hash(self.folder / "README.md", r"\*\*SHA-256:\*\*"),
        )
