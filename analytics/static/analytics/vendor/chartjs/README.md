# Chart.js (vendored)

The charting library for the analytics dashboard in the Wagtail admin
(D104, 6 B). Used only there; nothing on the public site loads it.

- **Version:** 4.5.1, the UMD build (`dist/chart.umd.min.js`), which
  defines `window.Chart` and needs no bundler — this project has no build
  step (D17).
- **Source:** https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/chart.umd.min.js
- **Licence:** MIT, `LICENSE.md` beside it (also in the file's header).
- **SHA-256 of the file as downloaded:**
  `48444a82d4edcb5bec0f1965faacdde18d9c17db3063d042abada2f705c9f54a`

## The one change made to it

The last line, `//# sourceMappingURL=chart.umd.min.js.map`, is removed.
The map file is not vendored, and Django's manifest storage (WhiteNoise's
`CompressedManifestStaticFilesStorage`, D18) rewrites a JavaScript file's
`sourceMappingURL` to the map's hashed name at `collectstatic` time — so
a reference to a map that is not there raises `MissingFileError`, aborts
`collectstatic`, and with it the container's start (the same trap as the
commented-out fonts in D58). Nothing else in the file is touched.

## Upgrading

Download the new `chart.umd.min.js` and `LICENSE.md`, remove the
`sourceMappingURL` line again, update the version and hash above, and
check the dashboard's charts (analytics/static/analytics/js/dashboard.js)
against the release notes for anything renamed.
