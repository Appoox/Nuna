/*
 * The analytics dashboard's charts and filter row (D104, 6 B and 17).
 *
 * Chart.js (vendored, 4.5.1) draws three charts from the JSON the view
 * puts in #analytics-chart-data: the trend, the response times and the
 * long-term months. Each chart also fills its own table, under "Show as a
 * table", so no number is only readable by hovering.
 *
 * Colours are the data-viz reference palette's first two categorical
 * slots, in its light and dark steps — checked with the palette validator
 * against the admin's own surfaces (white, and #262626 in dark mode): both
 * pass every check, colour-blind separation included. The previous period
 * is grey, because it is context, not a series to compare like for like.
 * Text and gridlines take the admin's own colours, so the charts follow
 * its light and dark themes.
 */

(function () {
    "use strict";

    /*
     * Wagtail's admin puts the extra_js block in the page *before* the
     * main content, so at this point the canvases do not exist yet. Wait
     * for the document.
     */
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }

    function start() {

        /* ── The filter row ─────────────────────────────────────────────── */

        var form = document.querySelector(".analytics-filters");
        if (form) {
            /*
             * A period or count clicked applies at once. Only a pointer
             * click: arrowing through a radio group changes the selection
             * on every key press, and reloading the page on each one would
             * throw keyboard users back to the top (WCAG 3.2.2). They choose
             * with the arrows and press Apply. Which input made the change
             * is remembered from the last pointer press or key press.
             */
            var byPointer = false;
            form.addEventListener("pointerdown", function () {
                byPointer = true;
            });
            form.addEventListener("keydown", function () {
                byPointer = false;
            });
            form.querySelectorAll("[data-autosubmit]").forEach(function (input) {
                input.addEventListener("change", function () {
                    if (byPointer) {
                        form.submit();
                    }
                });
            });
        }

        var source = document.getElementById("analytics-chart-data");
        if (!source || !window.Chart) {
            return;
        }
        var data = JSON.parse(source.textContent);

        /* ── Theme ──────────────────────────────────────────────────────── */

        var root = document.documentElement;
        var dark = root.classList.contains("w-theme-dark") ||
            (root.classList.contains("w-theme-system") &&
                window.matchMedia("(prefers-color-scheme: dark)").matches);

        var palette = dark
            ? { one: "#3987e5", two: "#d95926", context: "#898781", grid: "#3a3a37" }
            : { one: "#2a78d6", two: "#eb6834", context: "#898781", grid: "#e1e0d9" };
        var styles = getComputedStyle(document.body);
        var ink = styles.getPropertyValue("--w-color-text-meta").trim() || "#5c5c5c";

        Chart.defaults.color = ink;
        Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
        Chart.defaults.borderColor = palette.grid;
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            Chart.defaults.animation = false;
        }

        function wash(hex) {
            /* The series colour at ~10% opacity, for a line's area fill. */
            return hex + "1a";
        }

        /*
         * A vertical hairline at the hovered position: the reader aims at a
         * date, not at a 2px line, and the tooltip lists every series there.
         */
        var crosshair = {
            id: "crosshair",
            afterDatasetsDraw: function (chart) {
                var active = chart.tooltip && chart.tooltip.getActiveElements();
                if (!active || !active.length) {
                    return;
                }
                var x = active[0].element.x;
                var area = chart.chartArea;
                var ctx = chart.ctx;
                ctx.save();
                ctx.beginPath();
                ctx.moveTo(x, area.top);
                ctx.lineTo(x, area.bottom);
                ctx.lineWidth = 1;
                ctx.strokeStyle = ink;
                ctx.stroke();
                ctx.restore();
            }
        };

        function lineOptions(unit) {
            return {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "top", align: "start", labels: { boxHeight: 2, boxWidth: 16 } },
                    tooltip: {
                        callbacks: {
                            label: function (item) {
                                var value = item.parsed.y;
                                if (value === null || value === undefined) {
                                    return item.dataset.label + ": no data";
                                }
                                return value.toLocaleString() + (unit ? " " + unit : "") + " — " + item.dataset.label;
                            }
                        }
                    }
                },
                scales: {
                    x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 16 } },
                    y: {
                        beginAtZero: true,
                        border: { display: false },
                        ticks: {
                            precision: 0,
                            callback: function (value) {
                                return value.toLocaleString() + (unit ? " " + unit : "");
                            }
                        }
                    }
                },
                elements: {
                    line: { borderWidth: 2, borderCapStyle: "round", borderJoinStyle: "round", tension: 0.25 },
                    point: { radius: 0, hoverRadius: 5, hitRadius: 12, borderWidth: 2 }
                }
            };
        }

        function line(label, values, colour, fill) {
            return {
                label: label,
                data: values,
                borderColor: colour,
                backgroundColor: fill ? wash(colour) : colour,
                pointBackgroundColor: colour,
                fill: fill ? "origin" : false,
                spanGaps: false
            };
        }

        /*
         * The table twin of a chart: one row per point, one column per series.
         * textContent throughout — the labels are dates and numbers here, but
         * nothing from the data is ever handed to the HTML parser.
         */
        function fillTable(id, labels, columns) {
            var table = document.getElementById(id + "-table");
            if (!table) {
                return;
            }
            var head = table.createTHead().insertRow();
            ["", ].concat(columns.map(function (c) { return c.label; })).forEach(function (text, index) {
                var th = document.createElement("th");
                th.scope = "col";
                th.textContent = index === 0 ? "" : text;
                head.appendChild(th);
            });
            var body = table.createTBody();
            labels.forEach(function (label, row) {
                var tr = body.insertRow();
                var th = document.createElement("th");
                th.scope = "row";
                th.textContent = label;
                tr.appendChild(th);
                columns.forEach(function (column) {
                    var td = tr.insertCell();
                    var value = column.values[row];
                    td.textContent = value === null || value === undefined ? "—" : value.toLocaleString();
                });
            });
        }

        function draw(id, config) {
            var canvas = document.getElementById(id);
            if (canvas) {
                config.plugins = [crosshair];
                new Chart(canvas, config);
            }
        }

        /* ── Page views and visits ──────────────────────────────────────── */

        var trend = data.trend || [];
        var trendLabels = trend.map(function (p) { return p.label; });
        var trendColumns = [
            { label: "Page views", values: trend.map(function (p) { return p.page_views; }) },
            { label: "Visits", values: trend.map(function (p) { return p.visits; }) },
            { label: "Page views, previous period", values: trend.map(function (p) { return p.previous; }) }
        ];
        draw("analytics-trend", {
            type: "line",
            data: {
                labels: trendLabels,
                datasets: [
                    line(trendColumns[0].label, trendColumns[0].values, palette.one, true),
                    line(trendColumns[1].label, trendColumns[1].values, palette.two, false),
                    Object.assign(line(trendColumns[2].label, trendColumns[2].values, palette.context, false), {
                        borderWidth: 1.5
                    })
                ]
            },
            options: lineOptions("")
        });
        fillTable("analytics-trend", trendLabels, trendColumns);

        /* ── Response times ─────────────────────────────────────────────── */

        var timing = data.timing || [];
        var timingLabels = timing.map(function (p) { return p.label; });
        var timingColumns = [
            { label: "Median (ms)", values: timing.map(function (p) { return p.median; }) },
            { label: "Slowest 5% (ms)", values: timing.map(function (p) { return p.p95; }) }
        ];
        draw("analytics-timing", {
            type: "line",
            data: {
                labels: timingLabels,
                datasets: [
                    line("Median", timingColumns[0].values, palette.one, false),
                    line("Slowest 5%", timingColumns[1].values, palette.two, false)
                ]
            },
            options: lineOptions("ms")
        });
        fillTable("analytics-timing", timingLabels, timingColumns);

        /* ── By month ───────────────────────────────────────────────────── */

        var months = data.longTerm || [];
        var monthLabels = months.map(function (p) { return p.label; });
        var monthColumns = [
            { label: "Page views", values: months.map(function (p) { return p.page_views; }) },
            { label: "Visits", values: months.map(function (p) { return p.visits; }) }
        ];
        var barOptions = lineOptions("");
        barOptions.interaction = { mode: "index", intersect: false };
        barOptions.plugins.legend.labels = { boxHeight: 10, boxWidth: 10 };
        draw("analytics-long-term", {
            type: "bar",
            data: {
                labels: monthLabels,
                datasets: monthColumns.map(function (column, index) {
                    var colour = index === 0 ? palette.one : palette.two;
                    return {
                        label: column.label,
                        data: column.values,
                        backgroundColor: colour,
                        /* Thin bars, rounded at the data end only, with a 2px gap. */
                        maxBarThickness: 24,
                        borderRadius: { topLeft: 4, topRight: 4 },
                        borderSkipped: "start",
                        categoryPercentage: 0.7,
                        barPercentage: 0.9
                    };
                })
            },
            options: barOptions
        });
        fillTable("analytics-long-term", monthLabels, monthColumns);
    }
})();
