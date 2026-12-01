"""
Every word of the public site's interface, in English and Malayalam.

The owner decided (29 November 2026) that the interface is collected in one
file, and that no Malayalam is made up for it: only the Malayalam that the
owner's mock-up already uses is filled in. Every other Malayalam entry is
`None`, marked "TO FILL IN" in the section headings below. The site shows
English wherever the Malayalam is missing, also when a reader has chosen
Malayalam with the header's language switch.

To add or correct a Malayalam label, replace its `None` with the text, in
quotes. Words in curly brackets, such as {date} or {count}, are filled in by
the site and must stay as they are (they may move within the sentence).

The text of the entries themselves (summaries, quotes, verdicts and so on) is
not here: it is entered in the admin in both languages. Nor are the texts of
the home page and the other editable pages, which are edited in the admin
under "Pages".
"""

# The name of the site (decided 29 November 2026), as the wordmark shows it
# and as citations write it.
SITE_NAME = "നുണയുഗം"
# The same name in Latin letters, for places that cannot show Malayalam
# letters, such as the name of a downloaded file.
SITE_NAME_LATIN = "Nunayugam"


# Each label: key -> (English, Malayalam or None).
LABELS = {
    # --- Header, menus and footer ------------------------------------------
    # Malayalam taken from the mock-up: words_vs_actions, topics, malayalam.
    # TO FILL IN: the rest.
    "skip_to_content": ("Skip to the content", None),
    "home": ("Home", None),
    "statements": ("Statements", None),
    "all_statements": ("All statements", None),
    "words_vs_actions": ("Words vs actions", "പറഞ്ഞതും ചെയ്തതും"),
    "topics": ("Topics", "വിഷയങ്ങൾ"),
    "how_we_check": ("How we check", None),
    "corrections_page": ("Corrections", None),
    "about": ("About this site", None),
    "search": ("Search", None),
    "menu": ("Menu", None),
    "english": ("English", None),
    "malayalam": ("Malayalam", "മലയാളം"),
    "language_switch": ("Language of the menus and labels", None),
    "see_every_statement_by_topic": ("See every statement by topic", None),
    "footer_nav": ("Footer", None),
    "more_nav": ("More", None),
    "breadcrumb": ("Breadcrumb", None),
    # --- Ratings ------------------------------------------------------------
    # Malayalam taken from the mock-up.
    "rating_false": ("False", "തെറ്റ്"),
    "rating_misleading": ("Misleading", "തെറ്റിദ്ധരിപ്പിക്കുന്നത്"),
    "rating_unsupported": ("Unsupported", "തെളിവില്ലാത്തത്"),
    # What each rating means, in one line. TO FILL IN: the Malayalam.
    "meaning_false": ("The record shows this is not true.", None),
    "meaning_misleading": ("Partly true, but it leaves you with the wrong picture.", None),
    "meaning_unsupported": ("Nothing in the public record backs it up.", None),
    # The same, as the list's side column writes them. TO FILL IN: the Malayalam.
    "meaning_false_short": ("the record shows it is not true.", None),
    "meaning_misleading_short": ("partly true, but it leaves you with the wrong picture.", None),
    "meaning_unsupported_short": ("nothing in the public record backs it up.", None),
    "meaning_withdrawn_short": ("we found our check was wrong. It stays here with the reason.", None),
    "how_we_rate": ("How we rate", None),
    "what_the_ratings_mean": ("What the ratings mean", None),
    # --- Withdrawn entries (retracted, in the admin) ------------------------
    # TO FILL IN: the Malayalam.
    "withdrawn": ("Withdrawn", None),
    "withdrawn_on": ("Withdrawn · {date}", None),
    "withdrawn_notice": ("This check was withdrawn on {date}. It stays online with the reason.", None),
    # --- An entry's page: the title block ------------------------------------
    # TO FILL IN: the Malayalam.
    "published_on": ("Published {date}", None),
    "facts_checked_on": ("Facts checked on {date}", None),
    "updated_on": ("Updated {date}", None),
    "see_what_changed": ("see what changed", None),
    "draft_no_id": ("Draft: no ID yet", None),
    "preview_notice": ("Preview of the public page. Readers see it only once it is published.", None),
    # --- A fact sheet's page --------------------------------------------------
    # Malayalam taken from the mock-up: the section headings, original_ml,
    # sources_for_statement and sources_for_record, nth_time_latest.
    "what_was_said": ("What was said", "പറഞ്ഞത്"),
    "translation_from": ("Translation from {language_name}", None),
    "translation": ("Translation", None),
    "original_language": ("Original · {language_name}", None),
    "original_ml": ("Original · Malayalam", "മൂലരൂപം · മലയാളം"),
    "language_en": ("English", None),
    "language_ml": ("Malayalam", "മലയാളം"),
    "language_other": ("another language", None),
    "translated_from": ("translated from {language_name}", None),
    "watch_it_being_said": ("Watch it being said", None),
    "watch_it_being_said_at": ("Watch it being said ({time})", None),
    "see_the_newspaper_report": ("See the newspaper report", None),
    "see_the_news_report": ("See the news report", None),
    "sources_for_statement": ("Sources for the statement", "പ്രസ്താവനയുടെ സ്രോതസ്സുകൾ"),
    "sources_for_statement_note": ("Where and when it was said.", None),
    "sources_for_record": ("Sources for the record", "രേഖകളുടെ സ്രോതസ്സുകൾ"),
    "sources_for_record_note": ("The documents the verdict rests on.", None),
    "each_has_saved_copy": ("Each one has a saved copy.", None),
    "our_verdict": ("Our verdict", "വിധി"),
    "what_the_record_shows": ("What the record shows", "രേഖകൾ കാണിക്കുന്നത്"),
    "said_before": ("Said before", "മുമ്പും പറഞ്ഞത്"),
    # The Malayalam sentence is the mock-up's. Its {ordinal} is filled from
    # ORDINALS_ML below; while that has no word for the number, the
    # sentence is left out.
    "nth_time_latest": (
        "This is the {ordinal} time this statement has been made.",
        "ഇത് {ordinal} തവണയാണ് ഈ പ്രസ്താവന.",
    ),
    "nth_time_of": ("This is the {ordinal} of {count} times this statement has been made.", None),
    "nth_time_label": ("{id} · {ordinal} time", None),
    "this_page": ("{id} · this page", None),
    "contradicting_actions": ("Then the government acted", None),
    "contradicting_actions_note": ("Government actions that went against this statement.", None),
    # The heading of the corrections section on a fact sheet's page, and on
    # an action's page. The Malayalam is taken from the mock-up.
    "corrections_and_updates": ("Corrections and updates", "തിരുത്തലുകൾ"),
    "corrections": ("Corrections", "തിരുത്തലുകൾ"),
    "no_corrections": ("No corrections so far.", "തിരുത്തലുകളൊന്നുമില്ല."),
    "cite_or_share": ("Cite or share", "പങ്കുവയ്ക്കാൻ"),
    "cite_this_check": ("Cite this check", None),
    "copy_citation": ("Copy citation", None),
    "copied": ("Copied", None),
    "share": ("Share", None),
    "send_on_whatsapp": ("Send on WhatsApp", None),
    "copy_link": ("Copy link", None),
    "citation_published": ("published {date}", None),
    "citation_updated": ("updated {date}", None),
    "same_topic": ("Same topic", None),
    "same_topics": ("Same topics", None),
    "more_on": ("More on {topic}", None),
    "more_on_two": ("More on {first}, and {second}", None),
    "all_statements_on": ("All {count} statements on {topic}", None),
    "all_statements_on_one": ("1 statement on {topic}", None),
    "actions_on": ("{count} words-vs-actions entries on {topic}", None),
    "actions_on_one": ("1 words-vs-actions entry on {topic}", None),
    "topic_count": ("{topic} · {count}", None),
    "more_from": ("More from {speaker} · {count} statements", None),
    "then": ("Then:", None),
    # --- Sources and saved copies --------------------------------------------
    # TO FILL IN: the Malayalam.
    "kind_video": ("Video", None),
    "kind_news_article": ("News article", None),
    "kind_newspaper_clipping": ("Newspaper clipping", None),
    "kind_official_document": ("Official document", None),
    "kind_social_media_post": ("Social media post", None),
    "kind_other": ("Source", None),
    "page_number": ("page {page}", None),
    "time_from_to": ("from {start} to {end}", None),
    "time_from": ("from {start}", None),
    "watch_the_original": ("Watch the original", None),
    "original": ("Original", None),
    "saved_copy_wayback": ("Saved copy (Internet Archive)", None),
    # The Wayback Machine's full-page screenshot of the page (added 1 December 2026).
    "saved_screenshot_wayback": ("Screenshot (Internet Archive)", None),
    "saved_copy_archive_today": ("Saved copy (archive.today)", None),
    "saved_video_file": ("Saved video file · {type}, {size}", None),
    "saved_scan": ("Saved scan of the page · {type}, {size}", None),
    "saved_file": ("Saved file · {type}, {size}", None),
    "saved_file_no_size": ("Saved file · {type}", None),
    "excerpt_translation": ("Translation: “{text}”", None),
    # --- Corrections (their kinds) ----------------------------------------------
    # Malayalam taken from the mock-up: update. TO FILL IN: the rest.
    "correction_correction": ("Correction", None),
    "correction_clarification": ("Clarification", None),
    "correction_update": ("Update", "പുതുക്കൽ"),
    # --- An action's page ------------------------------------------------------
    # Malayalam taken from the mock-up: said, did, the section headings, and
    # the government order type and gap.
    "said": ("Said", "പറഞ്ഞത്"),
    "did": ("Did", "ചെയ്തത്"),
    "said_on": ("Said · {date}", None),
    "did_on": ("Did · {date}", None),
    "days_later": ("{count} days later", None),
    "one_day_later": ("1 day later", None),
    "source_for_said": ("Source for what was said", "പറഞ്ഞതിന്റെ സ്രോതസ്സ്"),
    "sources_for_said": ("Sources for what was said", None),
    "source_for_done": ("Source for what was done", "ചെയ്തതിന്റെ സ്രോതസ്സ്"),
    "sources_for_done": ("Sources for what was done", None),
    "what_was_done": ("What was done", "ചെയ്തത്"),
    "why_it_matters": ("Why it matters", "എന്തുകൊണ്ട് പ്രധാനം"),
    "see_the_check": ("See the check of this statement: {id}", None),
    # The gap between the words and the action, by type of action.
    "days_between_government_order": (
        "{count} days between the words and the order",
        "പറഞ്ഞതിനും ഉത്തരവിനുമിടയിൽ {count} ദിവസം",
    ),
    "days_between_cabinet_decision": ("{count} days between the words and the decision", None),
    "days_between_legislation": ("{count} days between the words and the law", None),
    "days_between_budget_spending": ("{count} days between the words and the spending", None),
    "days_between_appointment": ("{count} days between the words and the appointment", None),
    "days_between_reversal": ("{count} days between the words and the reversal", None),
    "days_between_other": ("{count} days between the words and the action", None),
    # Types of action. Malayalam taken from the mock-up: government order.
    "type_government_order": ("Government order", "സർക്കാർ ഉത്തരവ്"),
    "type_cabinet_decision": ("Cabinet decision", None),
    "type_legislation": ("Legislation", None),
    "type_budget_spending": ("Budget spending", None),
    "type_appointment": ("Appointment", None),
    "type_reversal": ("Reversal", None),
    "type_other": ("Other action", None),
    "said_did_short": ("Said {said} · did {did}", None),
    # --- Lists, filters and search ---------------------------------------------
    # Malayalam taken from the mock-up: all_checked_statements.
    "all_checked_statements": ("All checked statements", "പരിശോധിച്ച എല്ലാ പ്രസ്താവനകളും"),
    "all_actions": ("Words vs actions", "പറഞ്ഞതും ചെയ്തതും"),
    "all_actions_intro": ("Government actions that went against what the government said.", None),
    "search_placeholder": ("A word, a person or a topic, in English or Malayalam", None),
    "rating": ("Rating", None),
    "all": ("All", None),
    "topic": ("Topic", None),
    "all_topics": ("All topics", None),
    "who_said_it": ("Who said it", None),
    "who_acted": ("Who acted", None),
    "anyone": ("Anyone", None),
    "type_of_action": ("Type of action", None),
    "all_types": ("All types", None),
    "sort": ("Sort", None),
    "newest_first": ("Newest first", None),
    "oldest_first": ("Oldest first", None),
    "most_repeated": ("Most repeated", None),
    "apply_filters": ("Show", None),
    "clear_filters": ("Clear", None),
    "showing_statements": ("Showing {shown} of {total} statements, {order}", None),
    "showing_actions": ("Showing {shown} of {total} entries, {order}", None),
    "order_newest": ("newest first", None),
    "order_oldest": ("oldest first", None),
    "order_repeated": ("most repeated first", None),
    "nothing_found": ("Nothing matches these filters.", None),
    "show_more": ("Show more", None),
    "said_n_times": ("Said {count} times", None),
    "said_n_times_since": ("Said {count} times since {month}", None),
    "checked_most_often": ("Checked most often", None),
    "search_title": ("Search", None),
    "search_results_for": ("Results for “{query}”", None),
    "search_hint": ("Search the statements and the words-vs-actions entries, in English or Malayalam.", None),
    "statements_found": ("Statements · {count}", None),
    "actions_found": ("Words vs actions · {count}", None),
    "see_all_results": ("See all {count} in the list", None),
    "no_results": ("Nothing found.", None),
    # --- Home page ----------------------------------------------------------------
    # The home page's own text is edited in the admin; these are the fixed
    # labels around it. TO FILL IN: the Malayalam.
    "pinned": ("Pinned", None),
    "also_pinned": ("Also pinned", None),
    "latest": ("Latest", None),
    "also_new": ("Also new", None),
    "sources_all_saved": ("{count} sources, all saved", None),
    "sources_some_saved": ("{count} sources, {saved} saved", None),
    "one_source_saved": ("1 source, saved", None),
    "one_source": ("1 source", None),
    "read_the_full_check": ("Read the full check", None),
    "see_all_statements": ("See all {count} checked statements", None),
    "see_all": ("See all {count}", None),
    "the_count_so_far": ("The count so far", None),
    "words_vs_actions_kicker": ("Words vs actions", "പറഞ്ഞതും ചെയ്തതും"),
    # --- Editable pages -------------------------------------------------------------
    "on_this_page": ("On this page", None),
    "corrections_list_empty": ("No corrections or withdrawals so far.", None),
    # --- Not found ----------------------------------------------------------------------
    "not_found_title": ("Page not found", None),
    "not_found_text": ("There is no page at this address. It may have been typed wrongly.", None),
}

# Ordinal words for "the third time". English to the tenth; after that the
# site writes "11th" and so on.
ORDINALS_EN = {
    1: "first",
    2: "second",
    3: "third",
    4: "fourth",
    5: "fifth",
    6: "sixth",
    7: "seventh",
    8: "eighth",
    9: "ninth",
    10: "tenth",
}

# The same in Malayalam, as used in "ഇത് മൂന്നാം തവണയാണ്". Only the third is
# in the mock-up. TO FILL IN: the others. Where one is missing, the
# Malayalam sentence is left out.
ORDINALS_ML = {
    3: "മൂന്നാം",
}

# Month names in Malayalam, January first. CHECK: the mock-up spells
# March, June, July, September, October and November this way (in "2026
# നവംബർ 4" and in inflected forms such as "സെപ്റ്റംബറിൽ"). The other six
# come from Django's own Malayalam translation, written with the modern
# single-character chillu letters as the mock-up does.
MONTHS_ML = [
    "ജനുവരി",
    "ഫെബ്രുവരി",
    "മാർച്ച്",
    "ഏപ്രിൽ",
    "മേയ്",
    "ജൂൺ",
    "ജൂലൈ",
    "ആഗസ്ത്",
    "സെപ്റ്റംബർ",
    "ഒക്ടോബർ",
    "നവംബർ",
    "ഡിസംബർ",
]
