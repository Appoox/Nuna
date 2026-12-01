# Specification

The agreed design of the fact tracker, നുണയുഗം (Nunayugam), as decided by the
owner up to 1 December 2026. Anything not written here is **not decided**: ask.

Contents: [Scope](#1-scope) · [Data model](#2-data-model) · [Choices](#3-choices) ·
[Rules](#4-rules) · [The public site](#4a-the-public-site) ·
[Analytics](#4b-analytics) · [The Wayback job and background jobs](#4c-the-wayback-job-and-background-jobs) ·
[Production](#4d-production) ·
[Left out on purpose](#5-left-out-on-purpose) ·
[Parked and undecided](#6-parked-and-undecided) ·
[Ask before each step](#7-ask-before-each-step) ·
[Provisional choices](#8-provisional-choices) · [Useful facts](#9-useful-facts)

## 1. Scope

- The tracker records statements by the current Kerala government that are
  false, misleading or unsupported, with the evidence for the statement and
  for the truth.
- It also records government actions, but only actions that contradict a
  statement. Room is left to record any notable action later.
- The site is meant to be cited, so entries have permanent IDs, sources are
  archived, and nothing published is ever deleted.
- Everything is bilingual: English and Malayalam.
- Fact sheets, actions, sources, speakers and topics may each have a cover:
  an image, and optionally a video (decided 18–19 November 2026). A cover is
  never required.
- There is one editor, the owner. There is no review workflow.
- The site's name is നുണയുഗം (Nunayugam), decided 29 November 2026.
- The public front end follows the owner's mock-up (v4), built on the owner's
  request of 29 November 2026 as one patch (0007). Each entry has a single
  page showing English and Malayalam together. Its decisions are in section
  4a.
- The site measures its own readers with its own analytics, taken from the
  Simple Law website on the owner's request of 29 November 2026 (patch
  0008), at its first level only: no consent banner, no cookie, and the IP
  address is never read. Its decisions are in section 4b.

## 2. Data model

How to read the diagrams:

- `«snippet»` is a Wagtail snippet with its own admin screens. `FactSheet` and
  `Action` also use `DraftStateMixin`, `RevisionMixin`, `PreviewableMixin` and
  `ClusterableModel`: drafts, version history and preview. `Source` is a
  `ClusterableModel` so its saved copies are edited inside its form.
- `«setting»` is a Wagtail setting: one row for the whole site, edited on its
  own admin screen.
- `«inline»` is an `Orderable` child with a `ParentalKey`, edited inside its
  parent's form.
- `«abstract»` is an abstract Django model with no table.
- A filled diamond means the parent owns the child. A plain arrow is a
  `ForeignKey` or many-to-many. `1..*` means at least one is needed to publish.
- A box marked `«see fig. N»` is drawn in full in that figure.
- `_en` / `_ml` pairs hold the same text in both languages. Quotes and
  excerpts keep their original language in `*_original`, with a translation
  into the other language in `*_translation`.

Which app holds what:

| App | Models |
| --- | --- |
| `entries` | `Speaker`, `Topic`, `Cover`, `PublicIdSettings`, `Entry`, `FactSheet`, `ChartPart`, `Action`, `Correction`, `FactSheetCorrection`, `ActionCorrection` (all built) |
| `evidence` | `Source`, `Capture`, `Citation`, `StatementCitation`, `TruthCitation`, `ActionCitation`, `ContradictedCitation` (all built) |
| `website` | `HomePage`, `HomePin`, `TextPage`, `CorrectionsPage` (Wagtail pages, built 29 November 2026) |
| `analytics` | `PageView`, `Event`, `ServerHit`, `DailyTotal` (built 29 November 2026; section 4b) |
| `jobs` | No models: the admin's "Background jobs" screen and the shared cache table the worker writes its status to (built 1 December 2026; section 4c) |
| `api` | No models: the read-only API and the bulk downloads |

`Correction` and its two subclasses live in `entries` (decided 15 November
2026): a correction is part of an entry's public record.

`evidence` imports from `entries`, because its citations point at fact sheets
and actions. `entries` therefore never imports from `evidence`. The choice
lists both apps use (`*_language`, `*_precision`) are in `entries/choices.py`.
`website` imports from both, and neither imports from it. `analytics`
imports from none of the three: the public site's base template loads its
template tag, and it records Wagtail pages by their id. `jobs` imports from
none of the others either: it reads Django-Q2's own records.

### 2.1 Fact sheets

A fact sheet is one statement by one speaker on one date: who said it, when,
the exact quote, a one-line summary, the rating and the truth. A repeat of an
earlier statement is a new fact sheet whose `repeat_of` points to the first
sheet. `Entry` holds what fact sheets and actions share, including the cover
fields (figure 5). `PublicIdSettings` holds the letters of the public IDs.

```mermaid
%% Figure 1: a fact sheet is one statement by one speaker on one date.
%% A repeat of an earlier statement is its own fact sheet; repeat_of points to the first one.
classDiagram
direction LR
class Entry {
  <<abstract>>
  public_id : PositiveIntegerField
  slug : SlugField
  topics : ParentalManyToManyField
  retracted_on : DateField
  retraction_reason_en : TextField
  retraction_reason_ml : TextField
  display_id() str
}
class Topic {
  <<snippet>>
  name_en : CharField
  name_ml : CharField
}
class Speaker {
  <<snippet>>
  kind : CharField
  name_en : CharField
  name_ml : CharField
}
class PublicIdSettings {
  <<setting>>
  fact_sheet_prefix : CharField
  action_prefix : CharField
}
class FactSheet {
  <<snippet>>
  statement_en : TextField
  statement_ml : TextField
  rating : CharField
  speaker : ForeignKey
  speaker_title_en : CharField
  speaker_title_ml : CharField
  said_on : DateField
  said_on_precision : CharField
  quote_original : TextField
  quote_language : CharField
  quote_translation : TextField
  verdict_en : TextField
  verdict_ml : TextField
  truth_en : RichTextField
  truth_ml : RichTextField
  truth_as_of : DateField
  repeat_of : ForeignKey
  validate_publishable()
}
Entry <|-- FactSheet
Entry "0..*" --> "0..*" Topic : topics
FactSheet "0..*" --> "1" Speaker : speaker
FactSheet "0..*" --> "0..1" FactSheet : repeat_of
Entry ..> PublicIdSettings : display_id() reads the letters
```

### 2.2 Actions

An action contradicts exactly one statement. Either `contradicted_fact_sheet`
links to the fact sheet that holds it, or the other `contradicted_*` fields
store the statement inside the action. Never both, never neither. `actor` is
who took the action. Both at once is refused on every save, drafts included;
neither is refused when publishing (decided 19 November 2026). The form has
the fact sheet chooser, then a folded section "Or: the statement, stored
here" with the stored statement's fields and citations (decided 19 November
2026).

```mermaid
%% Figure 2: an action contradicts exactly one statement. That statement is either a linked
%% fact sheet (contradicted_fact_sheet) or stored inside the action (the contradicted_* fields).
%% Boxes marked «see fig.» are models whose fields are shown in figure 1.
classDiagram
direction LR
class Entry {
  <<see fig. 1>>
}
class FactSheet {
  <<see fig. 1>>
}
class Speaker {
  <<see fig. 1>>
}
class Action {
  <<snippet>>
  kind : CharField
  title_en : CharField
  title_ml : CharField
  action_type : CharField
  actor : ForeignKey
  acted_on : DateField
  acted_on_precision : CharField
  description_en : RichTextField
  description_ml : RichTextField
  significance_en : RichTextField
  significance_ml : RichTextField
  contradicted_fact_sheet : ForeignKey
  contradicted_speaker : ForeignKey
  contradicted_speaker_title_en : CharField
  contradicted_speaker_title_ml : CharField
  contradicted_said_on : DateField
  contradicted_said_on_precision : CharField
  contradicted_quote_original : TextField
  contradicted_quote_language : CharField
  contradicted_quote_translation : TextField
  validate_publishable()
}
Entry <|-- Action
Action "0..*" --> "0..1" FactSheet : contradicted_fact_sheet
Action "0..*" --> "1" Speaker : actor
Action "0..*" --> "0..1" Speaker : contradicted_speaker
```

### 2.3 Evidence

Every citation points to one `Source` and says where in it to look: a page, a
start and end time, a note, or the exact excerpt. One source can back many
entries. Its `Capture` rows are saved copies. `status`, `job_id`, `error`,
`requested_url`, `requested_at`, `checked_at`, `attempts` and
`next_attempt_at` belong to the automatic Wayback capture (section 4c); an
empty `requested_url` marks a copy added by hand. `published_on_precision`
says how much of a source's publication date is known (rule 16).

```mermaid
%% Figure 3: evidence. Each citation points at one Source and says where in it to look.
%% Boxes marked «see fig.» are models whose fields are shown in figures 1 and 2.
classDiagram
direction TB
class FactSheet {
  <<see fig. 1>>
}
class Action {
  <<see fig. 2>>
}
class StatementCitation {
  <<inline>>
  fact_sheet : ParentalKey
}
class TruthCitation {
  <<inline>>
  fact_sheet : ParentalKey
}
class ActionCitation {
  <<inline>>
  action : ParentalKey
}
class ContradictedCitation {
  <<inline>>
  action : ParentalKey
}
class Citation {
  <<abstract>>
  source : ForeignKey
  page : PositiveIntegerField
  start_seconds : PositiveIntegerField
  end_seconds : PositiveIntegerField
  locator_note : CharField
  excerpt_original : TextField
  excerpt_translation : TextField
}
class Source {
  <<snippet>>
  kind : CharField
  title : CharField
  publisher : CharField
  language : CharField
  published_on : DateField
  published_on_precision : CharField
  original_url : URLField
  notes : TextField
}
class Capture {
  <<inline>>
  source : ParentalKey
  method : CharField
  url : URLField
  file : FileField
  sha256 : CharField
  captured_at : DateTimeField
  status : CharField
  job_id : CharField
  error : TextField
  requested_url : URLField
  requested_at : DateTimeField
  checked_at : DateTimeField
  attempts : PositiveSmallIntegerField
  next_attempt_at : DateTimeField
}
FactSheet "1" *-- "1..*" StatementCitation : statement_citations
FactSheet "1" *-- "0..*" TruthCitation : truth_citations
Action "1" *-- "1..*" ActionCitation : action_citations
Action "1" *-- "0..*" ContradictedCitation : contradicted_citations
Citation <|-- StatementCitation
Citation <|-- TruthCitation
Citation <|-- ActionCitation
Citation <|-- ContradictedCitation
Citation "0..*" --> "1" Source : source
Source "1" *-- "0..*" Capture : captures
```

### 2.4 Corrections

A public, dated log on every fact sheet and action, separate from Wagtail's
internal version history.

```mermaid
%% Figure 4: the public corrections log on fact sheets and actions.
%% Boxes marked «see fig.» are models whose fields are shown in figures 1 and 2.
classDiagram
direction TB
class FactSheet {
  <<see fig. 1>>
}
class Action {
  <<see fig. 2>>
}
class Correction {
  <<abstract>>
  corrected_on : DateField
  kind : CharField
  note_en : TextField
  note_ml : TextField
}
class FactSheetCorrection {
  <<inline>>
  fact_sheet : ParentalKey
}
class ActionCorrection {
  <<inline>>
  action : ParentalKey
}
FactSheet "1" *-- "0..*" FactSheetCorrection : corrections
Action "1" *-- "0..*" ActionCorrection : corrections
Correction <|-- FactSheetCorrection
Correction <|-- ActionCorrection
```

### 2.5 Covers

Decided 18–19 November 2026. Every fact sheet, action, source, speaker and topic
may have a cover. `Cover` is an abstract model, so its fields are copied into
each of them. The image comes from Wagtail's own image library, which makes
resized copies for lists and share previews. The video is a file stored on
the server; when both are set, the image is the video's still frame. Every
cover field is optional.

```mermaid
%% Figure 5: the optional cover. Cover is abstract: its fields are copied into each model below.
%% Boxes marked «see fig.» are models whose fields are shown in figures 1, 2 and 3.
classDiagram
direction TB
class Cover {
  <<abstract>>
  cover_image : ForeignKey
  cover_video : FileField
  cover_alt_en : CharField
  cover_alt_ml : CharField
  cover_caption_en : TextField
  cover_caption_ml : TextField
  cover_credit : CharField
  cover_origin_url : URLField
}
class Image {
  <<Wagtail image library>>
}
class Entry {
  <<see fig. 1>>
}
class Source {
  <<see fig. 3>>
}
class Speaker {
  <<see fig. 1>>
}
class Topic {
  <<see fig. 1>>
}
Cover <|-- Entry
Cover <|-- Source
Cover <|-- Speaker
Cover <|-- Topic
Cover "0..*" --> "0..1" Image : cover_image
```

### 2.6 The chart of what the record shows

Decided 29 November 2026 ("build"). A fact sheet may have one small chart of
squares, as in the mock-up: 14 squares for 14 district hospitals, 6 solid,
1 striped and 7 outlined. The chart is optional and drawn only when it has
parts.

```mermaid
%% Figure 6: the optional chart of a fact sheet.
classDiagram
direction LR
class FactSheet {
  <<see fig. 1>>
  chart_title_en : CharField
  chart_title_ml : CharField
  chart_note_en : CharField
  chart_note_ml : CharField
}
class ChartPart {
  <<inline>>
  fact_sheet : ParentalKey
  count : PositiveIntegerField
  label_en : CharField
  label_ml : CharField
  style : CharField
}
FactSheet "1" *-- "0..*" ChartPart : chart_parts
```

### 2.7 The site's editable pages

Wagtail pages, edited under "Pages" in the admin, with drafts, versions and
preview (decided 29 November 2026: page text is editable in the admin).

```mermaid
%% Figure 7: the editable pages. HomePage is the site's root, at "/".
classDiagram
direction TB
class HomePage {
  <<page>>
  hero_*_en / _ml
  hero_points : StreamField
  main_pin : ForeignKey
  count_*_en / _ml
  section headings _en / _ml
  method_steps : StreamField
  quote_*_en / _ml
  closing_text_en / _ml
  how_we_check_page : ForeignKey
  about_page : ForeignKey
  corrections_page : ForeignKey
  footer_text_en / _ml
}
class HomePin {
  <<inline>>
  page : ParentalKey
  fact_sheet : ForeignKey
  action : ForeignKey
}
class TextPage {
  <<page>>
  title_ml : CharField
  intro_en / intro_ml : TextField
  body_en / body_ml : StreamField
}
class CorrectionsPage {
  <<page>>
  title_ml : CharField
  intro_en / intro_ml : TextField
}
HomePage "1" *-- "0..3" HomePin : pins
HomePage "1" --> "0..*" TextPage : children
HomePage "1" --> "0..1" CorrectionsPage : child
```

## 3. Choices

| Field | Values |
| --- | --- |
| `FactSheet.rating` | false · misleading · unsupported |
| `*_precision` | day · month · year |
| `*_language` | ml · en · other |
| `Speaker.kind` | person · body |
| `Action.kind` | contradiction · notable (only "contradiction" can be chosen for now) |
| `Action.action_type` | government_order · cabinet_decision · legislation · budget_spending · appointment · reversal · other |
| `Source.kind` | video · news_article · newspaper_clipping · official_document · social_media_post · other |
| `Capture.method` | wayback · wayback_screenshot · archive_today · stored_file |
| `Capture.status` | pending · ok · failed |
| `Correction.kind` | correction · clarification · update |
| Cover video file types | mp4 · webm (`COVER_VIDEO_EXTENSIONS` in `config/settings.py`) |
| `ChartPart.style` | solid (dark) · striped (red) · outline (red) |

`archive_link` was removed from `Source.kind` on 15 November 2026: the kind
says what a source is, and that it survives only as an archive is shown by its
saved copies. `social_media_post` was added the same day.

## 4. Rules

1. **Public IDs.** `public_id` is assigned the first time an entry is
   published, with one sequence for fact sheets and another for actions. The
   prefix letters (`C` and `A` unless changed) are set once in the site
   settings before launch. Drafts have no number. An ID is written as the
   letters, a hyphen and the number, with no leading zeros: `C-123`
   (decided 18–19 November 2026). The letters are edited on the admin's
   "Public IDs" screen. Each kind's letters can be changed until the first
   entry of that kind is published, and are locked after that.
2. **Retract, never delete.** A published entry is never deleted. Retracting
   sets `retracted_on` and a reason, and the entry stays public with a notice.
   Only drafts that were never published can be deleted. A source or speaker
   that an entry uses cannot be deleted. Neither can a topic that an entry
   uses (decided 18–19 November 2026). A published entry also cannot be
   unpublished or given an expiry date; a publish can still be scheduled
   for later (decided 18–19 November 2026). A retraction needs both its date
   and a reason in at least one language.
3. **Publishing a fact sheet** needs the statement summary in at least one
   language, a rating, a speaker, a date, the exact quote and at least one
   statement citation. It also needs at least one truth citation, unless the
   rating is Unsupported. The quote's translation, the verdict, the
   explanation, the "facts checked on" date (`truth_as_of`), the speaker's
   title and topics are optional. Drafts can be saved without any of this.
   Publishing also needs a slug (decided 18–19 November 2026) and the quote's
   language (confirmed 19 November 2026). The checks run when Publish is
   pressed, including when a publish is scheduled for later.
4. **Publishing an action** needs a title and description in at least one
   language, a date, a type, who acted, why it matters (`significance`), at
   least one citation for the action, and the contradicted statement: either a
   linked fact sheet, or a stored statement with its speaker, date, exact
   quote and at least one citation. It also needs a slug. A linked fact sheet
   must be published first; the action can be saved as a draft before that
   (decided 19 November 2026). The stored statement's quote language, the
   speaker's title then and the translation are optional (decided 19 November
   2026). Drafts can be saved without any of this, but never with both a
   linked fact sheet and a stored statement. Only actions of the kind
   "contradiction" can be saved for now.
5. **Repeats.** `repeat_of` must point to a sheet that is not itself a repeat.
   A sheet cannot repeat itself, and a sheet that others repeat cannot become
   a repeat. A repeat may be saved as a draft before the sheet it repeats is
   published, but it can only be published once that sheet is (decided
   18–19 November 2026). A sheet that others repeat cannot be deleted.
6. **Languages.** Either language can be written first. There is no separate
   Malayalam address and no "language ready" rule.
7. **Speakers and topics.** Each needs a name in at least one language. The
   software has no rule about who can be added. A speaker has a name only; the
   title at the time is stored on each fact sheet.
8. **Archiving.** Saving a source with an original URL queues a Wayback
   capture on the Django-Q2 worker, when the source has no Wayback copy that
   is saved or pending, or when its original URL has changed (built in patch
   9; section 4c). The result is a `Capture` with a status, the Internet
   Archive's job ID and, on failure, the error, plus a second copy for the
   Archive's full-page screenshot. archive.today links and stored files are
   added by hand. Stored files are the full files, are public, and carry a
   SHA-256 hash. A Wayback link can also be added by hand, for example an
   older snapshot of a page that was later changed. A copy added by hand has
   the status `ok` and no job ID.
9. **Storage.** Stored files are kept on the server's disk for now.
10. **Public data.** A read-only JSON API plus bulk CSV and JSON downloads.
    Both carry published entries only, show retracted ones with their
    retraction, and always include both languages. A source's `notes` are
    internal and never public.
11. **Version history** is kept for fact sheets and actions only.
12. **Admin menu.** Every model has its own item in the Wagtail main menu.
    Wagtail pages (the home page and the text pages) stay under Wagtail's
    own "Pages" item (decided 1 December 2026).
13. **Sources.** A source needs a kind and a title. Language, publisher,
    publication date, original URL and notes are optional. Two sources may
    have the same original URL: the second one is saved, and the admin then
    shows a warning that names the others. Only exactly the same address
    counts. The list shows the newest added source first.
14. **Saved copies.** A Wayback or archive.today copy needs a link and refuses
    a file. A Wayback link must be on `web.archive.org`; archive.today links
    are not checked, because that site uses many changing addresses. A
    stored-file copy needs a file and may also have a link, for the address
    the file was downloaded from. `captured_at` starts as the time the copy is
    added and can be changed.
15. **Stored files.** Allowed types, judged by the file name's extension: pdf ·
    jpg · jpeg · png · webp · mp4 · webm · mkv · mov · mp3 · m4a · ogg · wav ·
    html · mhtml. The largest file is 500 MB; the number is `STORED_FILE_MAX_MB`
    in `.env`. A file keeps its own name inside a folder for the year and month
    of the upload, such as `captures/2026/11/Budget_speech.pdf`, with Django's
    standard clean-up of the name (see section 9). Only a new upload is
    checked: a file that is already stored is never refused later.
16. **Partial dates.** When a date's precision is month or year, the date is
    stored exactly as typed. Only the display hides the part that is not
    known. This holds for a source's publication date, a fact sheet's date,
    and an action's two dates (when it acted, and when a stored statement
    was made).
17. **Slugs.** A fact sheet's English slug is filled in from the English
    summary when left empty, and can be changed at any time, also after
    publishing (decided 18–19 November 2026). Malayalam text gives no slug, so a
    sheet with only a Malayalam summary needs one typed in before publishing.
    Actions work the same way, from the English title (decided 19 November
    2026).
18. **The explanation** (`truth_en`, `truth_ml`) allows Wagtail's full default
    rich text: headings, bold, italic, lists, horizontal rule, links, links to
    documents, images and embeds (decided 18–19 November 2026, after the concern
    that images, documents and embeds are not archived like sources was
    raised). An action's description and "why it matters" allow the same
    (decided 19 November 2026).
19. **Autosave.** Wagtail's autosave of drafts stays on for fact sheets and
    actions (decided 18–19 November 2026). It never publishes.
20. **Preview.** The admin preview of a fact sheet or an action opens on its
    public page (since 29 November 2026). Its second view, "Plain record", is
    the plain page used before the front end existed: every public field in
    both languages, the citations with their saved copies, the chart, the
    repeats and the corrections (decided 18–19 November 2026). Actions get the
    same, and a fact sheet's plain record also lists the actions that
    contradict it (decided 19 November 2026).
21. **Covers.** See section 2.5. A cover video must be an mp4 or webm file, no
    larger than `STORED_FILE_MAX_MB`, and is stored as
    `covers/<year>/<month>/<name>`. As with stored files, only a new upload is
    checked. Deleting an image from the image library removes it from the
    covers that used it.

22. **The chart** (section 2.6). Each part needs at least one square and a
    label in at least one language (the database also enforces the label).
    A chart has at most 100 squares in all (`CHART_MAX_SQUARES`), checked on
    every save, drafts included.

## 4a. The public site

Decided on 29 November 2026, from the owner's mock-up (v4) and the answers
to the questions asked before building it.

1. **Technology.** Django templates drawn on the server, one hand-written CSS
   file (`website/static/website/site.css`), a little plain JavaScript, no
   build step. Every page works without JavaScript. The fonts (Newsreader,
   Schibsted Grotesk, Manjari, Noto Serif Malayalam) are served from the site
   itself, with their licences (`website/static/website/fonts/OFL.txt`).
2. **Addresses.** An entry is at `/C-142/<slug>/`. `/C-142/`, any older
   slug, lower case and leading zeros forward to it. Lists are at
   `/statements/` and `/words-vs-actions/`, with their filters in the
   address. Topic and speaker links open the filtered list
   (`?topic=…`, `?speaker=…`); topics and speakers have no pages of their own.
3. **IDs** stay as rule 1 says, without leading zeros: C-142, not C-0142.
4. **The language switch** in the header changes the menus and labels only,
   and is remembered in the reader's browser (a cookie). The address stays the
   same, and entries always show both languages. On the editable text pages
   it also chooses which body is shown.
5. **Interface words** are in `website/labels.py`. Only the Malayalam the
   mock-up uses is filled in; every other Malayalam label is left for the
   owner, and English shows until it is filled in. Nothing is made up.
6. **Pinned entries.** The home page shows one main pinned fact sheet and up
   to three more pinned entries (fact sheets or actions), chosen on the home
   page in the admin. With none chosen, the newest are shown.
7. **Withdrawn.** The public word for a retracted entry is "Withdrawn". Its
   page keeps a notice at the top with the date and the reason in both
   languages.
8. **"Updated"** on an entry's page is the date of its newest correction
   note, linking to the corrections; re-publishing alone does not count.
9. **Counts** are of published entries. Withdrawn ones are left out of the
   counts by rating and of the home page's totals, but are listed.
10. **Covers** are used only as the image of a link preview, for now.
11. **Left until later:** the share image and "Download the image for this
    check" (section 6); the download links and "Take the whole list with you",
    until the API step.
12. **Editable pages.** The home page's text, "How we check", "About this
    site" and the corrections page's introduction are edited in the admin
    (section 2.7). Migration `website/0002` created them with the mock-up's
    text, the owner's gaps such as [START MONTH] and [LICENCE] included.

## 4b. Analytics

Decided on 29 November 2026: the owner asked for the analytics of the Simple
Law website (`Appoox/simple_law_website`, its `analytics` app) and answered
the questions that followed. Built in patch 0008, on top of patch 0007.

1. **Level A only.** Simple Law measures at three levels; Nuna takes the
   first, which needs nothing from the visitor. There is no consent banner,
   no cookie, and the IP address is never read or stored. A test fails if
   the app's code names the headers that carry it.
2. **What is recorded for each page view:** the page and its path (never
   the query string, so a search's words are not kept), the referring
   **domain** only, the three `utm_` campaign tags, the browser's family,
   operating system and device class (the User-Agent string itself is not
   kept), the browser's first preferred language, the language the site was
   shown in (the header's switch), the screen's width class, the time on the
   page, how far it was scrolled, and clicks on WhatsApp, email and phone
   links, links to other sites and file downloads (a document's title or a
   stored file's name; never an address or number). The **country** comes
   from the browser's time zone, reported by the page script.
3. **Every request** the site answers is also counted (path, status, time
   taken, and a crawler's name), for the "Site health" reports.
4. **Never counted:** the admin, the admin's previews, the analytics
   endpoint, static and uploaded files, and anyone logged in.
5. **Collection.** The middleware (`analytics/middleware.py`) writes the
   rows; a small script on every public page (`{% analytics_script %}` in
   `website/templates/website/base.html`) completes the page view and
   reports clicks to `/site-activity/`, with a signed token that can only
   describe its own page view.
6. **Retention.** Raw rows are kept 13 months; daily totals forever. The
   nightly job (03:30 India time) writes the totals, then deletes the old
   rows.
7. **The worker.** Django-Q2, with its queue in PostgreSQL, set up in the
   same patch: the `worker` service in `compose.yaml` runs `qcluster`, and
   migration `analytics/0002` creates the nightly schedule.
8. **The dashboard** is Simple Law's in full: tiles, the trend chart, the
   globe and flat map of countries, ranked lists, clicks, site health, the
   months since measuring began, and a CSV file for every list. It is under
   **Analytics** in the admin's menu, with a seven-day panel on the admin's
   home page, for **superusers only**: its permission
   (`analytics.view_dashboard`) is given to no group.
9. **Saying what is measured.** "About this site" gets a short paragraph
   on what the site measures, written by the owner in the admin (decided
   1 December 2026). Nothing in the code adds it.

## 4c. The Wayback job and background jobs

Decided between 29 November and 1 December 2026 (the owner's answers 4–12
and 34–41), and built in patch 0009.

1. **Keys.** The owner creates an archive.org account and puts its two keys
   in `.env` (`WAYBACK_ACCESS_KEY`, `WAYBACK_SECRET_KEY`), from
   https://archive.org/account/s3.php. Without both, saving a source queues
   nothing, and the worker logs once that the keys are missing.
2. **Which saves queue a capture.** A save of a source with an original URL,
   when the source has no Wayback copy (of its page) that is saved or
   pending, or when its original URL has just changed. A Wayback link added
   by hand counts. A failed copy does not.
3. **"Save and make a new Wayback copy"**, beside "Save" on a source's edit
   screen, asks for a new copy even when one exists, for a page that has
   changed.
4. **What is asked for.** A plain capture plus a full-page screenshot. The
   screenshot is a second copy of the kind "Wayback screenshot", linked to
   the Archive's screenshot address; the public page labels it "Screenshot
   (Internet Archive)". No linked pages are captured.
5. **Pacing.** One request at a time, at least 10 seconds apart. The result
   is asked for every 30 seconds, for up to 10 minutes. A copy's time is the
   Archive's capture time; its link is the Archive's address for the
   snapshot, with the address it finally captured (after redirects).
6. **Retries.** A temporary error is tried again three times, after 10
   minutes, 1 hour and 6 hours; the fourth temporary error fails the copy.
   A permanent error fails it at once. The lists of codes are in
   `evidence/wayback.py`.
7. **In the admin.** An automatic copy shows where it stands in one line on
   its source's form, and its method, link, file and time are read-only.
   The Sources list filters by Wayback copy (saved, pending, failed, none).
   The admin's home page shows "Saved copies that failed" while at least one
   has.
8. **Older sources.** `manage.py wayback_capture_missing` queues every
   source with an original URL and no Wayback copy, once, after the keys are
   set.
9. **How the job runs.** Every minute on the schedule "wayback: captures"
   (migration `evidence/0005`), and straight after a save. A run that
   succeeds is not recorded; a run that fails is.
10. **"Background jobs"** in the admin, for superusers (menu order 180), in
    its own app, `jobs`: whether the worker is running (live), its
    schedules with "Run now", the tasks waiting, and the last 100 finished
    tasks with "Try again" on a failed one.
11. **The worker's live status** is kept in a shared cache in PostgreSQL
    (Django's database cache, the "worker" cache, table
    `jobs_worker_cache`), so the web process can read it.

## 4d. Production

Decided on 1 December 2026 (the owner's answers 21–27, 38 and 42–52) and
built in patch 0010, before the API, on the owner's request. How to run it
is in `docs/production.md`.

1. **Server.** The owner's Hetzner Cloud server, with Docker Compose. It
   needed a public IPv4 address (bought): GitHub and the Wayback Machine
   have no IPv6 address, and visitors without IPv6 must reach the site.
2. **Address.** `nunayugam.com`, bought from Cloudflare, its A and AAAA
   records "DNS only". `www.nunayugam.com` redirects to it.
3. **Setup.** `compose.prod.yaml`: Caddy (HTTPS from Let's Encrypt, on its
   own), Django under gunicorn, the worker, PostgreSQL and the backups. Only
   Caddy is reachable from outside. The code is cloned from GitHub on the
   server; one command updates it: `git pull` and
   `docker compose -f compose.prod.yaml up -d --build`. Migrations run when
   the web container starts.
4. **Static files** are served by Django through WhiteNoise, hashed and
   compressed; uploaded files by Caddy. A stored HTML file is always
   downloaded, and a browser told to run nothing in it.
5. **No access log** in Caddy or gunicorn: no visitor's IP address is
   recorded anywhere (section 4b).
6. **Backups** every night at 02:30 India time to the owner's personal
   Google Drive, with rclone: a dump of the database (30 days kept) and the
   uploaded files (copied, never deleted there).
7. **No email.** The admin's "Forgotten password?" is switched off; a
   password is reset on the server (`manage.py changepassword`).
8. **No firewall** for now (answer 51: skipped). Only ports 80, 443 and SSH
   are open, as long as the development setup is never run on the server.
9. **Instructions** for production are in `docs/production.md`; the README
   stays for development. `.env.production.example` is the production
   `.env`'s template, without secrets.

## 5. Left out on purpose

Do not add these without asking:

- Government replies to a fact sheet. The owner will not contact the government.
- A log of statements that were checked and found accurate.
- A review workflow before publishing.
- A shared outlets list. A source's `publisher` is plain text.
- The venue of a statement.
- Version history on sources, speakers and topics.
- Caddy, or any proxy, in the development setup.
- Sample data (decided 1 December 2026): there is no sample-data step.
- Analytics beyond its first level: a consent banner, a cookie, a visitor's
  location from the IP address, returning visitors and their paths through
  the site (section 4b).

## 6. Parked and undecided

- **Page addresses** were decided on 29 November 2026 (section 4a).
- **The bilingual page's layout** follows the owner's mock-up v4 (29 November
  2026).
- **The site's name** was decided on 29 November 2026: നുണയുഗം (Nunayugam).
- **Hosting** was decided on 1 December 2026: the owner's Hetzner VPS,
  running Docker Compose, with Caddy for HTTPS. The domain is to be bought
  from Cloudflare (nunayugam.com, bought; A and AAAA records), with its
  records set to "DNS only", not proxied. Built in patch 10 (section 4d). Backups go to the owner's personal Google
  Drive; how is asked at the production step. Stored files stay on the
  server's disk. Cloudflare R2 is not used.
- **The share image** of the mock-up's "Link preview" board, and "Download
  the image for this check", are parked (29 November 2026): drawing Malayalam
  correctly in an image on the server needs text-shaping support that has
  not been checked in the Docker image.
- **Malayalam labels** still to be written by the owner: every `None` in
  `website/labels.py`, the Malayalam ordinals except the third, and the six
  month names marked "CHECK".
- **Text still to be written** in the admin: [START MONTH] on the home page,
  [WHO RUNS THIS SITE…] and [LICENCE] on "How we check" (the data's licence
  is CC BY 4.0, decided 1 December 2026), and the "About this site" page,
  including a short paragraph on what the site measures (section 4b).
- **The analytics globe's map of India** stays as it is (decided 1 December
  2026).

## 7. Ask before each step

These came up during design and were not settled. The list is a start, not a
limit: ask about anything else that is unclear.

**4. Sources and saved copies**
- Answered on 15 November 2026. The decisions are in sections 2, 3 and 4
  (rules 8 and 13 to 16).

**5. Fact sheets**
- Answered on 18 and 19 November 2026. The decisions are in sections 1, 2.5, 3 and
  4 (rules 1 to 5 and 16 to 21).

**6. Actions**
- Answered on 19 November 2026. The decisions are in section 2.2 and rules
  1, 3, 4 and 16 to 20. The owner chose to have patch 6 built before patch 5
  was tested.

**9. The Wayback job** (number 7 before the front end and analytics took
numbers 7 and 8)
- Answered between 29 November and 1 December 2026; built in patch 9. The
  decisions are in section 4c. Django's own admin is not added: the
  "Background jobs" screen shows the worker instead.

**10. API and downloads** (decided 1 December 2026; anything else is asked
before building)
- Addresses under `/api/v1/`, 50 entries a page, and the same filters as
  the public lists (rating, topic, speaker, search) plus date ranges.
- The CSV download is separate files for entries, citations, sources and
  corrections, linked by ID, together in one ZIP file.
- Downloads are built when asked for, which keeps them current; rebuilding
  them on the worker can come later if the site grows.
- The data's licence is CC BY 4.0.
- Then add the site's download links: "Download the data" in the footer,
  "Download this list" on the statements list, and the home page's "Take the
  whole list with you" card.

**Decided since the front end's addresses**
- Slugs stay not unique (decided 1 December 2026): the addresses hold the ID.

**11. Production** (number 12 before sample data was dropped)
- Answered on 1 December 2026 and built in patch 10, before the API. The
  decisions are in section 4d.
- Still open: HSTS (asked with patch 10), and a firewall (skipped for now).

## 8. Provisional choices

Made while building patches 1 and 2 without an explicit decision. The owner
has seen them and may change any of them:

- The project was named `fact-tracker` in `pyproject.toml`, as a
  placeholder. It is `nunayugam` since 1 December 2026.
- The development database and user are both called `tracker`.
- The time zone is `Asia/Kolkata`.
- Django's own admin and Wagtail's forms and redirects modules are not installed.
- In development, uploads go to a Docker volume and the site is on port 8000.
- uv is installed in the image with pip, pinned to one version.
- `BilingualName` is an abstract base for the two name fields. The database
  also enforces "at least one name".
- Duplicate speaker or topic names are allowed. Names hold up to 200 characters.
- When both names exist the English one is the label, and lists sort by it.

Made while building patch 4, in the same way:

- The shared choice lists are in `entries/choices.py`, with the helper that
  writes out a partial date ("March 2023", "2023").
- `status`, `job_id` and `error` are in the database but not on the source
  form. The SHA-256 hash is shown on the form and cannot be edited.
- Lengths: title 500 characters, publisher 200, web addresses 2000, the path
  of a stored file 500.
- The Sources list shows title, kind, publisher, publication date and the
  number of saved copies. It filters by kind and language. Search looks at the
  title, the publisher and the original URL, and not at `notes`.
- The form labels the source's type "Kind", as the Speakers form does.
- `social_media_post` sits just before `other` in the list of kinds.
- Removing a saved copy, replacing its file or deleting a source leaves the
  stored file on disk.
- `htm` is not an allowed file type; `html` and `mhtml` are. 1 MB is counted
  as 1024 x 1024 bytes.
- A Wayback link must be on exactly `web.archive.org`, in any letter case.
- An automatic Wayback capture that is pending or failed needs no link.
- The same-URL warning names up to three other sources and counts the rest.
- The setting is named `STORED_FILE_MAX_MB`. The list of allowed file types is
  in `config/settings.py`, not in `.env`.
- The migration was formatted with black, to match the first migration.

Made while building patch 5, in the same way:

- **Publishing also needs the quote's language** (rule 3), so the page can
  tell the original from the translation. The specification listed neither
  "needed" nor "optional" for it. Confirmed by the owner on 19 November
  2026; for actions it was made optional instead.
- The ID letters are one to five capital letters, A to Z. The setting's
  screen is called "Public IDs", sits in the main menu at 160, and is not in
  Wagtail's "Settings" menu. The action letter is added with actions.
- Slugs: at most 100 characters, cut at a whole word; not unique.
- A citation's end time needs a start time and cannot come before it; a page
  number starts at 1. Times are typed in seconds and shown as m:ss or h:mm:ss.
- A correction needs a note in at least one language, which the database also
  enforces. Its date starts as today. Corrections are an ordered list,
  arranged by hand.
- Fact sheet form layout: statement, who and when, statement citations, what
  is true, truth citations, repeat of, topics (tick boxes), slug,
  corrections, retraction (folded), cover (folded). The cover is the last,
  folded section on every form, sources included.
- Fact sheet list: summary with ID, rating, speaker, date, retraction,
  updated, status; filters by rating and speaker; newest added first. Search
  looks at the summaries, the quote and its translation.
- The preview template is plain HTML with a few lines of layout, not a design.
- Cover fields: alt text 500 characters, credit 200, origin link 2000, video
  path 500. A cover video may be set without a cover image. Deleting an image
  from the image library empties the cover image of every item that used it,
  rather than being refused. The image uses Wagtail's own upload rules (by default up to 10 MB;
  avif, gif, jpg, jpeg, png and webp).
- Wagtail's "Copy" action on a fact sheet makes a new draft with no number.
- The rules are enforced in the database or in the models as well as in the
  admin: deleting a published entry or a used topic is refused from any code,
  and `unpublish()` refuses.

Made while building patch 6, in the same way:

- The action's kind is shown on the form but cannot be changed; the model
  refuses any kind but "contradiction".
- Fact sheets and actions must have different ID letters, or C-1 could mean
  either.
- Action form layout: title, kind, type, who acted, date; what was done; why
  it matters; action citations; the fact sheet chooser; the folded stored
  statement with its citations (labelled "Statement citation"); topics,
  slug, corrections, retraction (folded), cover (folded).
- "Both" counts any stored field (the date's precision excepted, as it
  always has a value) and the stored statement's citations. The citations
  are checked in the admin on every save, autosave included.
- A description or "why it matters" holding only an empty paragraph counts
  as missing; one holding only an image or an embed counts as written.
- Titles hold up to 500 characters.
- Action list: title with ID, type, who acted, date, the statement it
  contradicts (the fact sheet's ID, or "Stored statement"), retraction,
  updated, status; filters by type and who acted; newest added first. Search
  looks at the titles and the stored quote. The menu icon is Wagtail's
  "tasks" icon.
- The speaker of a stored statement is protected from deletion like the
  actor, and so is a fact sheet that an action links to.

Made while building patch 7 (the public site), in the same way:

- **Name and address.** The wordmark and citations write the name in
  Malayalam letters (the mock-up's default); the admin's name
  (`WAGTAIL_SITE_NAME`) is "Nunayugam". `pyproject.toml` says `nunayugam`
  since patch 9. The footer and citations show the address the site is
  served at, not a fixed domain.
- **Citations** read: name, “title”, ID, "published" date, "updated" date
  (when there are corrections), then the short address. The title's own full
  stop is dropped; the words stay English for everyone.
- **Forwards** to an entry's exact address are temporary (302), as slugs may
  change again. An address without its last slash is first given one by
  Django (301).
- **What was done, in one line.** The action page's "did" panel and the
  action cards use the first paragraph of the description. There is no
  separate one-line field (the owner kept it that way on 1 December 2026).
- **The home page.** The main pinned card shows the English quote (up to 40
  words), the chart's squares and the verdict. Automatic picks (no pins,
  "recent" lists) leave out withdrawn entries and are labelled "Latest" and
  "Also new". The number of sources counts every source the published
  entries cite; the words after it are editable. "4 sources, all saved"
  becomes "4 sources, 2 saved" when not all have a saved copy.
- **Sources.** Only saved copies with the status "ok" are linked. A stored
  file shows its type and size (1 KB = 1024 bytes), named "saved video file"
  for videos and "saved scan of the page" for newspaper clippings. "Each one
  has a saved copy" is shown only when it is true. The statement's sources
  are numbered from 1 and the record's continue after them. The site adds the
  quotation marks around quotes and excerpts.
- **"Watch it being said"** opens the first video among the statement's
  sources, at the cited time on YouTube; "See the newspaper report" jumps to
  the first news article or clipping on the page.
- **The chart** draws one row up to 8 squares, two rows up to 20, then rows
  of 10. On phones its squares sit under the verdict.
- **Repeats.** "Said 3 times" counts the published sheets of a statement and
  is shown on each of them. English ordinals are written to "tenth", then
  "11th" and so on.
- **Added beside the mock-up:** a "Then the government acted" section on a
  fact sheet that published actions link to; the corrections section always
  shows, with "No corrections so far" when empty; a "Withdrawn" mark on
  cards; a site "not found" page; the search page; the words-vs-actions list
  (laid out like the statements list, with the type of action on the left).
- **"More on …"** under a fact sheet uses its first topic, under an action
  all its topics; up to four cards, newest first. Topic names keep their
  capitals ("More on Health"). "More from Minister A" shows when the speaker
  has other statements.
- **Lists** show 20 rows, and "Show more" 20 more, jumping to the first new
  row. "Newest first" is the order of publication (the IDs). The numbers on
  the rating buttons count the rows each would show with the other filters.
  Search finds entries that hold every word typed, in the summaries, quotes,
  translations, verdicts, speakers' and topics' names; a typed ID finds that
  entry.
- **Malayalam dates** are written "2026 നവംബർ 4". Six month names come from
  the mock-up and six from Django's own Malayalam translation (marked
  "CHECK" in `labels.py`).
- **The language cookie** is `interface_language`, kept for a year.
- **Link previews** use the entry's summary, its verdict (or quote) and its
  cover image when it has one.
- **Layout.** The header folds into a menu below 900 pixels wide; an entry's
  columns stack, and the verdict moves up, below 720.
- **Left out:** the mock-up's "fictional sample" bar, the download links
  (until the API), and the "Take the whole list with you" card.
- **The editable pages** are under Wagtail's own "Pages" menu item, not each
  in the main menu (rule 12 was reworded for this on 1 December 2026). "How we
  check" keeps the mock-up's text, without its sentence about downloads,
  which arrive with the API. The corrections page's introduction and the
  "About this site" placeholder are new text.
- Migration `website/0002` removes Wagtail's own "Welcome" page.

Made while building patch 8 (analytics and the worker), in the same way:

- **"Do all"** was read as: set up the worker and run analytics' own job
  on it. The Wayback job is not built; it is still step 9, with its
  questions (section 7).
- **The site's language.** Each page view records the language the site's
  words were shown in, and the dashboard lists it ("Site shown in"). Simple
  Law stores its own but shows no list; the list was added for Nuna. Simple
  Law's "Languages" list is called "Browser languages" here.
- **Downloads** include stored files (a source's saved copy under
  `/media/`), counted by file name, besides Wagtail's documents.
- **Not counted:** the admin's preview of an entry, which draws the public
  page.
- **The menu item** "Analytics" sits at order 170, after Public IDs.
- **Search terms** are not recorded (Simple Law left this to its blog step).
- **The globe** keeps Simple Law's map: Natural Earth's India point of view,
  simplified. Simple Law's notes record a law on maps of India (the
  Criminal Law (Amendment) Act 1961, section 2(2)) and that whether a map on
  an admin-only page conforms closely enough is the site owner's call. The
  globe draws no city dots.
- **Nothing is rolled up per interface language**: the months-long totals
  are Simple Law's list.
- **Settings.** `Q_WORKERS` (2) and `Q_SYNC` (off) in `.env`. The worker
  stops a task after 60 seconds and retries it after 120, up to 3 times.
- **The schedule** is created by a migration, so every environment has it
  after `migrate`; a time changed later in the database is kept.
- The worker's service builds the same image as `web`, from the same
  `Dockerfile`; Docker's cache makes the second build immediate.
- Django's own admin, where Django-Q2 shows its tasks and schedules, is
  still not installed (decided 1 December 2026: the "Background jobs"
  screen shows the worker instead; section 4c).

Made while building patch 9 (the Wayback job and "Background jobs"), in the
same way:

- **Error codes.** Besides the ones named when asked: a code the Archive
  adds later counts as temporary; "captured too often today" fails at once
  (try again the next day with "Save and make a new Wayback copy"); keys the
  Archive refuses (HTTP 401 or 403) fail at once, with a message naming the
  two settings; a busy Archive (HTTP 429 or 5xx), a network error and an
  answer that is not JSON are temporary.
- **A result that cannot be fetched** (network error) is not an error: the
  next check tries again, until the 10 minutes run out.
- **The screenshot's link** is the address the Archive returns
  (`web.archive.org/screenshot/<page address>`, made https). The Archive's
  document gives no timestamped address for it, so the link may show the
  newest screenshot of that page rather than this capture's (not checked:
  no keys here). The screenshot copy comes last among the copies and shares
  the page copy's job ID and time. If the Archive made none, there is no
  screenshot copy and no error.
- **Automatic copies on the form.** Method, link, file and time are
  read-only; the copy can still be removed or moved. Failed copies stay
  until removed by hand, and the home page panel counts every one.
- **A changed URL** while a copy of the old one is pending: both are
  captured.
- **Copying a source** (Wagtail's "Copy"): a saved automatic copy is
  carried over as an ordinary copy of the same link; a pending or failed one
  is left out, and the new source asks for its own when saved.
- **The action** "Save and make a new Wayback copy" saves the form first,
  is offered on the edit screen only, and explains when nothing could be
  asked for (no original URL, no keys).
- **The filter's "None"** means no Wayback copy of the page at all, so a
  source whose only copy failed is not "None"; "Failed" means any failed
  copy.
- **Runs** last at most 40 seconds; one at a time, through a lock in the
  shared cache that expires after 90 seconds if a run is cut off. The
  "no keys" line is logged once per worker process. Requests name
  themselves "nunayugam-wayback/1".
- **"Background jobs"**: at `/admin/background-jobs/`, the "cogs" icon, menu
  order 180. "Run now" does not move the schedule's next run; "Try again"
  keeps the failure's record. The screen does not refresh by itself.
- **The worker's heartbeat** is Django-Q2's own: it writes its status to the
  shared cache twice a second, so the database gets about two small writes
  a second while the worker runs.
- **The cache** "default" stays Django's per-process memory cache; only the
  worker's status and the Wayback lock use the database cache.
- **The project's name** in `pyproject.toml` became `nunayugam`; `uv.lock`
  was written again with the uv in the image (0.13.8).

Made while building patch 10 (production), in the same way:

- **New dependencies**: gunicorn 27 and WhiteNoise 6.12, each pinned to its
  major version.
- **gunicorn**: 3 processes (`GUNICORN_WORKERS`), 4 threads each, so a long
  upload does not get a process restarted; 2 minutes before a silent process
  is restarted; its control socket off.
- **Settings switches** (`DJANGO_BEHIND_PROXY`, `DJANGO_SECURE_COOKIES`,
  `DJANGO_STATIC_MANIFEST`) are set in `compose.prod.yaml`, not in `.env`,
  so a development `.env` cannot turn them off. The site's address is one
  value in `.env`, `SITE_DOMAIN`, from which the allowed host, the trusted
  origin for forms and the admin's own address are made.
- **HTTPS redirect** is Caddy's (308 from http, 301 from www); Django's own
  `SECURE_SSL_REDIRECT` stays off. **HSTS** is not set: asked.
- **Uploaded files** all get `X-Content-Type-Options: nosniff`. Only HTML
  and MHTML files (any letter case) are forced to download and sandboxed;
  images, PDFs and videos open as usual.
- **Compression** of pages by Caddy (zstd or gzip); HTTP/3 is on.
- **Logs** of every container: five files of 10 MB each.
- **The Compose project** is named `nunayugam`, so production's containers
  and volumes never mix with the development setup's (`nuna`).
- **The backup container** is PostgreSQL 18's image with Debian's rclone
  (1.60.1), and waits for 02:30 itself: no cron entry on the server. Dumps
  are named `nunayugam-<date>_<time>.dump` (pg_dump's custom format), in
  `nunayugam-backups/database/`; files go to `nunayugam-backups/media/`.
  The Google Drive scope suggested is `drive.file`, so rclone sees only
  what it creates. `.env` is not backed up: it holds the secrets.
- **The secrets** (Django's key, the database password) are made on the
  server with `openssl rand`, by the commands in `docs/production.md`.
- **Email**: Django's "dummy" backend, so anything that would send an email
  is dropped in development too, rather than printed.
- **Settings › Sites** in the admin is set by hand to `nunayugam.com`,
  port 443, after the first start (for the admin's "View live" links).

## 9. Useful facts

Checked on 1 December 2026, while preparing production:

- The owner's Hetzner server was created without a public IPv4 address
  (its `100.66.x.x` address is internal, RFC 6598). GitHub (github.com and
  ghcr.io) and web.archive.org have no IPv6 address; Docker Hub, PyPI,
  Debian, Let's Encrypt, Google's APIs and Cloudflare's API do. A Hetzner
  Cloud primary IPv4 costs €0.50 a month before VAT.
- gunicorn 27 makes a control socket in the home folder unless told not to
  (`--no-control-socket`).
- Caddy's `path` matcher ignores letter case: `*.html` matches `Page.HTML`.
- `docker compose run -v <volume>:<path>` cannot replace a service's
  read-only mount at the same path; mount it at another path instead.
- Docker Hub refuses anonymous downloads after a limit ("429 Too Many
  Requests"); `mirror.gcr.io/library/<image>` is Google's copy, which this
  cloud session used once.
- Django's test runner replaces EMAIL_BACKEND while tests run.

Checked on 15 November 2026. Check again before relying on them.

- The `postgres:18` image expects its volume at `/var/lib/postgresql`, not at
  `/var/lib/postgresql/data` as older images did.
- PostgreSQL 19 was about to be released. The owner chose 18.
- Wagtail 7.4 supports Django 5.2 and 6.0. Django-Q2 1.11 needs Django 5.2 or newer.
- Wagtail defers required-field checks when a draft is saved, which fits
  "drafts can be saved without sources".
- The Internet Archive's Save Page Now API needs an account's API keys. A
  capture is requested first and its status is checked later by job ID.
- Cloudflare's proxy rejects uploads over 100 MB on its Free and Pro plans,
  which matters for full video files uploaded through the admin.
- Cloudflare R2 does not charge for downloads.
- The owner runs Claude Code in the browser. A cloud session clones the
  repository from GitHub, so the owner pushes before each new chat. Within
  one chat the patches are progressive: each builds on the previous one.
  A cloud session has Docker and Docker Compose. Its default is to push a
  branch when it stops; rule 2 in `CLAUDE.md` overrides that.
- Patches 1 and 2 were written where Docker could not run and only
  PostgreSQL 16 was available. The owner reported that patch 1 passed.
  Both were run in a cloud session on 15 November 2026, in Docker with
  PostgreSQL 18.7, Django 5.2.19 and Wagtail 7.4.4: every test passed.
- In a cloud session Docker is installed but its daemon is not running, and
  programs inside a container do not trust the session's network certificate,
  so `docker compose build` fails at `pip install uv`. `CLAUDE.md` has the
  start-up steps for both. The daemon also stops whenever the session's worker
  restarts, and then needs its old process-ID files removed before it starts.
- Django cleans the name of an uploaded file: spaces become underscores, and
  every character that is not a letter, a digit, a dot, a hyphen or an
  underscore is dropped. Malayalam vowel signs are dropped too, so
  `ധനകാര്യ വകുപ്പ്.pdf` is stored as `ധനകരയ_വകപപ.pdf`. A second file with the
  same name gets seven random letters added.
- Wagtail's own "Copy" action on a source (in the list's "..." menu) makes a
  new source with its own copies of the link copies. A stored file is not
  carried over: it has to be uploaded again or that copy removed.
- A web address typed without `http://` or `https://` is saved with `https://`.
- Wagtail's autosave saves the draft shortly after each change and reuses one
  version per editing session, rather than adding a version every time.
- A snippet list that names its own columns loses Wagtail's draft/live status
  column; the fact sheet list adds it back by hand.
- Wagtail records which items use which (its "usage" and delete protection)
  once a save is committed to the database. Tests that rely on it have to run
  that step by hand (`captureOnCommitCallbacks(execute=True)`).
- Wagtail's `nested_form_data` test helper turns a list into numbered fields,
  so a list of chosen topics is added to the form data after it.
- A refused deletion inside a test breaks the test's database transaction
  unless it is wrapped in `transaction.atomic()`.
- An `InlinePanel` placed inside a folded `MultiFieldPanel` works in
  Wagtail 7.4: its rows can be added there (checked in a browser on
  19 November 2026).
- Checked on 29 November 2026: topics on an entry (a
  `ParentalManyToManyField`) are written to the database only when the entry
  is saved; `topics.set()` alone keeps them in memory.
- Wagtail's preview shows what was last posted to it: a test (or a browser)
  must post the form before it can view the preview.
- Django's own Malayalam month names use the older spelling with a joiner
  (നവംബര്‍); the mock-up writes the modern letters (നവംബർ).
- The mock-up's fonts are Google Fonts' own pieces. Newsreader's italic only
  goes from weight 400 to 600.
- Checked on 1 December 2026 in the Internet Archive's "Save Page Now 2
  Public API Docs" (updated 22 July 2026): the keys are sent as
  `authorization: LOW <access key>:<secret>`; a job's status can be fetched
  for about an hour; with keys, 7 captures a minute and 30,000 a day; the
  same address at most 5 times a day (an error text in the same document
  says 10); `capture_screenshot=1` adds a `screenshot` field such as
  `http://web.archive.org/screenshot/<address>`, with no timestamp; when
  the address was captured within the last hour (`if_not_archived_within`,
  default 1 hour) the Archive returns that capture instead, in a form the
  document does not show.
- Django-Q2 1.11.1 writes the worker's status to Django's cache every half
  second, with a 3-second expiry. With a cache inside each process, the web
  process cannot see it; a shared cache (the database one) is needed.
  A task queued with `save=False` keeps no record when it succeeds, and
  still keeps one when it fails.
- django-modelcluster: saving a source's form keeps saved copies added to
  the database after the form was opened, but a copy the form shows is saved
  with the form's values, even stale ones, unless its fields are read-only.
- `uv lock` with uv 0.13.8 (the image's) writes lock revision 5; an older uv
  writes revision 3. Run it in the image: `docker compose run --rm web uv
  lock`.
- Checked on 29 November 2026, Django-Q2 1.11.1: a daily schedule's next run
  is the previous `next_run` plus one day. Moving `next_run` by hand
  therefore moves the time of day for good.
- `STATIC_URL` and `MEDIA_URL` are written without a leading slash
  (`static/`, `media/`); Django adds the site's prefix when they are read, so
  code sees `/static/` and `/media/`.
