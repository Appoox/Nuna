/*
 * The globe on the analytics dashboard (D112): "Where visitors are".
 *
 * Draws the countries visitors came from, coloured by their share of all
 * page views, on a globe or — behind the "Flat map" switch — an Equal
 * Earth map, plus a dot for each place visitors who accepted analytics
 * came from. It is drawn as SVG with d3-geo and topojson-client
 * (vendored, analytics/static/analytics/vendor/), from two sources:
 *
 * - the JSON in <script id="analytics-globe-data">, which the view writes
 *   (analytics/reports.py, globe()): the countries with their counts,
 *   shares, colour classes and previous-period figures, the city dots, and
 *   the address of the map file;
 * - the map file itself (analytics/static/analytics/geo/), fetched from
 *   the address in that JSON, never from a path written here, because
 *   production gives it a hashed name.
 *
 * The markup it brings to life is analytics/templates/analytics/admin/
 * includes/globe.html, whose comment lists the hooks. The Countries and
 * Cities lists beside the globe are its table — every number on the map is
 * in them — so nothing here is the only way to read a figure: the globe
 * answers "where", the lists "how much".
 *
 * What it does, as decided (D112):
 * - colours from CSS custom properties (dashboard.css), so the map follows
 *   the admin's light and dark themes with no script involved;
 * - a tooltip on hover, on a tap, and when a row of the Countries list is
 *   pointed at or focused, which also turns the globe to that country; the
 *   tooltip can be hovered itself and Escape closes it (WCAG 1.4.13);
 * - a click on a country with views filters the dashboard by it, exactly
 *   as the list's link does;
 * - drag and the arrow keys turn the globe; a short eased turn to a
 *   country, instant when the visitor prefers reduced motion;
 * - a dot for a country too small to see, and for the twelve territories
 *   the map has no shape for;
 * - islands of a country with views that the page-colour border would
 *   swamp drawn again in the country's colour (patch 03);
 * - an opt-in "Rotate" (one turn a minute), never offered under reduced
 *   motion, stopped by any drag, click or key press;
 * - the chosen view (globe or flat) remembered in this browser.
 *
 * Labels come from data (country names, city names from visitors'
 * locations), so every piece of text is set with textContent — nothing
 * from the data is ever handed to the HTML parser.
 *
 * It also hides the Countries list's rows past the first ten behind a
 * "Show all N countries" button: without this script every row shows.
 */

(function () {
    "use strict";

    /* ── Settings ───────────────────────────────────────────────────────── */

    /* A turn to a country (a row pointed at, Reset view), in ms. */
    var TURN_MS = 600;
    /* Degrees per arrow key press; three times that with Shift. */
    var KEY_STEP = 10;
    /* "Rotate": one turn a minute (D112, 12). */
    var SPIN_DEGREES_PER_MS = 360 / 60000;
    /*
     * A country with views whose shape would cover less than this many
     * square pixels, seen face on, is drawn as a dot as well: smaller than
     * about 10 × 10 px it is too small to see, let alone point at. Face on
     * rather than as drawn, so dots do not come and go as the globe turns.
     */
    var DOT_AREA = 100;
    /* A dot is 8px across (the smallest mark the chart guidance allows). */
    var DOT_RADIUS = 4;
    /*
     * An island of a country with views (a part of its shape with no
     * border on another) is drawn again in its class colour when the 1px
     * page-colour border round every shape would cover more than this
     * fraction of it — half the border's width along its whole coast,
     * against its area, seen face on: more than half the island. A round
     * island qualifies when under about 4px across (12.6 px²), a long thin
     * one like each of the Andamans when larger; Sri Lanka on a
     * desktop-sized globe (about 10px across, 32%) keeps its border,
     * which leaves its colour plain to see.
     */
    var ISLAND_COVER = 0.5;
    /* The pointer picks a dot within this distance: a 24px target. */
    var HIT_RADIUS = 12;
    /* City dots: 8 to 12px across, by the square root of their views —
       small, because a busy region has many of them close together.
       The part above 8px shrinks with the globe — full on a globe of
       radius FULL_GLOBE px (the desktop size), down to CITY_SCALE[0] of it
       on a phone's globe and on the flat map — so a smaller drawing is not
       covered by its dots. Never below 8px: the smallest mark the chart
       guidance allows, as for DOT_RADIUS. */
    var CITY_RADIUS = [4, 6];
    var CITY_SCALE = [0.6, 1];
    var FULL_GLOBE = 252;
    /* A press that moves less than this is a click, not a drag (px). */
    var DRAG_START = 4;
    /* Room round the globe for its glow and the outlines (px). */
    var MARGIN = 20;
    /* How far the glow reaches beyond the globe's rim (px). */
    var GLOW = 18;
    /* The dark theme's stars: how many, and the seed that places them, so
       they are the same on every render and every visit. */
    var STARS = 120;
    var STAR_SEED = 107;
    /* How long the tooltip waits before closing once the pointer leaves
       what it describes, so the pointer can move onto it (ms). */
    var HIDE_DELAY = 300;
    /* Where this browser remembers the chosen view. */
    var STORE_KEY = "analytics-globe-view";

    var HALF_PI = Math.PI / 2;
    var SPHERE = { type: "Sphere" };
    var SVG_NS = "http://www.w3.org/2000/svg";

    /*
     * Wagtail's admin puts the extra_js block in the page *before* the
     * main content, so at this point the figure does not exist yet. Wait
     * for the document.
     */
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }

    function start() {
        showAllButtons();

        var figure = document.querySelector("[data-globe]");
        var source = document.getElementById("analytics-globe-data");
        if (!figure || !source) {
            return;
        }
        var stage = figure.querySelector("[data-globe-stage]");
        var data = JSON.parse(source.textContent);

        if (!window.d3 || !d3.geoOrthographic || !window.topojson || !window.fetch || !stage) {
            unavailable(figure, stage);
            return;
        }

        fetch(data.mapUrl, { credentials: "same-origin" })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error("The map file answered " + response.status);
                }
                return response.json();
            })
            .then(function (topology) {
                globe(figure, stage, data, topology);
            })
            .catch(function (error) {
                /* Say so on the page, and leave the reason for whoever
                   looks in the console. The lists still have every number. */
                unavailable(figure, stage);
                if (window.console) {
                    console.error(error);
                }
            });
    }

    /*
     * Without the map: a sentence in its place, and no controls that would
     * do nothing.
     */
    function unavailable(figure, stage) {
        var toolbar = figure.querySelector(".analytics-globe__toolbar");
        var help = figure.querySelector(".analytics-globe__help");
        if (toolbar) {
            toolbar.hidden = true;
        }
        if (help) {
            help.hidden = true;
        }
        if (stage) {
            var message = document.createElement("p");
            message.className = "analytics-globe__message";
            message.textContent = "The map could not be drawn. The Countries and Cities lists have the same numbers.";
            stage.textContent = "";
            stage.appendChild(message);
            stage.style.aspectRatio = "auto";
        }
    }

    /* ── "Show all N countries" (D112, 15) ──────────────────────────────── */

    /*
     * A list rendered with every row marks those past the first few
     * data-extra and carries a hidden "Show all" button (top_list.html).
     * Hide the extra rows and offer the button; pressing it shows them and
     * moves focus to the first of them, so the keyboard carries on where
     * the new rows begin instead of from a button that has gone.
     */
    function showAllButtons() {
        document.querySelectorAll("[data-show-all]").forEach(function (button) {
            var table = document.getElementById(button.getAttribute("aria-controls"));
            var extra = table ? table.querySelectorAll("tr[data-extra]") : [];
            if (!extra.length) {
                return;
            }
            extra.forEach(function (row) {
                row.hidden = true;
            });
            button.hidden = false;
            button.addEventListener("click", function () {
                extra.forEach(function (row) {
                    row.hidden = false;
                });
                button.hidden = true;
                var link = extra[0].querySelector("a");
                if (link) {
                    link.focus();
                }
            });
        });
    }

    /* ── The globe ──────────────────────────────────────────────────────── */

    function globe(figure, stage, data, topology) {
        var tooltip = figure.querySelector("[data-globe-tooltip]");
        var help = document.getElementById(stage.getAttribute("aria-describedby"));
        var title = document.getElementById(stage.getAttribute("aria-labelledby"));
        var helpText = help ? help.textContent : "";
        var titleText = title ? title.textContent : "";
        var viewButtons = figure.querySelectorAll("[data-globe-view]");
        var rotateButton = figure.querySelector("[data-globe-rotate]");
        var resetButton = figure.querySelector("[data-globe-reset]");
        var reduceMotion = window.matchMedia
            ? window.matchMedia("(prefers-reduced-motion: reduce)")
            : { matches: false };

        /* ── The data, by country ── */

        var counts = {};
        data.countries.forEach(function (country) {
            counts[country.code] = country;
        });

        /*
         * One "place" per country code: its shapes (a code can have more
         * than one — Australia has four, France and Brazil two), its total
         * area on the sphere, the point to put its dot at and turn the globe
         * to (the label point of its largest shape, or the territory's own
         * point), its name, and its row of the data (null with no views).
         */
        var places = {};
        function place(code) {
            if (!places[code]) {
                places[code] = { code: code, features: [], area: 0, largest: -1, at: null, territory: false, name: code };
            }
            return places[code];
        }

        var features = topojson.feature(topology, topology.objects.countries).features;
        features.forEach(function (feature) {
            var properties = feature.properties;
            /* For skipping shapes wholly on the far side without drawing
               them: a circle on the sphere that holds the whole shape. */
            var circle = boundingCircle(feature);
            feature.centre = circle.centre;
            feature.reach = circle.radius;
            if (!properties.iso2) {
                /* The six areas Natural Earth gives no code: drawn, never
                   coloured. */
                return;
            }
            var entry = place(properties.iso2);
            var area = d3.geoArea(feature);
            entry.features.push(feature);
            entry.area += area;
            if (area > entry.largest) {
                entry.largest = area;
                entry.at = [properties.lx, properties.ly];
                entry.name = properties.name;
            }
        });
        /* The twelve codes with no shape of their own here: a point each. */
        topojson.feature(topology, topology.objects.territories).features.forEach(function (point) {
            var entry = place(point.properties.iso2);
            entry.at = point.geometry.coordinates;
            entry.territory = true;
            entry.name = point.properties.name;
        });
        Object.keys(places).forEach(function (code) {
            var entry = places[code];
            entry.data = counts[code] || null;
            if (entry.data) {
                /* The same name as the Countries list (tzdata's), not Natural
                   Earth's. */
                entry.name = entry.data.name;
            }
            entry.shape = { type: "FeatureCollection", features: entry.features };
        });

        /*
         * Small islands (D112, patch 03). Every shape is drawn with a 1px
         * border in the page colour — the gaps between countries, and the
         * coastline that keeps the pale no-views land apart from the ocean
         * (1.16:1 in the light theme). Half of that border lies inside the
         * shape, so on a part only a few pixels across (the Andaman and
         * Nicobar Islands, Lakshadweep, the Maldives) it covers most of the
         * fill, or all of it, and the island reads as a pale speck instead
         * of its country's colour.
         *
         * So every island of every country with views is measured here,
         * once: its area and its coastline's length on the sphere.
         * pickIslands() decides at each size which of them the border
         * would swamp (ISLAND_COVER), and render() draws those again over
         * the land, one path per colour class, in that colour with a
         * border of the same colour, which paints the page-colour one out.
         * Larger land keeps its page-colour coast; islands of countries
         * with no views stay as they are.
         *
         * Only islands: parts whose outline is all coast. A small country
         * on the mainland (Qatar, Kuwait, Switzerland) or a part with a
         * long ragged coast (Bangladesh's) can score as high, but drawing
         * it again would paint over its borders with its neighbours. In
         * the map's topology a coast is an arc used by one shape only, a
         * border an arc two shapes share; the features are in the same
         * order as the topology's geometries, and their polygons in the
         * same order as each geometry's arcs.
         */
        var geometries = topology.objects.countries.geometries;
        var arcUses = {};
        geometries.forEach(function (geometry) {
            eachArc(geometry.arcs || [], function (arc) {
                var index = arc < 0 ? ~arc : arc;
                arcUses[index] = (arcUses[index] || 0) + 1;
            });
        });
        var parts = [];
        features.forEach(function (feature, index) {
            var entry = places[feature.properties.iso2];
            var geometry = feature.geometry;
            if (!entry || !entry.data || !geometry) {
                return;
            }
            var multi = geometry.type === "MultiPolygon";
            var polygons = multi ? geometry.coordinates : geometry.type === "Polygon" ? [geometry.coordinates] : [];
            var arcs = multi ? geometries[index].arcs : [geometries[index].arcs];
            polygons.forEach(function (polygon, number) {
                var coast = true;
                eachArc(arcs[number][0], function (arc) {
                    coast = coast && arcUses[arc < 0 ? ~arc : arc] === 1;
                });
                if (!coast) {
                    return;
                }
                var part = { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: polygon } };
                var area = d3.geoArea(part);
                if (area > 2 * Math.PI) {
                    /* A ring wound the other way reads as the rest of
                       the sphere; the part is the small side. */
                    area = 4 * Math.PI - area;
                }
                var circle = boundingCircle(part);
                parts.push({
                    coordinates: polygon,
                    bin: entry.data.bin,
                    area: area,
                    coast: d3.geoLength(part),
                    centre: circle.centre,
                    reach: circle.radius
                });
            });
        });

        /* City dots, busiest first, so the smaller ones are drawn on top.
           Each one's size within CITY_RADIUS is set by sizeCities(), as the
           drawing's size allows; here only its weight, 0 to 1. */
        var busiest = data.cities.length ? data.cities[0].views : 1;
        var cities = data.cities.map(function (city, index) {
            return {
                index: index,
                city: city,
                at: [city.lon, city.lat],
                weight: Math.sqrt(city.views / busiest),
                radius: CITY_RADIUS[0],
                xy: null
            };
        });

        /* ── Projections ── */

        var orthographic = d3.geoOrthographic().clipAngle(90);
        var equalEarth = d3.geoEqualEarth();
        var path = d3.geoPath();
        if (path.digits) {
            /* A tenth of a pixel is all a screen can show: shorter path
               strings, quicker to build and to parse on every frame. */
            path.digits(1);
        }

        /* ── State ── */

        /* The globe's rotation, as d3 takes it: [λ, φ], the negative of the
           longitude and latitude at its centre. */
        var home = homeRotation();
        var rotation = home.slice();
        /* The flat map turns only east–west. */
        var flatLambda = 0;
        var view = "globe";
        var width = 0;
        var height = 0;
        var radius = 0;
        /* Square pixels per steradian on screen, to size up a country. */
        var pxPerSteradian = 0;
        var frame = 0;
        var turnFrame = 0;
        var spinFrame = 0;
        var spinClock = null;
        /* Whether Rotate is on; it pauses (spinFrame 0) while the map is
           out of view, and carries on when it is back. */
        var spinning = false;
        /* Whether any of the map's box is on screen. */
        var inView = true;
        /* What the tooltip and the outline describe:
           {kind: "country"|"city", code|index, from: "pointer"|"row"|"focus", x, y}. */
        var active = null;
        /* What Escape closed: it stays closed until the pointer moves to
           something else. */
        var dismissed = "";
        var hideTimer = 0;
        var drag = null;
        var dots = [];
        /* The islands of countries with views drawn again at this size
           (pickIslands()). */
        var islands = [];
        var activeRow = null;
        var describedLink = null;
        /* The Countries row whose link has keyboard focus, as
           {code, link}; null when none has. */
        var focusedRow = null;
        var tooltipSize = [0, 0];

        /* ── The drawing ── */

        function node(name, attributes, parent) {
            var element = document.createElementNS(SVG_NS, name);
            Object.keys(attributes).forEach(function (attribute) {
                element.setAttribute(attribute, attributes[attribute]);
            });
            if (parent) {
                parent.appendChild(element);
            }
            return element;
        }

        /*
         * Hidden from assistive technology: the lists beside it are the
         * accessible version of every number here, and the stage (the box
         * round it) is the one Tab stop with its name and instructions.
         */
        var svg = node("svg", { "class": "analytics-globe__svg", "aria-hidden": "true", focusable: "false" });
        var gradient = node("radialGradient", { id: "analytics-globe-glow" }, node("defs", {}, svg));
        node("stop", { "class": "analytics-globe__glow-stop", offset: "0" }, gradient);
        var glowRim = node("stop", { "class": "analytics-globe__glow-stop", offset: "0.9" }, gradient);
        node("stop", { "class": "analytics-globe__glow-stop analytics-globe__glow-stop--end", offset: "1" }, gradient);

        /* Back to front: stars, glow, ocean, land, small islands drawn
           again (pickIslands()), rim, outlines, dots, rings round the
           chosen dot. Of the dots, the cities first and the
           countries' dots over them: a capital's city dot often sits on its
           country's dot, which must stay visible (and reachable, see
           pick()). */
        var stars = node("g", { "class": "analytics-globe__stars" }, svg);
        var glow = node("circle", { "class": "analytics-globe__glow", fill: "url(#analytics-globe-glow)" }, svg);
        var sphere = node("path", { "class": "analytics-globe__sphere" }, svg);
        var land = node("g", { "class": "analytics-globe__countries" }, svg);
        var shapes = features.map(function (feature, index) {
            var entry = places[feature.properties.iso2];
            return node("path", {
                "class": "analytics-globe__country",
                "data-bin": entry && entry.data ? String(entry.data.bin) : "none",
                "data-index": String(index)
            }, land);
        });
        /* The small islands, over the land and under everything else:
           one path per colour class, so a frame builds five paths, not
           one per island. Like the dots, they let the pointer through
           to the country beneath (the CSS), so pointing at an island
           still finds its country. */
        var islandLayer = node("g", { "class": "analytics-globe__islands" }, svg);
        var islandPaths = data.breaks.concat([null]).map(function (unused, bin) {
            return node("path", { "class": "analytics-globe__island", "data-bin": String(bin) }, islandLayer);
        });
        var rim = node("path", { "class": "analytics-globe__rim" }, svg);

        /* Two-tone outlines: a page-colour halo under the admin's ink. */
        var outlines = node("g", { "class": "analytics-globe__outlines" }, svg);
        function outline(variant) {
            return [
                node("path", { "class": "analytics-globe__outline analytics-globe__outline--halo " + variant }, outlines),
                node("path", { "class": "analytics-globe__outline analytics-globe__outline--ink " + variant }, outlines)
            ];
        }
        var selectedOutline = outline("analytics-globe__outline--selected");
        var activeOutline = outline("");

        var cityLayer = node("g", { "class": "analytics-globe__cities" }, svg);
        cities.forEach(function (city) {
            city.node = node("circle", { "class": "analytics-globe__city", r: city.radius.toFixed(1) }, cityLayer);
        });
        var marks = node("g", { "class": "analytics-globe__marks" }, svg);

        var rings = node("g", { "class": "analytics-globe__rings" }, svg);
        function ring(variant) {
            return [
                node("circle", { "class": "analytics-globe__outline analytics-globe__outline--halo " + variant }, rings),
                node("circle", { "class": "analytics-globe__outline analytics-globe__outline--ink " + variant }, rings)
            ];
        }
        var selectedRing = ring("analytics-globe__outline--selected");
        var activeRing = ring("");

        stage.appendChild(svg);

        function projection() {
            return view === "globe" ? orthographic : equalEarth;
        }

        /* The point on the sphere at the globe's centre. */
        function centre() {
            return [-rotation[0], -rotation[1]];
        }

        /* Where a point is drawn, or null on the far side of the globe. */
        function project(at) {
            if (!at) {
                return null;
            }
            if (view === "globe" && d3.geoDistance(at, centre()) > HALF_PI - 0.01) {
                return null;
            }
            return projection()(at);
        }

        /*
         * Size the drawing to the stage. The stage's own CSS sets its box (a
         * square for the globe, 2:1 for the flat map); the SVG is laid over
         * it, so drawing never changes the box it was measured from.
         */
        function fit() {
            width = stage.clientWidth;
            height = stage.clientHeight;
            if (!width || !height) {
                return false;
            }
            svg.setAttribute("width", width);
            svg.setAttribute("height", height);
            svg.setAttribute("viewBox", "0 0 " + width + " " + height);
            if (view === "globe") {
                radius = Math.max(10, Math.min(width, height) / 2 - MARGIN);
                orthographic.translate([width / 2, height / 2]).scale(radius).rotate(rotation);
                path.projection(orthographic);
                /* Seen face on, a globe of radius r shows r² px² per
                   steradian at its centre. */
                pxPerSteradian = radius * radius;
                glow.setAttribute("cx", width / 2);
                glow.setAttribute("cy", height / 2);
                glow.setAttribute("r", radius + GLOW);
                glowRim.setAttribute("offset", (radius / (radius + GLOW)).toFixed(3));
                glow.removeAttribute("display");
            } else {
                equalEarth.rotate([flatLambda, 0]).fitExtent(
                    [[MARGIN / 2, MARGIN / 2], [width - MARGIN / 2, height - MARGIN / 2]],
                    SPHERE
                );
                path.projection(equalEarth);
                /* Equal Earth keeps areas in proportion everywhere. */
                pxPerSteradian = path.area(SPHERE) / (4 * Math.PI);
                glow.setAttribute("display", "none");
            }
            drawStars();
            makeDots();
            pickIslands();
            sizeCities();
            return true;
        }

        /*
         * Which parts of countries with views the page-colour border would
         * swamp at this size (see the parts, above): half the border's
         * width along the coast, against the area, both in pixels as seen
         * face on — so, like the dots, the choice does not change as the
         * globe turns, only with its size and the view.
         */
        function pickIslands() {
            var pxPerRadian = Math.sqrt(pxPerSteradian);
            islands = parts.filter(function (part) {
                var areaPx = part.area * pxPerSteradian;
                return areaPx <= 0 || 0.5 * part.coast * pxPerRadian > ISLAND_COVER * areaPx;
            });
        }

        /*
         * The city dots' sizes for this drawing (see CITY_SCALE): the
         * globe's radius against the desktop size, and the smallest scale
         * on the flat map, where the whole world shares the width.
         */
        function sizeCities() {
            var scale = view === "globe" ? clamp(radius / FULL_GLOBE, CITY_SCALE[0], CITY_SCALE[1]) : CITY_SCALE[0];
            cities.forEach(function (city) {
                city.radius = CITY_RADIUS[0] + (CITY_RADIUS[1] - CITY_RADIUS[0]) * city.weight * scale;
                city.node.setAttribute("r", city.radius.toFixed(1));
            });
        }

        /*
         * The dark theme's stars (the CSS shows them in the dark theme only):
         * a fixed seed, so the same sky every time, and still. Globe view
         * only; none where the globe and its glow would cover them.
         */
        function drawStars() {
            stars.textContent = "";
            if (view !== "globe") {
                return;
            }
            var random = seeded(STAR_SEED);
            for (var i = 0; i < STARS; i++) {
                var x = random() * width;
                var y = random() * height;
                var size = 0.4 + random() * 0.7;
                var opacity = 0.25 + random() * 0.5;
                if (Math.hypot(x - width / 2, y - height / 2) < radius + GLOW) {
                    continue;
                }
                node("circle", {
                    cx: x.toFixed(1),
                    cy: y.toFixed(1),
                    r: size.toFixed(2),
                    "fill-opacity": opacity.toFixed(2)
                }, stars);
            }
        }

        /*
         * Which countries with views are dots: the territories always, and
         * any country too small to see at this size. Made again whenever
         * the size or the view changes, since that changes what is small.
         */
        function makeDots() {
            marks.textContent = "";
            dots = [];
            data.countries.forEach(function (country) {
                var entry = places[country.code];
                if (!entry || !entry.at) {
                    return;
                }
                if (!entry.territory && entry.area * pxPerSteradian >= DOT_AREA) {
                    return;
                }
                dots.push({
                    place: entry,
                    radius: DOT_RADIUS,
                    xy: null,
                    node: node("circle", {
                        "class": "analytics-globe__mark",
                        r: DOT_RADIUS,
                        "data-bin": String(country.bin)
                    }, marks)
                });
            });
        }

        function placeMark(mark) {
            mark.xy = project(mark.at || mark.place.at);
            if (mark.xy) {
                mark.node.setAttribute("cx", mark.xy[0].toFixed(1));
                mark.node.setAttribute("cy", mark.xy[1].toFixed(1));
                mark.node.removeAttribute("visibility");
            } else {
                mark.node.setAttribute("visibility", "hidden");
            }
        }

        /*
         * Draw everything for the current rotation. Called at most once a
         * frame (schedule), or directly by the turn and Rotate animations,
         * which already run once a frame.
         */
        function render() {
            if (frame) {
                cancelAnimationFrame(frame);
                frame = 0;
            }
            var globeView = view === "globe";
            var middle = centre();
            if (globeView) {
                orthographic.rotate(rotation);
            } else {
                equalEarth.rotate([flatLambda, 0]);
            }
            var edge = path(SPHERE) || "";
            sphere.setAttribute("d", edge);
            rim.setAttribute("d", edge);

            for (var i = 0; i < features.length; i++) {
                var feature = features[i];
                /* A shape wholly on the far side is not drawn at all (and so
                   cannot be pointed at); the rest d3 clips at the rim. */
                var near = !globeView || d3.geoDistance(feature.centre, middle) - feature.reach < HALF_PI + 0.01;
                shapes[i].setAttribute("d", near ? path(feature) || "" : "");
            }
            drawIslands(globeView, middle);
            dots.forEach(placeMark);
            cities.forEach(placeMark);
            drawOutlines();
            if (active && active.from !== "pointer") {
                placeTooltip();
            }
        }

        /*
         * The small islands, gathered by colour class into one MultiPolygon
         * each; those wholly on the far side are left out, as the land's
         * shapes are.
         */
        function drawIslands(globeView, middle) {
            var byBin = islandPaths.map(function () {
                return [];
            });
            for (var i = 0; i < islands.length; i++) {
                var island = islands[i];
                if (!globeView || d3.geoDistance(island.centre, middle) - island.reach < HALF_PI + 0.01) {
                    byBin[island.bin].push(island.coordinates);
                }
            }
            for (var bin = 0; bin < islandPaths.length; bin++) {
                islandPaths[bin].setAttribute("d", byBin[bin].length
                    ? path({ type: "MultiPolygon", coordinates: byBin[bin] }) || ""
                    : "");
            }
        }

        function schedule() {
            if (!frame) {
                frame = requestAnimationFrame(render);
            }
        }

        function setOutline(pair, shape) {
            var d = shape ? path(shape) || "" : "";
            pair[0].setAttribute("d", d);
            pair[1].setAttribute("d", d);
        }

        function setRing(pair, mark, extra) {
            if (mark && mark.xy) {
                pair.forEach(function (circle) {
                    circle.setAttribute("cx", mark.xy[0].toFixed(1));
                    circle.setAttribute("cy", mark.xy[1].toFixed(1));
                    circle.setAttribute("r", (mark.radius + extra).toFixed(1));
                    circle.removeAttribute("visibility");
                });
            } else {
                pair.forEach(function (circle) {
                    circle.setAttribute("visibility", "hidden");
                });
            }
        }

        function dotOf(entry) {
            for (var i = 0; i < dots.length; i++) {
                if (dots[i].place === entry) {
                    return dots[i];
                }
            }
            return null;
        }

        /*
         * The selected country (the dashboard's ?country= filter) keeps a
         * ring; the country or dot the tooltip describes gets one too —
         * thicker when it came from the keyboard.
         */
        function drawOutlines() {
            var selected = data.selected ? places[data.selected] : null;
            setOutline(selectedOutline, selected ? selected.shape : null);
            setRing(selectedRing, selected ? dotOf(selected) : null, 3);

            var entry = active && active.kind === "country" ? places[active.code] : null;
            var city = active && active.kind === "city" ? cities[active.index] : null;
            var focus = !!active && active.from === "focus";
            activeOutline.concat(activeRing).forEach(function (element) {
                element.classList.toggle("analytics-globe__outline--focus", focus);
            });
            setOutline(activeOutline, entry ? entry.shape : null);
            setRing(activeRing, city || (entry ? dotOf(entry) : null), 3);
        }

        /* ── Tooltip ── */

        function keyOf(target) {
            if (!target) {
                return "";
            }
            return target.kind + ":" + (target.kind === "city" ? target.index : target.code);
        }

        function count(n) {
            return n.toLocaleString("en-US") + (n === 1 ? " page view" : " page views");
        }

        function line(className, text) {
            var p = document.createElement("p");
            if (className) {
                p.className = className;
            }
            p.textContent = text;
            tooltip.appendChild(p);
            return p;
        }

        /* The name, after a short stroke of its colour (a line key). */
        function nameLine(text, bin) {
            var p = line("analytics-globe__tooltip-name", "");
            var key = document.createElement("span");
            key.className = "analytics-globe__key";
            key.setAttribute("data-bin", bin);
            key.setAttribute("aria-hidden", "true");
            p.appendChild(key);
            p.appendChild(document.createTextNode(text));
        }

        /* "1,281 in the 30 days before (▲ 17%)", the dashboard's notation. */
        function previousText(country) {
            if (country.previous === 0) {
                return "None in " + data.comparison;
            }
            var text = country.previous.toLocaleString("en-US") + " in " + data.comparison;
            if (country.change === 0) {
                return text + " (no change)";
            }
            if (country.change !== null) {
                text += " (" + (country.change > 0 ? "▲ " : "▼ ") + Math.abs(country.change) + "%)";
            }
            return text;
        }

        /*
         * That line in the tooltip. After the change, words only a screen
         * reader hears — "more than" / "less than", as the dashboard's own
         * {% change %} tag adds — since the arrow alone is read out as a
         * shape, or not at all, and this tooltip is what a focused row's
         * link is described by.
         */
        function previousLine(country) {
            var p = line("analytics-globe__tooltip-meta", previousText(country));
            if (country.previous && country.change) {
                var words = document.createElement("span");
                words.className = "w-sr-only";
                words.textContent = country.change > 0 ? " more than" : " less than";
                /* Inside the bracket, after the percentage. */
                var text = p.firstChild;
                text.textContent = text.textContent.slice(0, -1);
                p.appendChild(words);
                p.appendChild(document.createTextNode(")"));
            }
        }

        function fillTooltip(target, touch) {
            tooltip.textContent = "";
            if (target.kind === "city") {
                var city = cities[target.index].city;
                line("analytics-globe__tooltip-value", count(city.views));
                nameLine(city.label, "city");
                /* The other names DB-IP gave places this town holds, so its
                   total can be found in the Cities list's rows. */
                if (city.places && city.places.length) {
                    line("analytics-globe__tooltip-meta", "Includes " + city.places.join(", ") +
                        (city.placesMore ? " and " + city.placesMore + " more" : ""));
                }
                line("analytics-globe__tooltip-meta", "Visitors who accepted analytics");
            } else {
                var entry = places[target.code];
                var country = entry.data;
                if (!country) {
                    line("analytics-globe__tooltip-value", "No page views");
                    nameLine(entry.name, "none");
                } else {
                    line("analytics-globe__tooltip-value", count(country.views));
                    nameLine(country.name, String(country.bin));
                    /* The Countries list's own figure (it shows none under
                       1%, which rounds to 0) — unless that figure would
                       sit in another colour class than the country's, when
                       it has one decimal instead ("0.7%"): worked out by
                       the view (reports.globe_share_text()). */
                    line("", country.shareText + " of all page views");
                    if (data.comparable && country.previous !== null) {
                        previousLine(country);
                    }
                }
                if (target.code === data.selected) {
                    line("analytics-globe__tooltip-hint", "The dashboard is showing only this country.");
                } else if (country && target.from === "pointer") {
                    line("analytics-globe__tooltip-hint", touch
                        ? "Tap again to show only this country"
                        : "Click to show only this country");
                }
            }
            tooltipSize = [tooltip.offsetWidth, tooltip.offsetHeight];
        }

        /*
         * Beside the point it describes: where the pointer met it, or — for a
         * row of the list — the country's own point, followed as the globe
         * turns. Kept inside the figure, flipped to the other side when there
         * is no room.
         */
        function placeTooltip() {
            if (!active || tooltip.hidden) {
                return;
            }
            var point;
            if (active.from === "pointer") {
                point = [active.x, active.y];
            } else {
                point = project(active.kind === "city" ? cities[active.index].at : places[active.code].at) ||
                    [width / 2, height / 2];
            }
            var gap = 14;
            var x = stage.offsetLeft + point[0];
            var y = stage.offsetTop + point[1];
            var left = x + gap;
            var top = y + gap;
            var room = figure.clientWidth - tooltipSize[0] - 4;
            if (left > room) {
                left = x - gap - tooltipSize[0];
            }
            if (top + tooltipSize[1] > stage.offsetTop + height) {
                top = y - gap - tooltipSize[1];
            }
            tooltip.style.left = Math.max(4, Math.min(left, room)) + "px";
            tooltip.style.top = Math.max(stage.offsetTop, top) + "px";
        }

        function show(target, touch) {
            clearTimeout(hideTimer);
            var same = keyOf(target) === keyOf(active) && active.from === target.from && !tooltip.hidden;
            /* A focused row's link is described by the tooltip only while
               the tooltip is about that row's country: the pointer showing
               another one must not become the link's description. */
            if (describedLink && (target.kind !== "country" || !focusedRow || target.code !== focusedRow.code)) {
                describe(null);
            }
            active = target;
            tooltip.hidden = false;
            if (!same) {
                fillTooltip(target, touch);
            }
            placeTooltip();
            highlightRow(target.kind === "country" ? target.code : null);
            drawOutlines();
        }

        function hide() {
            clearTimeout(hideTimer);
            active = null;
            tooltip.hidden = true;
            highlightRow(null);
            describe(null);
            drawOutlines();
        }

        function hideSoon() {
            clearTimeout(hideTimer);
            if (active) {
                hideTimer = setTimeout(release, HIDE_DELAY);
            }
        }

        /*
         * The pointer has left what the tooltip describes. If a row of the
         * Countries list still has keyboard focus, the tooltip goes back to
         * that row's country (keyboard focus has not moved, so neither
         * should what it is described by); otherwise it closes.
         */
        function release() {
            if (focusedRow && document.activeElement === focusedRow.link) {
                pointRow(focusedRow.code, "focus", focusedRow.link);
            } else {
                hide();
            }
        }

        /* Escape: closed until the pointer moves to something else. */
        function dismiss() {
            if (active) {
                dismissed = keyOf(active);
                hide();
            }
        }

        /* The pointer may rest on the tooltip itself (WCAG 1.4.13). */
        tooltip.addEventListener("pointerenter", function () {
            clearTimeout(hideTimer);
        });
        tooltip.addEventListener("pointerleave", function (event) {
            if (event.pointerType === "mouse" && active && active.from === "pointer") {
                hideSoon();
            }
        });
        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape" && !tooltip.hidden) {
                dismiss();
            }
        });
        /* A tap anywhere else closes a tooltip a tap opened. */
        document.addEventListener("pointerdown", function (event) {
            if (active && active.from === "pointer" && !svg.contains(event.target) && !tooltip.contains(event.target)) {
                hide();
            }
        });

        /* ── The Countries list, linked to the globe ── */

        var rows = {};
        var table = document.getElementById("list-countries-table");
        /* The list's "Show all" button, which stands in for a row it still
           hides (highlightRow). */
        var showAll = table ? document.querySelector('[data-show-all][aria-controls="' + table.id + '"]') : null;
        if (table) {
            table.querySelectorAll("tbody tr[data-country]").forEach(function (row) {
                var code = row.getAttribute("data-country");
                rows[code] = row;
                row.addEventListener("mouseenter", function () {
                    pointRow(code, "row", null);
                });
                row.addEventListener("mouseleave", function () {
                    leaveRow(code);
                });
                row.addEventListener("focusin", function (event) {
                    focusedRow = { code: code, link: event.target };
                    pointRow(code, "focus", event.target);
                });
                row.addEventListener("focusout", function () {
                    focusedRow = null;
                    leaveRow(code);
                });
            });
        }

        function highlightRow(code) {
            var row = code ? rows[code] : null;
            /* A row still behind "Show all" cannot be seen: mark the button
               instead, so the country on the globe still leads somewhere. */
            if (row && row.hidden && showAll && !showAll.hidden) {
                row = showAll;
            }
            if (row === activeRow) {
                return;
            }
            if (activeRow) {
                activeRow.classList.remove("is-globe-active");
            }
            activeRow = row || null;
            if (activeRow) {
                activeRow.classList.add("is-globe-active");
            }
        }

        /* A focused row's link is described by the tooltip, so a screen
           reader hears the previous period too, which the list lacks. */
        function describe(link) {
            if (describedLink && describedLink !== link) {
                describedLink.removeAttribute("aria-describedby");
            }
            describedLink = link;
            if (link) {
                link.setAttribute("aria-describedby", tooltip.id);
            }
        }

        function pointRow(code, from, focused) {
            var entry = places[code];
            if (!entry || !entry.at) {
                return;
            }
            dismissed = "";
            show({ kind: "country", code: code, from: from });
            if (focused && focused.tagName === "A") {
                describe(focused);
            }
            turnTo(entry.at);
        }

        function leaveRow(code) {
            if (active && active.kind === "country" && active.code === code && active.from !== "pointer") {
                release();
            }
        }

        /* ── Pointer: hover, drag, click ── */

        /* The pointer's position in the drawing's own pixels. */
        function local(event) {
            var box = svg.getBoundingClientRect();
            return [event.clientX - box.left, event.clientY - box.top];
        }

        /* The visible dot in `list` nearest `point`, within `reach` px (or
           the dot's own size and ring, if that is larger); else null. */
        function nearest(list, point, reach) {
            var best = null;
            var bestDistance = Infinity;
            list.forEach(function (mark) {
                if (!mark.xy) {
                    return;
                }
                var distance = Math.hypot(mark.xy[0] - point[0], mark.xy[1] - point[1]);
                if (distance <= Math.max(reach, mark.radius + 2) && distance < bestDistance) {
                    best = mark;
                    bestDistance = distance;
                }
            });
            return best;
        }

        /*
         * What is under the pointer: the nearest city dot within 12px, else
         * the nearest country dot, else the country shape itself — so every
         * dot is a 24px target, whatever its size.
         *
         * With a city dot and a country dot both in reach, the nearer
         * centre wins, the country's on a tie. A capital's city dot often
         * sits on or beside its country's dot (Doha on Qatar's, Singapore
         * on Singapore's), and taking the city first made those countries'
         * tooltips and filters unreachable on the map; the country's dot is
         * drawn on top, so pointing at what is seen picks it.
         */
        function pick(event) {
            var point = local(event);
            var city = nearest(cities, point, HIT_RADIUS);
            var dot = nearest(dots, point, HIT_RADIUS);
            if (dot && (!city || distance(dot, point) <= distance(city, point))) {
                return { kind: "country", code: dot.place.code };
            }
            if (city) {
                return { kind: "city", index: city.index };
            }
            var element = document.elementFromPoint(event.clientX, event.clientY);
            if (element && element.parentNode === land) {
                var code = features[Number(element.getAttribute("data-index"))].properties.iso2;
                if (code && places[code]) {
                    return { kind: "country", code: code };
                }
            }
            return null;
        }

        /*
         * The pointer moved over the map (not dragging): show what is under
         * it, unless that is what Escape just closed, or what is already
         * shown — then only keep it open. Nothing under it: close soon.
         */
        function hover(event) {
            var hit = pick(event);
            if (!hit) {
                hideSoon();
                return;
            }
            if (keyOf(hit) === dismissed) {
                return;
            }
            dismissed = "";
            if (keyOf(hit) === keyOf(active) && active.from === "pointer") {
                clearTimeout(hideTimer);
                return;
            }
            var point = local(event);
            hit.from = "pointer";
            hit.x = point[0];
            hit.y = point[1];
            show(hit, false);
        }

        /* Filter the dashboard by a country with views, as its row's link
           does. */
        function drillTo(hit) {
            if (hit.kind !== "country" || hit.code === data.selected || !places[hit.code].data) {
                return;
            }
            window.location.href = data.drillBase + "&country=" + encodeURIComponent(hit.code);
        }

        svg.addEventListener("pointerdown", function (event) {
            if (event.button !== 0) {
                return;
            }
            cancelTurn();
            var hit = pick(event);
            drag = {
                id: event.pointerId,
                x: event.clientX,
                y: event.clientY,
                moved: false,
                start: view === "globe" ? rotation.slice() : [flatLambda, 0],
                type: event.pointerType,
                /* A first tap on a touch screen shows the tooltip; only a
                   tap on what it already shows filters the dashboard. */
                wasShowing: !!hit && keyOf(hit) === keyOf(active) && !tooltip.hidden
            };
            try {
                svg.setPointerCapture(event.pointerId);
            } catch (error) {
                /* Not an active pointer (a synthetic event): drag without
                   capture. */
            }
        });

        svg.addEventListener("pointermove", function (event) {
            if (drag && drag.id === event.pointerId) {
                var dx = event.clientX - drag.x;
                var dy = event.clientY - drag.y;
                if (!drag.moved) {
                    if (Math.hypot(dx, dy) < DRAG_START) {
                        return;
                    }
                    drag.moved = true;
                    svg.classList.add("is-dragging");
                    hide();
                }
                if (view === "globe") {
                    /* One pixel turns the globe by the angle one pixel
                       spans at its centre, so the land follows the pointer. */
                    var perPixel = 180 / Math.PI / radius;
                    rotation = [
                        normalise(drag.start[0] + dx * perPixel),
                        clamp(drag.start[1] - dy * perPixel, -90, 90)
                    ];
                } else {
                    flatLambda = normalise(drag.start[0] + dx * 360 / mapWidth());
                }
                schedule();
                return;
            }
            if (!drag && event.pointerType !== "touch") {
                hover(event);
            }
        });

        /*
         * A press ended. A drag (it moved) only stops. A press that did not
         * move: on a touch screen a first tap shows the tooltip and a
         * second tap on the same thing filters the dashboard; a mouse click
         * filters at once. A cancelled press does nothing.
         */
        function endDrag(event, completed) {
            if (!drag || drag.id !== event.pointerId) {
                return;
            }
            var ended = drag;
            drag = null;
            svg.classList.remove("is-dragging");
            try {
                svg.releasePointerCapture(event.pointerId);
            } catch (error) {
                /* Already released. */
            }
            if (!completed || ended.moved) {
                return;
            }
            var hit = pick(event);
            if (!hit) {
                hide();
                return;
            }
            if (ended.type !== "mouse" && !ended.wasShowing) {
                var point = local(event);
                hit.from = "pointer";
                hit.x = point[0];
                hit.y = point[1];
                dismissed = "";
                show(hit, true);
                return;
            }
            drillTo(hit);
        }

        svg.addEventListener("pointerup", function (event) {
            endDrag(event, true);
        });
        svg.addEventListener("pointercancel", function (event) {
            endDrag(event, false);
        });
        svg.addEventListener("pointerleave", function (event) {
            if (!drag && event.pointerType === "mouse") {
                hideSoon();
            }
        });

        /* How wide the flat map is drawn, px: a drag across it is a turn. */
        function mapWidth() {
            var bounds = path.bounds(SPHERE);
            return Math.max(1, bounds[1][0] - bounds[0][0]);
        }

        /* ── Keyboard: the stage is one Tab stop; the arrows turn it ── */

        stage.tabIndex = 0;
        stage.addEventListener("keydown", function (event) {
            var step = event.shiftKey ? KEY_STEP * 3 : KEY_STEP;
            /* Each arrow turns the globe as a drag that way would. */
            var turn = {
                ArrowLeft: [-step, 0],
                ArrowRight: [step, 0],
                ArrowUp: [0, step],
                ArrowDown: [0, -step]
            }[event.key];
            if (!turn || event.altKey || event.ctrlKey || event.metaKey) {
                return;
            }
            if (view === "flat" && !turn[0]) {
                /* The flat map only moves east–west: let up and down
                   scroll the page as usual. */
                return;
            }
            event.preventDefault();
            cancelTurn();
            hide();
            if (view === "globe") {
                rotation = [normalise(rotation[0] + turn[0]), clamp(rotation[1] + turn[1], -90, 90)];
            } else {
                flatLambda = normalise(flatLambda + turn[0]);
            }
            schedule();
        });

        /* ── Turning to a country ── */

        function homeRotation() {
            /* The selected country, else the busiest one, else India. */
            var codes = [data.selected, data.countries.length ? data.countries[0].code : "", "IN"];
            for (var i = 0; i < codes.length; i++) {
                if (codes[i] && places[codes[i]] && places[codes[i]].at) {
                    return rotationFor(places[codes[i]].at);
                }
            }
            return [0, 0];
        }

        function rotationFor(at) {
            return [normalise(-at[0]), clamp(-at[1], -90, 90)];
        }

        /*
         * Turn the globe to put a point at its centre: about 600ms, eased in
         * and out, the short way round; at once under reduced motion. The
         * flat map shows every country already, so it does not move.
         */
        function turnTo(at) {
            if (view !== "globe") {
                return;
            }
            stopSpin();
            cancelTurn();
            var target = rotationFor(at);
            var from = rotation.slice();
            var dLambda = normalise(target[0] - from[0]);
            var dPhi = target[1] - from[1];
            if (reduceMotion.matches || (Math.abs(dLambda) < 0.5 && Math.abs(dPhi) < 0.5)) {
                rotation = target;
                schedule();
                return;
            }
            var began = null;
            turnFrame = requestAnimationFrame(function step(now) {
                if (began === null) {
                    began = now;
                }
                var t = Math.min(1, (now - began) / TURN_MS);
                var eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
                rotation = [normalise(from[0] + dLambda * eased), from[1] + dPhi * eased];
                render();
                turnFrame = t < 1 ? requestAnimationFrame(step) : 0;
            });
        }

        function cancelTurn() {
            if (turnFrame) {
                cancelAnimationFrame(turnFrame);
                turnFrame = 0;
            }
        }

        /* ── Rotate: off at every visit, one turn a minute ── */

        function spin(now) {
            spinFrame = 0;
            if (!inView || document.hidden) {
                /* Paused while nobody can see it: scrolled away, or in a
                   background tab. Drawing every frame would keep the whole
                   page busy for nothing. resumeSpin() carries on from here. */
                spinClock = null;
                return;
            }
            if (spinClock !== null) {
                /* At most a tenth of a second's turn per frame, so a late
                   frame (a busy page, a tab coming back) never jumps it. */
                rotation = [normalise(rotation[0] + Math.min(now - spinClock, 100) * SPIN_DEGREES_PER_MS), rotation[1]];
                render();
            }
            spinClock = now;
            spinFrame = requestAnimationFrame(spin);
        }

        /* Start the frames again if Rotate is on and they have paused. */
        function resumeSpin() {
            if (spinning && !spinFrame && inView && !document.hidden) {
                spinClock = null;
                spinFrame = requestAnimationFrame(spin);
            }
        }

        function startSpin() {
            if (reduceMotion.matches || view !== "globe" || spinning) {
                return;
            }
            cancelTurn();
            spinning = true;
            rotateButton.setAttribute("aria-pressed", "true");
            resumeSpin();
        }

        function stopSpin() {
            spinning = false;
            if (spinFrame) {
                cancelAnimationFrame(spinFrame);
                spinFrame = 0;
            }
            if (rotateButton) {
                rotateButton.setAttribute("aria-pressed", "false");
            }
        }

        /* Whether the map is on screen, for pausing Rotate (spin()). */
        if (window.IntersectionObserver) {
            new IntersectionObserver(function (entries) {
                inView = entries[entries.length - 1].isIntersecting;
                resumeSpin();
            }).observe(stage);
        }
        document.addEventListener("visibilitychange", resumeSpin);

        /* Offered only where it may run: the globe view, and never when
           the visitor prefers reduced motion. */
        function offerRotate() {
            if (!rotateButton) {
                return;
            }
            rotateButton.hidden = reduceMotion.matches || view !== "globe";
            if (rotateButton.hidden) {
                stopSpin();
            }
        }

        if (rotateButton) {
            rotateButton.addEventListener("click", function () {
                if (spinning) {
                    stopSpin();
                } else {
                    startSpin();
                }
            });
            /*
             * Any drag, click or key press stops it — anywhere on the page,
             * except the Rotate button's own press, which toggles it.
             */
            document.addEventListener("pointerdown", function (event) {
                if (!rotateButton.contains(event.target)) {
                    stopSpin();
                }
            }, true);
            document.addEventListener("keydown", function (event) {
                var ownPress = event.target === rotateButton && (event.key === "Enter" || event.key === " ");
                if (!ownPress) {
                    stopSpin();
                }
            }, true);
        }

        function onMotionChange() {
            offerRotate();
            if (reduceMotion.matches) {
                cancelTurn();
            }
        }
        if (reduceMotion.addEventListener) {
            reduceMotion.addEventListener("change", onMotionChange);
        } else if (reduceMotion.addListener) {
            reduceMotion.addListener(onMotionChange);
        }

        /* ── Reset view ── */

        if (resetButton) {
            resetButton.addEventListener("click", function () {
                hide();
                if (view === "globe") {
                    turnTo([-home[0], -home[1]]);
                } else {
                    flatLambda = 0;
                    if (fit()) {
                        render();
                    }
                }
            });
        }

        /* ── Globe or flat map, remembered in this browser ── */

        function storedView() {
            try {
                return window.localStorage.getItem(STORE_KEY) === "flat" ? "flat" : "globe";
            } catch (error) {
                /* Storage blocked (private window, site data off): the
                   globe, as for a first visit. */
                return "globe";
            }
        }

        function storeView(value) {
            try {
                window.localStorage.setItem(STORE_KEY, value);
            } catch (error) {
                /* Not remembered; nothing else depends on it. */
            }
        }

        function setView(next, remember) {
            view = next === "flat" ? "flat" : "globe";
            /* On the figure, for the stage's CSS: a square for the globe, 2:1
               for the flat map. (Not data-globe-view: that names the two
               buttons.) */
            figure.setAttribute("data-globe-current", view);
            viewButtons.forEach(function (button) {
                button.setAttribute("aria-pressed", String(button.getAttribute("data-globe-view") === view));
            });
            stopSpin();
            cancelTurn();
            hide();
            offerRotate();
            /* The instruction and the map's name say which view it is. */
            if (help) {
                help.textContent = view === "globe"
                    ? helpText
                    : "Drag sideways or use the left and right arrow keys to move the map.";
            }
            if (title) {
                title.textContent = view === "globe" ? titleText : titleText.replace("on a globe", "on a flat map");
            }
            if (remember) {
                storeView(view);
            }
            if (fit()) {
                render();
            }
        }

        viewButtons.forEach(function (button) {
            button.addEventListener("click", function () {
                setView(button.getAttribute("data-globe-view"), true);
            });
        });

        /* ── Size: follow the stage ── */

        function resized() {
            if (fit()) {
                render();
            }
        }
        if (window.ResizeObserver) {
            new ResizeObserver(function () {
                resized();
            }).observe(stage);
        } else {
            window.addEventListener("resize", resized);
        }

        /* The controls and the instruction are rendered hidden, so that
           without this script there are none for a map that is not
           there; shown now that there is one. */
        var toolbar = figure.querySelector(".analytics-globe__toolbar");
        if (toolbar) {
            toolbar.hidden = false;
        }
        if (help) {
            help.hidden = false;
        }
        setView(storedView(), false);
        figure.setAttribute("data-globe-ready", "");
    }

    /* ── Helpers ────────────────────────────────────────────────────────── */

    /* An angle in degrees, in (-180, 180]. */
    function normalise(angle) {
        return ((((angle + 180) % 360) + 360) % 360) - 180;
    }

    function clamp(value, low, high) {
        return Math.max(low, Math.min(high, value));
    }

    /* How far a placed dot's centre is from a point, px. */
    function distance(mark, point) {
        return Math.hypot(mark.xy[0] - point[0], mark.xy[1] - point[1]);
    }

    /*
     * A circle on the sphere centred on the shape's centroid that holds
     * every point of it, as {centre, radius in radians} — enough to tell,
     * with one distance, that a shape is wholly out of sight. (Not the
     * smallest such circle, which this needs no more than.)
     */
    function boundingCircle(feature) {
        var centre = d3.geoCentroid(feature);
        var reach = 0;
        eachPoint(feature.geometry.coordinates, function (point) {
            var distance = d3.geoDistance(centre, point);
            if (distance > reach) {
                reach = distance;
            }
        });
        return { centre: centre, radius: reach };
    }

    /* Every arc index in a TopoJSON geometry's (nested) arcs. */
    function eachArc(arcs, visit) {
        for (var i = 0; i < arcs.length; i++) {
            if (typeof arcs[i] === "number") {
                visit(arcs[i]);
            } else {
                eachArc(arcs[i], visit);
            }
        }
    }

    function eachPoint(coordinates, visit) {
        if (typeof coordinates[0] === "number") {
            visit(coordinates);
            return;
        }
        for (var i = 0; i < coordinates.length; i++) {
            eachPoint(coordinates[i], visit);
        }
    }

    /* A small seeded random number generator (mulberry32): the same
       sequence for the same seed, for a sky that never jumps. */
    function seeded(seed) {
        var state = seed >>> 0;
        return function () {
            state = (state + 0x6d2b79f5) >>> 0;
            var t = state;
            t = Math.imul(t ^ (t >>> 15), t | 1);
            t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
            return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
        };
    }
})();
