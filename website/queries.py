"""
The database questions the public pages ask.

Only published entries are ever shown: an entry is published when it is
live and has its public number. A withdrawn (retracted) entry stays
published and is listed, with its notice, but it is left out of the counts
by rating and of the totals on the home page (the owner's decision of
29 November 2026).

The data is small (one editor), so a few things are worked out in Python
rather than in the database, where that keeps the code plain.
"""

import re
from collections import Counter

from django.db.models import Count, Q

from entries.models import Action, FactSheet, PublicIdSettings, Speaker, Topic

# The three ratings, in the order the site shows them.
RATINGS = [FactSheet.Rating.FALSE, FactSheet.Rating.MISLEADING, FactSheet.Rating.UNSUPPORTED]


def published_fact_sheets():
    """Every published fact sheet, with its speaker and topics fetched in the same go."""
    return (
        FactSheet.objects.filter(live=True, public_id__isnull=False)
        .select_related("speaker")
        .prefetch_related("topics")
    )


def published_actions():
    """Every published action, with what it needs for a card fetched in the same go."""
    return (
        Action.objects.filter(live=True, public_id__isnull=False)
        .select_related("actor", "contradicted_speaker", "contradicted_fact_sheet__speaker")
        .prefetch_related("topics")
    )


def not_withdrawn(queryset):
    """Leave out withdrawn entries, for the counts."""
    return queryset.filter(retracted_on__isnull=True)


# ---------------------------------------------------------------------------
# Repeats
# ---------------------------------------------------------------------------


def family_root_id(sheet):
    """The first sheet of a statement's "family": itself, or the sheet it repeats."""
    return sheet.repeat_of_id or sheet.pk


def family_sizes():
    """
    How many published sheets each repeated statement has, by its first sheet's id.

    A statement said three times is three sheets: the first one and two
    that point to it with `repeat_of`. Only published sheets count.
    """
    sizes = Counter()
    for pk, repeat_of_id in FactSheet.objects.filter(live=True, public_id__isnull=False).values_list(
        "pk", "repeat_of_id"
    ):
        sizes[repeat_of_id or pk] += 1
    return sizes


def family_members(sheet):
    """
    The published sheets of `sheet`'s statement, earliest said first, including `sheet` itself.

    `sheet` may be a draft (in the admin's preview); it is then put in its
    place by date, as it would be once published.
    """
    root_id = family_root_id(sheet)
    if root_id is None:
        return [sheet]
    members = list(
        FactSheet.objects.filter(live=True, public_id__isnull=False)
        .filter(Q(pk=root_id) | Q(repeat_of_id=root_id))
        .exclude(pk=sheet.pk)
    )
    members.append(sheet)
    # Sheets without a date go last; ties keep the order of publication.
    members.sort(key=lambda member: (member.said_on is None, member.said_on, member.public_id or 10**9))
    return members


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

# A public ID typed into the search box, such as "C-142" or "c 142".
ID_PATTERN = re.compile(r"^\s*([A-Za-z]{1,5})[\s-]*0*(\d+)\s*$")


def _id_match(query, prefix_field):
    """The number of a public ID in the query when its letters are this kind's, otherwise None."""
    match = ID_PATTERN.match(query)
    if not match:
        return None
    if match.group(1).upper() != getattr(PublicIdSettings.load(), prefix_field):
        return None
    return int(match.group(2))


def search_fact_sheets(queryset, query):
    """
    Fact sheets that mention every word of `query`, in English or Malayalam.

    Each word is looked for in the summaries, the quote and its translation,
    the verdicts, the speaker's names and the topics' names. A public ID
    such as C-142 finds that sheet.
    """
    query = (query or "").strip()
    if not query:
        return queryset
    number = _id_match(query, "fact_sheet_prefix")
    if number is not None:
        return queryset.filter(public_id=number)
    for word in query.split():
        queryset = queryset.filter(
            Q(statement_en__icontains=word)
            | Q(statement_ml__icontains=word)
            | Q(quote_original__icontains=word)
            | Q(quote_translation__icontains=word)
            | Q(verdict_en__icontains=word)
            | Q(verdict_ml__icontains=word)
            | Q(speaker__name_en__icontains=word)
            | Q(speaker__name_ml__icontains=word)
            | Q(topics__name_en__icontains=word)
            | Q(topics__name_ml__icontains=word)
        )
    # Matching through the topics can give the same sheet twice.
    return queryset.distinct()


def search_actions(queryset, query):
    """Actions that mention every word of `query`: titles, the stored quote, who acted and the topics."""
    query = (query or "").strip()
    if not query:
        return queryset
    number = _id_match(query, "action_prefix")
    if number is not None:
        return queryset.filter(public_id=number)
    for word in query.split():
        queryset = queryset.filter(
            Q(title_en__icontains=word)
            | Q(title_ml__icontains=word)
            | Q(contradicted_quote_original__icontains=word)
            | Q(contradicted_quote_translation__icontains=word)
            | Q(contradicted_fact_sheet__quote_original__icontains=word)
            | Q(contradicted_fact_sheet__quote_translation__icontains=word)
            | Q(actor__name_en__icontains=word)
            | Q(actor__name_ml__icontains=word)
            | Q(topics__name_en__icontains=word)
            | Q(topics__name_ml__icontains=word)
        )
    return queryset.distinct()


# ---------------------------------------------------------------------------
# Counts
# ---------------------------------------------------------------------------


def rating_counts(queryset):
    """How many sheets of `queryset` have each rating, as {rating: count}, every rating present."""
    counts = dict(queryset.order_by().values_list("rating").annotate(n=Count("pk", distinct=True)))
    return {rating: counts.get(rating, 0) for rating in RATINGS}


def topics_with_counts():
    """
    Every topic that a published fact sheet uses, with that number of sheets; most used first.

    Each topic has `sheet_count`, and `rating_counts` for its small bar
    of ratings (withdrawn sheets left out of the bar).
    """
    topics = list(
        Topic.objects.annotate(
            sheet_count=Count(
                "factsheet_set",
                filter=Q(factsheet_set__live=True, factsheet_set__public_id__isnull=False),
                distinct=True,
            ),
            action_count=Count(
                "action_set",
                filter=Q(action_set__live=True, action_set__public_id__isnull=False),
                distinct=True,
            ),
        )
        .filter(Q(sheet_count__gt=0) | Q(action_count__gt=0))
        .order_by("-sheet_count", "name_en", "name_ml")
    )
    # The ratings of every topic, in one query.
    by_topic = {}
    rows = (
        not_withdrawn(published_fact_sheets())
        .order_by()
        .values_list("topics", "rating")
        .annotate(n=Count("pk", distinct=True))
    )
    for topic_id, rating, n in rows:
        by_topic.setdefault(topic_id, {})[rating] = n
    for topic in topics:
        counts = by_topic.get(topic.pk, {})
        topic.rating_counts = {rating: counts.get(rating, 0) for rating in RATINGS}
    return topics


def speakers_checked_most(limit=5):
    """
    The speakers with the most published fact sheets, most first, each with `sheet_count` and `rating_counts`.
    """
    speakers = list(
        Speaker.objects.annotate(
            sheet_count=Count(
                "fact_sheets",
                filter=Q(fact_sheets__live=True, fact_sheets__public_id__isnull=False),
            )
        )
        .filter(sheet_count__gt=0)
        .order_by("-sheet_count", "name_en", "name_ml")[:limit]
    )
    rows = (
        not_withdrawn(published_fact_sheets())
        .filter(speaker__in=speakers)
        .order_by()
        .values_list("speaker", "rating")
        .annotate(n=Count("pk"))
    )
    by_speaker = {}
    for speaker_id, rating, n in rows:
        by_speaker.setdefault(speaker_id, {})[rating] = n
    for speaker in speakers:
        counts = by_speaker.get(speaker.pk, {})
        speaker.rating_counts = {rating: counts.get(rating, 0) for rating in RATINGS}
    return speakers
