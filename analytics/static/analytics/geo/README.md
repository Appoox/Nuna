# countries-ind.topo.json

The world map behind the globe and the flat map on the analytics
dashboard in the Wagtail admin ("Where visitors are", D112). Read by
`analytics/static/analytics/js/globe.js` through topojson-client
(`../vendor/topojson-client/`). Its address reaches the page through
`static()` in the globe's data (`reports.globe()`, key `mapUrl`), never as
a path written into the script: the manifest storage gives the file a
hashed name in production.

- **Size:** 249,838 bytes; 77,472 gzipped (`gzip -9`). WhiteNoise serves
  the compressed copy.
- **SHA-256:** `3bf59870a7c536fa23d4d925a6fea359cb16e3239d0976af561c5c12bcd693a4`
  (the build below reproduces it byte for byte; checked twice).

## What is in it

TopoJSON, coordinates quantised to a 100,000 × 100,000 grid (about 400 m
by 200 m at the equator — far finer than the simplification), two objects:

- **`countries`** — 248 polygons with three properties each:
  - `iso2`: the two-letter code, from Natural Earth's `ISO_A2_EH`; `""`
    for the six areas Natural Earth gives `-99` (Akrotiri, Dhekelia,
    Guantanamo Bay USNB, Bir Tawil, Spratly Is., Scarborough Reef), which
    are drawn but never coloured. Taiwan's is `TW` (its plain `ISO_A2` is
    `CN-TW`). A few codes cover more than one feature — AU (Australia,
    Ashmore and Cartier Is., Coral Sea Is., Indian Ocean Ter.), FR (France,
    Clipperton I.), BR (Brazil, Brazilian Island) — so colour every
    feature with the code, not the first.
  - `name`: Natural Earth's `NAME`. The dashboard shows the app's own
    country names (from tzdata, the same as the Countries list); this is
    only a fallback.
  - `lx`, `ly`: Natural Earth's `LABEL_X` / `LABEL_Y`, to two decimals —
    a point well inside the country, where the globe puts the dot for a
    country too small to see.
- **`territories`** — 12 points, one for each code the app's country list
  (tzdata's `iso3166.tab`, 249 codes) has that has no shape of its own
  here: BQ BV CC CX EH GF GP MQ RE SJ TK YT. France's overseas
  departments are part of France's polygon, Svalbard and Bouvet of
  Norway's, Cocos and Christmas Islands of "Indian Ocean Ter.", Tokelau of
  New Zealand's, the Caribbean Netherlands of the Netherlands', and the
  India view merges Western Sahara into Morocco. Each point is the label
  point (`LABEL_X`/`LABEL_Y`) of that territory in Natural Earth's
  **admin-0 map units** layer (`ne_10m_admin_0_map_units`, 5.1.1), which
  keeps them apart, with `iso2` (`ISO_A2_EH`) and `name` (`NAME`). The
  Caribbean Netherlands' label point is on Saba/Sint Eustatius, not
  Bonaire. With these, every one of the 249 codes is on the map.

## Source and licence

[Natural Earth](https://www.naturalearthdata.com) 5.1.1, 1:10m cultural
vectors, downloaded from Natural Earth's CDN:

| File | Bytes | MD5 (= the server's ETag) | SHA-256 |
|---|---|---|---|
| [`ne_10m_admin_0_countries_ind.zip`](https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries_ind.zip) | 4,922,443 | `c6d022f9dbcd8e9d99783c7396b1c776` | `36a54ee97a509325e98eb44fd91bc7e53b0c5139cf10039918042bbd64102192` |
| [`ne_10m_admin_0_map_units.zip`](https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_map_units.zip) | 5,003,719 | `c8c5f917934c61d99eda1266af4e59bf` | `45bebe2aaf8bf42b9daf4428594925bcb11eabd32fe9dc6e0acf681438053eb5` |

Both are dated 13 May 2022 on the server and say `5.1.1` in their
`VERSION.txt`.

**Public domain.** Natural Earth's terms of use: no permission is needed
to use it, in any way, and no credit is required; "Made with Natural
Earth" is welcome but optional. The note under the globe, "Boundaries:
Natural Earth (India view)", is there to tell the dashboard's readers
whose borders they are looking at, not because the licence asks.

## Why the India point of view (D112)

Natural Earth publishes "point of view" editions of its countries layer,
each drawing disputed boundaries as one country's government does. Its
default edition — and the world-atlas files most web maps are built
from — draws the borders as they are held on the ground: Gilgit-Baltistan
and Azad Kashmir in Pakistan, Aksai Chin in China. The India edition
draws India's official claim instead: all of Jammu and Kashmir and Ladakh,
including Gilgit-Baltistan, Azad Kashmir, Aksai Chin, Siachen and the
Shaksgam valley, and all of Arunachal Pradesh. The firm and the people
reading its dashboard are in India, where a map that puts those areas
outside India is a legal and practical problem; this is the closest
public-domain approximation. It is Natural Earth's drawing of the claim,
**not Survey of India data**.

## How it was built

From nothing but the two zips, with [mapshaper](https://github.com/mbloch/mapshaper)
0.7.80 run through `npx` (Node 22). No Node tooling is kept in this
repository.

```bash
mkdir ne && cd ne
curl -O https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries_ind.zip
curl -O https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_map_units.zip
md5sum *.zip      # must match the table above
unzip -o ne_10m_admin_0_countries_ind.zip
unzip -o ne_10m_admin_0_map_units.zip

# 1. The 12 territories, as points at their label point.
npx --yes mapshaper@0.7.80 -i ne_10m_admin_0_map_units.shp \
  -filter '["BQ","BV","CC","CX","EH","GF","GP","MQ","RE","SJ","TK","YT"].indexOf(ISO_A2_EH) >= 0' \
  -points x=LABEL_X y=LABEL_Y \
  -each 'iso2 = ISO_A2_EH, name = NAME' \
  -filter-fields iso2,name \
  -o territories.json format=geojson precision=0.01

# 2. The countries, simplified less around India, and those points.
npx --yes mapshaper@0.7.80 -i combine-files ne_10m_admin_0_countries_ind.shp territories.json \
  -rename-layers countries,territories \
  -simplify target=countries variable \
    'percentage=["IN","PK","CN","BT","NP","BD","MM","LK","AF"].indexOf(ISO_A2_EH) >= 0 ? "50%" : "1.5%"' \
    keep-shapes \
  -each target=countries 'iso2 = ISO_A2_EH === "-99" ? "" : ISO_A2_EH, name = NAME, lx = Math.round(LABEL_X * 100) / 100, ly = Math.round(LABEL_Y * 100) / 100' \
  -filter-fields target=countries iso2,name,lx,ly \
  -o countries-ind.topo.json format=topojson quantization=100000 target=countries,territories

sha256sum countries-ind.topo.json   # 3bf59870…d693a4
```

mapshaper reports "Repaired 5 intersections" in step 2; that is expected.

### The simplification, and what it means for the borders

The 1:10m source has far more detail than a globe a few hundred pixels
across can show: unsimplified, the same TopoJSON is 3,638,166 bytes,
about 15 times this file. Step 2 keeps 1.5% of the removable points
everywhere, which is about the detail of a 1:110m map, but **50% for
India and its neighbours** (IN, PK, CN, BT, NP, BD, MM, LK, AF). Measured
on the alternatives: at a uniform 1.5%, Tawang falls into Bhutan, Colombo
into the sea, and only 35 of 55 sample points of Natural Earth's own
Om Parvat area and 1,826 of 2,186 of its Demchok area stay in India; at
12% for India and its neighbours, Kochi and Colombo fall into the sea and
Om Parvat keeps 48 of 55. At 50% every town check below passes, and the
disputed areas stay inside India but for a few points on the edge.
`keep-shapes` keeps every country, however small, so none disappears.

Even so, **every border on this map is indicative**: simplification moves
lines by up to a few kilometres, which is invisible on the globe and
irrelevant to colouring countries by page views, but means the file must
not be used to decide which side of a border a place is on.

## Checks

Run on the built file with the vendored d3-geo and topojson-client
(`d3.geoContains`, spherical):

- Each of Gilgit (35.92 N, 74.31 E), Muzaffarabad (34.37 N, 73.47 E),
  Aksai Chin (35.1 N, 79.3 E), Tawang (27.59 N, 91.86 E), Leh (34.16 N,
  77.58 E), Siachen (35.4 N, 77.1 E) and Kochi (9.93 N, 76.27 E) is inside
  India's feature, and inside no other. Controls: Lahore and Islamabad in
  Pakistan, Lhasa in China, Thimphu in Bhutan, Kathmandu in Nepal, Dhaka
  in Bangladesh, Colombo in Sri Lanka.
- Natural Earth's own polygons for the disputed areas (its 1:10m
  "Admin-0 claim area" features), sampled on a grid, inside India: Jammu
  and Kashmir 1,019/1,019, Aksai Chin 306/306, Gilgit-Baltistan 647/648,
  Azad Kashmir 112/112, Arunachal Pradesh 617/618 (every 0.1°); Siachen
  2,066/2,066, Near Om Parvat 55/55, Demchok 2,179/2,186, Shaksgam
  5,305/5,313 (every 0.01°). The few misses are at the simplified edge.
- No feature is wound the wrong way for d3 (none has an area over half
  the sphere), so no feature "contains" the whole world.
- All 12 territory points are present; with the 237 country codes, all
  249 of tzdata's codes are on the map.

`analytics.tests.test_globe.CountryMapTests` repeats the town checks in Python on
every test run (decoding the TopoJSON and ray-casting), and fails if the
file's hash differs from the one above.

## Rebuilding

Only if Natural Earth publishes a new version or the simplification is
to change: run the commands above, repeat the checks, and update the
hashes, sizes and counts here and in `analytics/tests.py`.
