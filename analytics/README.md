# analytics

The site's own analytics: which pages are read, where readers come from,
what they use and click, and how the server is doing. The dashboard is in
the admin under **Analytics** (superusers only), with a seven-day panel on
the admin's home page. The decisions are in `docs/spec.md`, section 4b.

## Where it came from

Taken on 29 November 2026 from the `analytics` app of the Simple Law
website (`Appoox/simple_law_website`), at its **first level of measurement
only** ("level A"): nothing about the person. No cookie is set, no consent
banner is shown, and the IP address is never read. A visitor's country
comes from their browser's time zone.

Left out, because they need a visitor's consent: the `Visitor`,
`ConsentNoticeVersion` and `ConsentNotice` models; the consent banner, the
notice page and their endpoints; the DB-IP location lookup and its monthly
download; GeoNames' city list and the globe's city dots; and the
dashboard's reports on visitors who consented (returning visitors, visits
per visitor, common paths, exit pages, cities, the consent split). The
globe's script (`static/analytics/js/globe.js`) still knows how to draw
city dots and is given none.

**Decision numbers** such as "D104" or "D112" in this app's CSS,
JavaScript and README files are Simple Law's: they point to the decisions
table in that repository's `CLAUDE.md`, where the reasons are recorded.
They are not Nuna's.

## What runs where

- `middleware.py` records every request (`ServerHit`) and every page that
  rendered the page script (`PageView`).
- `templatetags/analytics_tags.py`: `{% analytics_script %}`, in
  `website/templates/website/base.html`.
- `static/analytics/js/site-activity.js` completes the page view (screen
  class, time zone, time on page, scroll depth) and reports clicks, to
  `/site-activity/` (`views.py`).
- `tasks.py`: the nightly job, run by the worker (`compose.yaml`) on the
  schedule migration 0002 creates; `manage.py analytics_nightly` runs it
  by hand.
- `reports.py` and `dashboard.py`: the dashboard and its CSV downloads.

## Third-party files

Vendored, with their licences beside them: Chart.js, d3-array, d3-geo and
topojson-client (`static/analytics/vendor/`), and Natural Earth's map of
countries in its India point of view (`static/analytics/geo/`). Each
folder's README says where the file came from.
