"""
What a request says about the browser that sent it.

Pure functions, no database: each takes a header or a request and returns
the small, coarse fact that is stored — a browser family, a domain, a
two-letter country — and the raw value is dropped on the floor. Nothing
here stores the User-Agent string or the full referring address, and
nothing reads the IP address at all: Nuna measures at Simple Law's
"level A" only (docs/spec.md, section 4b), where the country comes from
the browser's time zone.

Taken from the Simple Law website's analytics app; its function that read
the IP address (for visitors who consented) and its check for browsers
that opt out (which only decided whether to ask for consent) are left out.
"""

import functools
import importlib.resources
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from ua_parser import parse as parse_ua

from .models import Device

# ── Browser, operating system, device, crawler ──────────────────────────

#: ua-parser families of HTTP clients that are not browsers: scripts,
#: libraries and command-line tools. ua-parser recognises crawlers that
#: say they are crawlers ("Spider") but files these under their own names,
#: so they are listed here to keep them out of the page view counts.
TOOL_FAMILIES = {
    "curl",
    "Wget",
    "Python Requests",
    "Python-urllib",
    "aiohttp",
    "Go-http-client",
    "okhttp",
    "Java",
    "Apache-HttpClient",
    "libwww-perl",
    "PostmanRuntime",
    "axios",
    "node-fetch",
    "HeadlessChrome",
    "PhantomJS",
}

#: Crawler names, as they appear in their User-Agent strings, that collect
#: pages for AI models or answer engines. Used only to group them on the
#: dashboard's site-health section; every other crawler is still counted, just not
#: under this heading. The names are the ones each operator publishes;
#: add to the list as new ones appear.
AI_CRAWLERS = {
    "GPTBot",
    "ChatGPT-User",
    "OAI-SearchBot",
    "ClaudeBot",
    "Claude-User",
    "Claude-SearchBot",
    "anthropic-ai",
    "PerplexityBot",
    "Perplexity-User",
    "CCBot",
    "Bytespider",
    "Amazonbot",
    "meta-externalagent",
    "Meta-ExternalFetcher",
    "Google-CloudVertexBot",
    "cohere-ai",
    "DuckAssistBot",
    "MistralAI-User",
}

#: Operating systems that mean a desktop or laptop when no tablet or phone
#: marker says otherwise.
DESKTOP_OS = {
    "Windows",
    "Mac OS X",
    "Linux",
    "Ubuntu",
    "Fedora",
    "Chrome OS",
    "FreeBSD",
}

#: The first product token in a User-Agent ("meta-externalagent/1.1 …"),
#: or the token after "compatible;" — how a crawler names itself when
#: ua-parser only knows it as a generic "crawler".
_PRODUCT_TOKEN = re.compile(r"compatible;\s*([^;/)]+)|^([A-Za-z][\w.\-]*)/")


@dataclass(frozen=True)
class Agent:
    """What is kept of a User-Agent string: families and a class, never the string."""

    browser: str
    os: str
    device: str
    #: The crawler's or tool's name, or "" for a browser.
    crawler: str


@functools.lru_cache(maxsize=2048)
def parse_agent(user_agent):
    """
    Browser family, OS family, device class and crawler name from a
    User-Agent string.

    Cached, because the same few dozen strings make up nearly all of a
    site's traffic and ua-parser's regular expressions cost about a
    millisecond for a string it has not seen.

    An empty string is treated as a tool: every browser sends one, so a
    request without one was made by a program.
    """
    user_agent = (user_agent or "").strip()
    if not user_agent:
        return Agent("", "", Device.OTHER, "No user agent")

    result = parse_ua(user_agent)
    browser = result.user_agent.family if result.user_agent else ""
    os_family = result.os.family if result.os else ""
    device = result.device

    if device is not None and device.family == "Spider":
        return Agent(
            browser, os_family, Device.OTHER, _crawler_name(browser, user_agent)
        )
    if browser in TOOL_FAMILIES:
        return Agent(browser, os_family, Device.OTHER, browser)

    return Agent(browser[:50], os_family[:50], _device_class(result, user_agent), "")


def _crawler_name(family, user_agent):
    """ua-parser's name for it, or the name it gives itself."""
    if family and family.lower() not in {"crawler", "other", "bot", "spider"}:
        return family[:100]
    match = _PRODUCT_TOKEN.search(user_agent)
    if match:
        return (match.group(1) or match.group(2)).strip()[:100]
    return "Unknown crawler"


def _device_class(result, user_agent):
    """
    Phone, tablet or desktop.

    ua-parser names devices ("Samsung SM-S918B", "iPad") rather than
    classing them, so this is the usual reading of the signs: a tablet
    names itself as one, an Android or iOS device that does not is a
    phone, and a desktop operating system is a desktop. One known blind
    spot: Safari on an iPad has said it is a Mac since iPadOS 13, so those
    count as desktops.
    """
    device = result.device
    os_family = result.os.family if result.os else ""
    names = " ".join(filter(None, [device and device.family, device and device.brand]))
    if "iPad" in names or "Tablet" in names or "Tablet" in user_agent:
        return Device.TABLET
    if os_family in {"Android", "iOS"} or "Mobi" in user_agent:
        return Device.PHONE
    if os_family in DESKTOP_OS:
        return Device.DESKTOP
    return Device.OTHER


def is_ai_crawler(name):
    """True for a crawler that collects pages for AI models (see AI_CRAWLERS)."""
    return name in AI_CRAWLERS


# ── Where they came from ────────────────────────────────────────────────


def _bare_host(host):
    """Lower case, no port, no leading www. — so www.google.com is google.com."""
    host = (host or "").lower().split(":", 1)[0].strip(".")
    return host[4:] if host.startswith("www.") else host


def referrer(request):
    """
    (domain, is_internal) for the page that linked here.

    Only the domain is ever kept: a full referring address can carry a
    search query, an email address in a webmail link, or a session token.
    `is_internal` is True when the visitor followed a link on this site —
    the site's Referrer-Policy (Django's default, `same-origin`) sends the
    full address within the site and nothing outside it, so an internal
    navigation always has one.
    """
    raw = request.META.get("HTTP_REFERER", "")
    if not raw:
        return "", False
    try:
        parts = urlsplit(raw)
    except ValueError:
        return "", False
    if parts.scheme not in {"http", "https", "android-app"}:
        return "", False
    domain = _bare_host(parts.hostname or parts.netloc)
    if not domain:
        return "", False
    own = _bare_host(request.get_host())
    if domain == own:
        return "", True
    return domain[:255], False


def campaign(request):
    """
    The three campaign tags most links carry (utm_source, utm_medium,
    utm_campaign), trimmed. The rest of the query string is not kept.
    """
    return {
        field: request.GET.get(field, "").strip()[:100]
        for field in ("utm_source", "utm_medium", "utm_campaign")
    }


_LANGUAGE_TAG = re.compile(r"^[a-z]{1,8}(?:-[a-z0-9]{1,8})*$")


def preferred_language(request):
    """
    The browser's first preferred language, as a tag ("en-in"), or "".

    Only the first: the full Accept-Language list, with its weights, is
    one of the things that tells one browser from another, and the
    dashboard only ever shows the first.
    """
    header = request.META.get("HTTP_ACCEPT_LANGUAGE", "")
    first = header.split(",", 1)[0].split(";", 1)[0].strip().lower()
    return first if _LANGUAGE_TAG.match(first) and len(first) <= 16 else ""


# ── Country from the browser's time zone (everyone) ─────────────────────


@functools.lru_cache(maxsize=1)
def _zone_countries():
    """
    {time zone: country code} from the IANA database's zone.tab, plus
    every old alias (Asia/Calcutta) from its link lines in tzdata.zi —
    browsers still report some of the old names.
    """
    zoneinfo = importlib.resources.files("tzdata").joinpath("zoneinfo")
    zones = {}
    for line in zoneinfo.joinpath("zone.tab").read_text("utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        country, _coordinates, zone, *_rest = line.split("\t")
        zones[zone] = country
    for line in zoneinfo.joinpath("tzdata.zi").read_text("utf-8").splitlines():
        if line.startswith("L "):
            _l, target, alias = line.split()[:3]
            if target in zones and alias not in zones:
                zones[alias] = zones[target]
    return zones


@functools.lru_cache(maxsize=1)
def country_names():
    """{country code: English name}, from the IANA database's iso3166.tab."""
    zoneinfo = importlib.resources.files("tzdata").joinpath("zoneinfo")
    names = {}
    for line in zoneinfo.joinpath("iso3166.tab").read_text("utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        code, name = line.split("\t", 1)
        names[code] = name.strip()
    return names


def country_from_timezone(zone):
    """
    The country a browser's time zone is in ("Asia/Kolkata" → "IN"), or ""
    for UTC, an unknown name, or a zone that spans no single country.

    How every visitor gets a country without their IP address being read.
    Exact for India, which has one time zone; for a country with several
    it is still the right country.
    """
    if not isinstance(zone, str) or len(zone) > 64:
        return ""
    return _zone_countries().get(zone, "")
