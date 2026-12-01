# d3-array (vendored)

A dependency of d3-geo (`../d3-geo/`), for the globe on the analytics
dashboard in the Wagtail admin. d3-geo uses its sums and range helpers;
the dashboard itself does not call it. Used only there; nothing on the
public site loads it.

- **Version:** 3.2.4, the UMD build (`dist/d3-array.min.js`). It needs no
  bundler — this project has no build step (D17) — and defines
  `window.d3` (adding to it if something already did). Load it **before**
  d3-geo.
- **Source:** the npm package, https://registry.npmjs.org/d3-array/-/d3-array-3.2.4.tgz
  (also https://cdn.jsdelivr.net/npm/d3-array@3.2.4/dist/d3-array.min.js).
- **Licence:** ISC, `LICENSE` beside it (also named in the file's header).
- **SHA-256 of the file as published** (unchanged here):
  `80aa70d0cd17dabddf6d056494ea17926a45a69da8b7850220aace331bad671d`.
  Checked against the npm tarball, whose `sha512` matches the registry's
  `integrity` field
  (`sha512-tdQAmyA18i4J7wprpYq8ClcxZy3SC31QMeByyCFyRt7BVHdREQZ5lpzoe5mFEYZUWe+oq8HBvk9JjpibyEV4Jg==`).

## Nothing changed, and why that is checked

The file is exactly as published and carries no `//# sourceMappingURL=`
line. That matters here: Django's manifest storage (WhiteNoise's
`CompressedManifestStaticFilesStorage`, D18) rewrites such a line to the
map's hashed name at `collectstatic` time, and a map that is not vendored
raises `MissingFileError`, aborting `collectstatic` and with it the
container's start (D58). `analytics.tests.test_globe.VendoredGlobeLibraryTests` fails
if one ever appears, or if the file no longer has the hash above.

## Upgrading

Upgrade it together with d3-geo, to the version d3-geo's `package.json`
asks for: download the new `dist/d3-array.min.js` and `LICENSE` from the
npm tarball (check the tarball against the registry's `integrity`), check
for a `sourceMappingURL` line, and update the version and hash here — the
test reads the hash from this file — and the version banner in the test
(`VendoredGlobeLibraryTests.LIBRARIES` in analytics/tests.py).
