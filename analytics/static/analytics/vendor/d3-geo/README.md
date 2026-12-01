# d3-geo (vendored)

The map projections behind the globe on the analytics dashboard in the
Wagtail admin ("Where visitors are"): the orthographic projection that
draws the globe, Equal Earth for the flat map, the SVG path generator,
and the area, centroid, distance and rotation maths. (The pointer finds
a country by the SVG itself, not with `d3.geoContains`; only the map's
checks in geo/README.md use that.) Used only there; nothing on the
public site loads it.

- **Version:** 3.1.1, the UMD build (`dist/d3-geo.min.js`). It needs no
  bundler — this project has no build step (D17) — and adds its functions
  to `window.d3` (`d3.geoOrthographic`, `d3.geoEqualEarth`, `d3.geoPath`,
  `d3.geoContains` …).
- **Needs d3-array** (`../d3-array/`), which must be loaded first: the
  UMD build reads `window.d3` for it, and fails if it is not there.
- **Source:** the npm package, https://registry.npmjs.org/d3-geo/-/d3-geo-3.1.1.tgz
  (also https://cdn.jsdelivr.net/npm/d3-geo@3.1.1/dist/d3-geo.min.js).
- **Licence:** ISC, `LICENSE` beside it. The same file carries a second,
  MIT notice for GeographicLib (Charles Karney), whose geodesic code
  d3-geo includes; keep both — the file's own header names Karney too.
- **SHA-256 of the file as published** (unchanged here):
  `23e574f1e8d4716d622bce45356a379b66a277162b145f5f147e4c8daefb73d2`.
  Checked against the npm tarball, whose `sha512` matches the registry's
  `integrity` field
  (`sha512-637ln3gXKXOwhalDzinUgY83KzNWZRKbYubaG+fGVuc/dxO64RRljtCTnf5ecMyE1RIdtqpkVcq0IbtU2S8j2Q==`).

## Nothing changed, and why that is checked

The file is exactly as published. Unlike Chart.js (`../chartjs/README.md`)
it carries no `//# sourceMappingURL=` line. That matters here: Django's
manifest storage (WhiteNoise's `CompressedManifestStaticFilesStorage`,
D18) rewrites such a line to the map's hashed name at `collectstatic`
time, and a map that is not vendored raises `MissingFileError`, aborting
`collectstatic` and with it the container's start (D58).
`analytics.tests.test_globe.VendoredGlobeLibraryTests` fails if one ever appears, or
if the file no longer has the hash above.

## Upgrading

Download the new `dist/d3-geo.min.js` and `LICENSE` from the npm tarball
(check the tarball against the registry's `integrity`), check that no
`sourceMappingURL` line has appeared (remove it if one has), update the
version and hash here — the test reads the hash from this file — and the
version banner in the test (`VendoredGlobeLibraryTests.LIBRARIES` in
analytics/tests.py), and try the globe and the flat map
on the dashboard (analytics/static/analytics/js/globe.js). d3-geo 3 needs
d3-array 3; a new major version of either may need the other upgraded.
