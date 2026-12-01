/*
 * The analytics page script (docs/spec.md, section 4b).
 *
 * One job: report on this page view, if the page is being measured (it
 * has a token): that the script ran, the screen's width class and the
 * time zone (for a country, as the IP address is never read), and — when
 * the page is hidden or closed — how long it was on screen and how far
 * down it was read; plus a report for each click on the WhatsApp button,
 * a link to another site, or a file stored on this site.
 *
 * Nothing is stored in the browser — no cookie, no localStorage. Reports
 * go with navigator.sendBeacon as text/plain JSON: no preflight, and the
 * browser finishes sending even as the page closes.
 *
 * Taken from the Simple Law website's analytics app, without its second
 * job (answering the consent banner in place): Nuna has no banner, as it
 * measures at the first level only. No framework, no build step — the
 * same as the rest of the site's JavaScript.
 */

(function () {
    "use strict";

    var tag = document.querySelector("script[data-site-activity]");
    if (!tag) {
        return;
    }
    var token = tag.getAttribute("data-token");
    var endpoint = tag.getAttribute("data-endpoint");

    /* ── Reporting ──────────────────────────────────────────────────── */

    if (!token || !endpoint || !navigator.sendBeacon) {
        return;
    }

    function send(report) {
        report.t = token;
        try {
            navigator.sendBeacon(
                endpoint,
                new Blob([JSON.stringify(report)], { type: "text/plain" })
            );
        } catch (error) {
            /* Analytics must never break the page. */
        }
    }

    var zone = "";
    try {
        zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    } catch (error) {
        zone = "";
    }
    /*
     * The width only, in CSS pixels: the server turns it into a class
     * ("Phone-sized") and the exact figure is not kept.
     */
    send({ k: "load", w: window.screen ? window.screen.width : 0, z: zone });

    /*
     * Time on screen, not time open: a tab left in the background is not
     * being read. Counted from when the page was last shown.
     */
    var visibleMs = 0;
    var shownAt = document.visibilityState === "visible" ? performance.now() : null;
    var deepest = 0;

    function measureScroll() {
        var doc = document.documentElement;
        var height = Math.max(doc.scrollHeight, document.body ? document.body.scrollHeight : 0);
        var seen = window.scrollY + window.innerHeight;
        var depth = height > 0 ? Math.round(Math.min(1, seen / height) * 100) : 100;
        if (depth > deepest) {
            deepest = depth;
        }
    }

    /* Throttled to one measurement per frame. */
    var pending = false;
    window.addEventListener("scroll", function () {
        if (!pending) {
            pending = true;
            window.requestAnimationFrame(function () {
                pending = false;
                measureScroll();
            });
        }
    }, { passive: true });
    measureScroll();

    function leave() {
        if (shownAt !== null) {
            visibleMs += performance.now() - shownAt;
            shownAt = null;
        }
        send({ k: "leave", s: Math.round(visibleMs / 1000), d: deepest });
    }

    /*
     * `visibilitychange` to hidden is the last event a browser reliably
     * fires when a tab is closed or switched away from, on phones as well;
     * `pagehide` covers the rest. Each sends the running totals, and the
     * server keeps the largest, so sending more than once is harmless.
     */
    document.addEventListener("visibilitychange", function () {
        if (document.visibilityState === "hidden") {
            leave();
        } else if (shownAt === null) {
            shownAt = performance.now();
        }
    });
    window.addEventListener("pagehide", leave);

    /*
     * Clicks worth counting. Only the link's address is sent, and only
     * for the kinds counted; the server decides which kind it is and
     * keeps no email address or phone number (analytics/views.py). A file
     * stored on this site (/media/, such as a saved copy of a source) or
     * in the document library (/documents/) counts as a download.
     * `pointerup` is not used: a keyboard "click" on a link is a click.
     */
    function clicked(event) {
        var link = event.target.closest ? event.target.closest("a[href]") : null;
        if (!link) {
            return;
        }
        var href = link.href;
        var outward = link.protocol === "mailto:" || link.protocol === "tel:" ||
            link.hostname !== window.location.hostname ||
            link.pathname.indexOf("/documents/") === 0 ||
            link.pathname.indexOf("/media/") === 0;
        if (outward) {
            send({ k: "click", h: href });
        }
    }
    document.addEventListener("click", clicked, true);
    /*
     * A middle-button press — "open in a new tab" — fires `auxclick`, not
     * `click`, in every current browser.
     */
    document.addEventListener("auxclick", function (event) {
        if (event.button === 1) {
            clicked(event);
        }
    }, true);
})();
