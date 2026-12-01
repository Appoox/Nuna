# Creates the site's editable pages, filled with the text of the owner's
# mock-up: the home page (in place of Wagtail's own "Welcome" page, which it
# removes), and under it "How we check", "About this site" and
# "Corrections". The home page links to the three, and becomes the root of
# the default site. Every text can then be changed in the admin (Pages).
#
# Gaps the mock-up leaves for the owner stay in square brackets, such as
# [START MONTH] and [LICENCE].
#
# Written by hand: Wagtail's page tree is filled in directly, as Wagtail's
# own project template does, because a migration cannot use Wagtail's code.

import json
import uuid

from django.db import migrations
from django.utils import timezone

# The characters of Wagtail's page paths: each level of the tree adds four.
PATH_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def next_step(step):
    """The four-character path step after `step` ("0001" after "0000", "000A" after "0009")."""
    number = 0
    for character in step:
        number = number * 36 + PATH_ALPHABET.index(character)
    number += 1
    characters = []
    for _ in range(4):
        number, digit = divmod(number, 36)
        characters.append(PATH_ALPHABET[digit])
    return "".join(reversed(characters))


def block(block_type, value):
    """One block of a StreamField, as Wagtail stores it."""
    return {"type": block_type, "value": value, "id": str(uuid.uuid4())}


def items(values):
    """The items of a list block, as Wagtail stores them."""
    return [{"type": "item", "value": value, "id": str(uuid.uuid4())} for value in values]


# --- The home page's text (from the mock-up's "Home") --------------------------

HOME_TEXT = {
    "hero_kicker_en": "Statements by the Kerala government, checked",
    "hero_title_en": "What was said, and what the record shows.",
    "hero_title_ml": "പറഞ്ഞതും, രേഖകൾ പറയുന്നതും.",
    "hero_text_en": (
        "Ministers and government departments make statements every day. We check them against budgets, "
        "government orders and the government’s own data, and show you every source, so you can check it yourself."
    ),
    "count_text_en": "statements checked since [START MONTH] 2026",
    "count_actions_text_en": "government actions that went against what was said",
    "count_sources_text_en": "sources, every one saved in case it disappears",
    "actions_title_en": "Sometimes the clearest check is what happened next.",
    "recent_title_en": "Recently checked",
    "topics_title_en": "Find what matters to you",
    "method_title_en": "Don’t take our word for it. Every check shows its working.",
    "quote_title_en": "Quote us with confidence",
    "quote_text_en": (
        "Every check has a permanent number, like C-142. Its link never changes, "
        "and a ready-made citation sits at the bottom of every page."
    ),
    "closing_text_en": "Heard something from the government this week? It may already be here.",
    "footer_text_en": "Statements by the Kerala government, checked against the public record.",
    "footer_text_ml": "കേരള സർക്കാരിന്റെ പ്രസ്താവനകൾ, പൊതുരേഖകളുമായി ഒത്തുനോക്കി.",
}

HERO_POINTS = [
    block("point", {"icon": "archive", "text_en": "Every source saved", "text_ml": ""}),
    block("point", {"icon": "languages", "text_en": "English and Malayalam", "text_ml": ""}),
    block("point", {"icon": "pen", "text_en": "Mistakes corrected in public", "text_ml": ""}),
]

METHOD_STEPS = [
    block(
        "step",
        {
            "title_en": "The exact words",
            "title_ml": "",
            "text_en": "Quoted word for word from the video, the newspaper or the post, with a link to the moment it was said.",
            "text_ml": "",
        },
    ),
    block(
        "step",
        {
            "title_en": "The public record",
            "title_ml": "",
            "text_en": "Compared with budgets, government orders, official figures and reports, page by page.",
            "text_ml": "",
        },
    ),
    block(
        "step",
        {
            "title_en": "Saved for good",
            "title_ml": "",
            "text_en": "Every source is copied and kept, so the evidence stays even if a page or video is taken down.",
            "text_ml": "",
        },
    ),
    block(
        "step",
        {
            "title_en": "Corrected in the open",
            "title_ml": "",
            "text_en": "If we get something wrong, the page says so, with the date. Nothing we publish is ever deleted.",
            "text_ml": "",
        },
    ),
]

# --- "How we check" (from the mock-up's "How we check") -------------------------

HOW_WE_CHECK_BODY = [
    # No anchor: the mock-up's "On this page" starts with the ratings.
    block("section", {"heading": "What we look at", "anchor": ""}),
    block(
        "paragraph",
        "<p>Statements made in public by the Kerala government: its ministers, and its departments and other "
        "government bodies. We only take on statements that can be checked against something on the public "
        "record, such as a document, a budget or official figures.</p>"
        '<p>We also record <a href="/words-vs-actions/">government actions</a> when they go against something '
        "the government said.</p>",
    ),
    block("note", "[WHO RUNS THIS SITE, AND HOW STATEMENTS ARE CHOSEN — for you to decide]"),
    block("section", {"heading": "The three ratings", "anchor": "ratings"}),
    block(
        "ratings",
        items(
            [
                {
                    "rating": "false",
                    "meaning": "The public record shows the statement is not true.",
                    "example": "For example: “every district hospital has a working MRI scanner”, when only 6 of 14 do.",
                },
                {
                    "rating": "misleading",
                    "meaning": (
                        "Some of it is true, but it leaves something out or bends it, so you come away with the "
                        "wrong picture."
                    ),
                    "example": "For example: “two lakh new jobs”, when the count includes ten-day temporary work.",
                },
                {
                    "rating": "unsupported",
                    "meaning": (
                        "It may or may not be true, but nothing in the public record backs it up: no figures, "
                        "no document, no report."
                    ),
                    "example": (
                        "For example: “the state’s debt has fallen for the first time in ten years”, with no "
                        "figures published to show it."
                    ),
                },
            ]
        ),
    ),
    block("section", {"heading": "Five steps for every check", "anchor": "steps"}),
    block(
        "steps",
        items(
            [
                {
                    "title": "Find the exact words",
                    "text": (
                        "From the video, the newspaper or the official post. We quote them word for word in the "
                        "language they were said in, and add a translation."
                    ),
                },
                {
                    "title": "Find the record",
                    "text": (
                        "Budgets, government orders, official figures, audit reports and written answers. Where "
                        "we can, we use the government’s own documents."
                    ),
                },
                {
                    "title": "Choose a rating",
                    "text": (
                        "False, Misleading or Unsupported, with a one-line verdict and a short explanation of "
                        "what the record shows."
                    ),
                },
                {
                    "title": "Save every source",
                    "text": (
                        "Each source is copied and kept before the check goes live, so it can still be seen if "
                        "it is changed or taken down."
                    ),
                },
                {
                    "title": "Publish in both languages",
                    "text": (
                        "English and Malayalam on the same page, with a permanent number so the link never " "changes."
                    ),
                },
            ]
        ),
    ),
    block("section", {"heading": "Why every source is saved", "anchor": "saved"}),
    block(
        "paragraph",
        "<p>Web pages get edited, posts get deleted and videos disappear. So next to each original link you will "
        "find at least one saved copy:</p>",
    ),
    block(
        "cards",
        items(
            [
                {
                    "title": "Internet Archive",
                    "text": "A copy of the page kept by the Wayback Machine, a public library of the web.",
                },
                {
                    "title": "archive.today",
                    "text": "A second, independent copy, useful for pages the first one cannot save.",
                },
                {
                    "title": "A file kept here",
                    "text": "The document, scan or video itself, which anyone can download.",
                },
            ]
        ),
    ),
    block("section", {"heading": "Why there is no “True” rating", "anchor": "no-true"}),
    block(
        "paragraph",
        "<p>This site is a record of statements that the public record does not support. It is not a score of "
        "everything the government says.</p>"
        "<p>A statement that is not listed here may simply not have been checked. Its absence does not mean we "
        "think it is true, or false.</p>",
    ),
    block("section", {"heading": "Corrections and withdrawals", "anchor": "corrections"}),
    block(
        "paragraph",
        "<p>Nothing we publish is ever deleted. When a check changes, a dated note at the bottom of its page says "
        "what changed and why.</p>",
    ),
    block(
        "terms",
        items(
            [
                {"term": "Correction", "meaning": "We got a fact wrong and fixed it.", "colour": "blue"},
                {
                    "term": "Clarification",
                    "meaning": "We made something clearer. The facts did not change.",
                    "colour": "blue",
                },
                {
                    "term": "Update",
                    "meaning": "New information was added. The note says whether the rating changed.",
                    "colour": "blue",
                },
                {
                    "term": "Withdrawn",
                    "meaning": "The check was wrong as a whole. It stays online, clearly marked, with the reason.",
                    "colour": "black",
                },
            ]
        ),
    ),
    block("section", {"heading": "Using our work", "anchor": "use"}),
    block(
        "paragraph",
        "<p>Every statement has a number starting with C, and every words-vs-actions entry a number starting "
        "with A. Quote the number and anyone can find the page.</p>",
    ),
    block("note", "[LICENCE]"),
]

# --- The other two pages ---------------------------------------------------------

PAGES = [
    {
        "model": "textpage",
        "home_field": "how_we_check_page_id",
        "title": "How we check a statement",
        "slug": "how-we-check",
        "fields": {
            "title_ml": "ഒരു പ്രസ്താവന ഞങ്ങൾ എങ്ങനെ പരിശോധിക്കുന്നു",
            "intro_en": (
                "This site keeps a public record of statements by the Kerala government that the record does not "
                "support, and of actions that went against what was said. Here is how every check is done, in "
                "plain words."
            ),
            "body_en": json.dumps(HOW_WE_CHECK_BODY),
            "body_ml": "[]",
        },
    },
    {
        "model": "textpage",
        "home_field": "about_page_id",
        "title": "About this site",
        "slug": "about",
        "fields": {
            "title_ml": "",
            "intro_en": "",
            "body_en": json.dumps([block("note", "[ABOUT THIS SITE — for you to write]")]),
            "body_ml": "[]",
        },
    },
    {
        "model": "correctionspage",
        "home_field": "corrections_page_id",
        "title": "Corrections",
        "slug": "corrections",
        "fields": {
            "title_ml": "തിരുത്തലുകൾ",
            "intro_en": (
                "Nothing we publish is ever deleted. When a check changes, a dated note at the bottom of its page "
                "says what changed and why. Every note is also listed here, newest first."
            ),
        },
    },
]


def create_pages(apps, schema_editor):
    """Replace Wagtail's "Welcome" page with the home page and its three pages."""
    ContentType = apps.get_model("contenttypes", "ContentType")
    Page = apps.get_model("wagtailcore", "Page")
    Site = apps.get_model("wagtailcore", "Site")
    HomePage = apps.get_model("website", "HomePage")

    root = Page.objects.get(depth=1)
    now = timezone.now()

    # Wagtail's own "Welcome to your new Wagtail site!" page: a plain page
    # with no children, directly under the root. Its site goes with it.
    plain_page = ContentType.objects.get(app_label="wagtailcore", model="page")
    Page.objects.filter(depth=2, content_type=plain_page, numchild=0).delete()

    # The home page goes after any page already at the top level.
    last = Page.objects.filter(depth=2).order_by("-path").first()
    home_path = root.path + (next_step(last.path[-4:]) if last else "0001")
    common = {
        "live": True,
        "first_published_at": now,
        "last_published_at": now,
        "locale_id": root.locale_id,
    }
    home = HomePage.objects.create(
        title="Home",
        draft_title="Home",
        slug="home",
        content_type=ContentType.objects.get_or_create(app_label="website", model="homepage")[0],
        path=home_path,
        depth=2,
        numchild=len(PAGES),
        url_path="/home/",
        hero_points=json.dumps(HERO_POINTS),
        method_steps=json.dumps(METHOD_STEPS),
        **HOME_TEXT,
        **common,
    )
    root.numchild = Page.objects.filter(depth=2).count()
    root.save(update_fields=["numchild"])

    step = "0000"
    for page in PAGES:
        step = next_step(step)
        model = apps.get_model("website", page["model"])
        child = model.objects.create(
            title=page["title"],
            draft_title=page["title"],
            slug=page["slug"],
            content_type=ContentType.objects.get_or_create(app_label="website", model=page["model"])[0],
            path=home_path + step,
            depth=3,
            numchild=0,
            url_path=f"/home/{page['slug']}/",
            **page["fields"],
            **common,
        )
        setattr(home, page["home_field"], child.pk)
    home.save()

    # The home page is the root of the default site; one is made if needed.
    site = Site.objects.filter(is_default_site=True).first()
    if site is None:
        Site.objects.create(hostname="localhost", port=80, root_page_id=home.pk, is_default_site=True)
    else:
        site.root_page_id = home.pk
        site.save(update_fields=["root_page"])


def remove_pages(apps, schema_editor):
    """Undo: remove the pages this migration made (and the sites rooted at them)."""
    Page = apps.get_model("wagtailcore", "Page")
    HomePage = apps.get_model("website", "HomePage")
    for home in HomePage.objects.all():
        Page.objects.filter(path__startswith=home.path).delete()
    root = Page.objects.get(depth=1)
    root.numchild = Page.objects.filter(depth=2).count()
    root.save(update_fields=["numchild"])


class Migration(migrations.Migration):

    # 0001 already depends on Wagtail's latest migration, so the page
    # tree, its locales and its sites are all in place.
    dependencies = [
        ("website", "0001_initial"),
    ]

    operations = [migrations.RunPython(create_pages, remove_pages)]
