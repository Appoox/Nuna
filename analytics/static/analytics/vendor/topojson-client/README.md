# topojson-client (vendored)

Turns the globe's map file (`../../geo/countries-ind.topo.json`, TopoJSON)
back into the GeoJSON shapes d3-geo draws, on the analytics dashboard in
the Wagtail admin. TopoJSON stores each border once and in small whole
numbers, which is why the map file is about a third of the size the same
shapes would be as GeoJSON. Used only there; nothing on the public site
loads it.

- **Version:** 3.1.0, the UMD build (`dist/topojson-client.min.js`). It
  needs no bundler — this project has no build step (D17) — and defines
  `window.topojson` (`topojson.feature`, `topojson.mesh` …). It depends on
  nothing else.
- **Source:** the npm package, https://registry.npmjs.org/topojson-client/-/topojson-client-3.1.0.tgz
  (also https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js).
- **Licence:** ISC, `LICENSE` beside it.
- **SHA-256 of the file as published** (unchanged here):
  `25cd02ae486cc5063e0215a4e4cfb15de83700c87ac48bac4d57dc6aaf3ebb89`.
  Checked against the npm tarball, whose `sha512` matches the registry's
  `integrity` field
  (`sha512-605uxS6bcYxGXw9qi62XyrV6Q3xwbndjachmNxu8HWTtVPxZfEJN9fd/SZS1Q54Sn2y0TMyMxFj/cJINqGHrKw==`).

## Nothing changed, and why that is checked

The file is exactly as published and carries no `//# sourceMappingURL=`
line. That matters here: Django's manifest storage (WhiteNoise's
`CompressedManifestStaticFilesStorage`, D18) rewrites such a line to the
map's hashed name at `collectstatic` time, and a map that is not vendored
raises `MissingFileError`, aborting `collectstatic` and with it the
container's start (D58). `analytics.tests.test_globe.VendoredGlobeLibraryTests` fails
if one ever appears, or if the file no longer has the hash above.

## Upgrading

3.1.0 (2019) is the current release; the format it reads has not changed
since. Should a new one appear: download `dist/topojson-client.min.js`
and `LICENSE` from the npm tarball (check the tarball against the
registry's `integrity`), check for a `sourceMappingURL` line, and update
the version and hash here — the test reads the hash from this file — and
the version banner in the test (`VendoredGlobeLibraryTests.LIBRARIES` in
analytics/tests.py).
