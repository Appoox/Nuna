"""
Helpers shared by the tests of the "website" app.

Every name, statement and source made here is a plainly fictional sample, as
for the project's sample data ("Minister A", "Sample Daily" and so on).
"""

from datetime import date

from entries.models import Action, FactSheet, Speaker, Topic
from evidence.models import ActionCitation, Capture, ContradictedCitation, Source, StatementCitation, TruthCitation

# A Malayalam quote and summary used by several tests.
QUOTE_ML = "സംസ്ഥാനത്തെ എല്ലാ ജില്ലാ ആശുപത്രികളിലും ഇന്ന് എംആർഐ സ്കാനർ പ്രവർത്തിക്കുന്നുണ്ട്."
SUMMARY_ML = "എല്ലാ ജില്ലാ ആശുപത്രികളിലും എംആർഐ സ്കാനർ ഉണ്ടെന്ന് പറയുന്നു."
WAYBACK_URL = "https://web.archive.org/web/2026/https://example.org/briefing"


def make_speaker(name_en="Minister A", name_ml="മന്ത്രി എ"):
    """Create and return a speaker."""
    return Speaker.objects.create(name_en=name_en, name_ml=name_ml)


def make_topic(name_en="Health", name_ml="ആരോഗ്യം"):
    """Create and return a topic."""
    return Topic.objects.create(name_en=name_en, name_ml=name_ml)


def make_source(**fields):
    """Create and return a source; a news article unless told otherwise."""
    fields.setdefault("kind", Source.Kind.NEWS_ARTICLE)
    fields.setdefault("title", "Sample report")
    return Source.objects.create(**fields)


def publish(entry):
    """Publish a fact sheet or an action as Wagtail does, and return it as now stored."""
    entry.save_revision().publish()
    return type(entry).objects.get(pk=entry.pk)


def make_sheet(topics=(), published=True, **fields):
    """
    Create a fact sheet that may be published, with one citation of each kind.

    `fields` override its own fields; `topics` are set on it. It is
    published unless `published=False`.
    """
    values = {
        "statement_en": "Says every district hospital now has a working MRI scanner.",
        "statement_ml": SUMMARY_ML,
        "rating": FactSheet.Rating.FALSE,
        "speaker": fields.pop("speaker", None) or make_speaker(),
        "said_on": date(2026, 11, 4),
        "quote_original": QUOTE_ML,
        "quote_language": "ml",
        "quote_translation": "Today an MRI scanner is working in every district hospital in the state.",
        "verdict_en": "Only 6 of the 14 district hospitals have a working MRI scanner.",
        "slug": "mri-scanners",
    }
    values.update(fields)
    sheet = FactSheet.objects.create(live=False, **values)
    StatementCitation.objects.create(
        fact_sheet=sheet, source=make_source(kind="video", title="Press briefing"), start_seconds=760
    )
    TruthCitation.objects.create(fact_sheet=sheet, source=make_source(kind="official_document", title="Equipment list"))
    if topics:
        # Topics on an entry are kept until the next save (Wagtail's
        # ParentalManyToManyField), so the sheet is saved again.
        sheet.topics.set(topics)
        sheet.save()
    sheet = FactSheet.objects.get(pk=sheet.pk)
    return publish(sheet) if published else sheet


def make_action(contradicted_fact_sheet=None, topics=(), published=True, **fields):
    """
    Create an action that may be published: with a stored statement, or a linked fact sheet if given.
    """
    values = {
        "title_en": "A fee for the student bus pass that was to be free",
        "title_ml": "സൗജന്യമെന്ന് പറഞ്ഞ ബസ് പാസിന് ഫീസ്",
        "action_type": Action.ActionType.GOVERNMENT_ORDER,
        "actor": fields.pop("actor", None) or make_speaker("Department C", ""),
        "acted_on": date(2026, 7, 9),
        "description_en": "<p>A government order sets a fee of ₹150 a year.</p><p>It is paid on renewal too.</p>",
        "significance_en": "<p>The pass was to be free.</p>",
        "slug": "bus-pass-fee",
    }
    if contradicted_fact_sheet is None:
        values.update(
            {
                "contradicted_speaker": make_speaker("Minister B", "മന്ത്രി ബി"),
                "contradicted_said_on": date(2026, 3, 3),
                "contradicted_quote_original": "ഒരു രൂപ പോലും ഈടാക്കില്ല.",
                "contradicted_quote_language": "ml",
                "contradicted_quote_translation": "Not a single rupee will be charged.",
            }
        )
    else:
        values["contradicted_fact_sheet"] = contradicted_fact_sheet
    values.update(fields)
    action = Action.objects.create(live=False, **values)
    ActionCitation.objects.create(action=action, source=make_source(kind="official_document", title="The order"))
    if contradicted_fact_sheet is None:
        ContradictedCitation.objects.create(action=action, source=make_source(kind="video", title="Press meet"))
    if topics:
        action.topics.set(topics)
        action.save()
    action = Action.objects.get(pk=action.pk)
    return publish(action) if published else action


def add_wayback_copy(source):
    """Give a source a saved copy at the Internet Archive."""
    return Capture.objects.create(source=source, method=Capture.Method.WAYBACK, url=WAYBACK_URL)
