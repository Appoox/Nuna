"""
Wagtail admin screens for the "entries" app.

Wagtail imports this module by itself at start-up. Each "viewset" below
gives one model its list, add, edit and delete screens, and its own item
in the admin's main menu.

Menu positions (menu_order) used by this project, lowest first:
    110 Fact sheets, 120 Actions, 130 Sources, 140 Speakers, 150 Topics,
    160 Public IDs
Sources has its screens in evidence/wagtail_hooks.py. Wagtail's own "Pages"
item is at 100 and "Images" at 300, so these items sit between the two.

The hooks at the end of the file carry out rule 2 in the admin: published
entries are never unpublished or deleted, and used topics are not deleted.
"""

from django.contrib.admin.utils import quote
from django.shortcuts import redirect
from django.urls import reverse
from wagtail import hooks
from wagtail.admin import messages
from wagtail.admin.ui.tables import LiveStatusTagColumn, UpdatedAtColumn
from wagtail.admin.views import generic
from wagtail.contrib.settings.registry import SettingMenuItem
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import CreateView, EditView, SnippetViewSet, UnpublishView

from .models import Action, Entry, FactSheet, PublicIdSettings, Speaker, Topic
from .protection import has_been_published, topic_use_count


class SpeakerViewSet(SnippetViewSet):
    """Admin screens for speakers."""

    model = Speaker
    icon = "user"
    menu_label = "Speakers"
    menu_name = "speakers"
    menu_order = 140
    # Put the item in the main menu and not under Wagtail's "Snippets" item.
    add_to_admin_menu = True
    # Columns of the list screen.
    list_display = ["name_en", "name_ml", "kind"]
    # Filters offered beside the list.
    list_filter = ["kind"]


class TopicViewSet(SnippetViewSet):
    """Admin screens for topics."""

    model = Topic
    icon = "tag"
    menu_label = "Topics"
    menu_name = "topics"
    menu_order = 150
    # Put the item in the main menu and not under Wagtail's "Snippets" item.
    add_to_admin_menu = True
    # Columns of the list screen.
    list_display = ["name_en", "name_ml"]


# ---------------------------------------------------------------------------
# Fact sheets and actions
# ---------------------------------------------------------------------------


class EntryChecksMixin:
    """
    Run an entry's own checks when it is saved from the admin.

    - On every save, drafts and autosaves included: the entry's
      `saving_errors`, the rules that involve its inline rows (for an
      action: no stored statement's citations next to a linked fact sheet).
    - When the editor presses Publish: also its `publishing_errors`, which
      check that it is complete (rule 3 for fact sheets, rule 4 for actions).
      Saving a draft never runs these: drafts may be saved with anything
      missing. They also run when a publish is scheduled for later, so a
      scheduled entry is complete when it goes live.
    """

    def is_valid(self, form):
        """Run Wagtail's own validation, then the entry's checks."""
        valid = super().is_valid(form)
        if not valid:
            return valid
        # The entry as the form would save it, with its citations and other
        # inline rows in memory. Nothing is written to the database here.
        entry = form.save(commit=False)
        saving_errors = entry.saving_errors()
        publishing_errors = entry.publishing_errors() if self.action == "publish" else {}
        if not (saving_errors or publishing_errors):
            return True
        # A line at the top of the form. Because the form now has a general
        # error, Wagtail's message at the top lists every problem.
        if saving_errors:
            headline = f"This {entry._meta.verbose_name} cannot be saved. Fix the points below."
        else:
            headline = (
                f"This {entry._meta.verbose_name} cannot be published yet. "
                "Fix the points below, or save it as a draft."
            )
        form.add_error(None, headline)
        # A field with both kinds of problem shows the one that stops saving.
        errors = {**publishing_errors, **saving_errors}
        for name, message in errors.items():
            if name in form.fields:
                # Shown next to the field.
                form.add_error(name, message)
            else:
                # About an inline section, such as the citations: shown at
                # the top of the form, and also at the top of that section.
                form.add_error(None, message)
                if name in form.formsets:
                    form.formsets[name].non_form_errors().append(message)
        self.produced_error_code = "validation_error"
        self.produced_error_message = self.get_error_message()
        return False


class FactSheetCreateView(EntryChecksMixin, CreateView):
    """The "add fact sheet" screen, with the entry's checks."""


class FactSheetCopyView(generic.CopyViewMixin, FactSheetCreateView):
    """
    The "copy fact sheet" screen: an add screen that starts from an existing one.

    The copy is a new draft. It gets its own number only when it is published.
    """


class FactSheetEditView(EntryChecksMixin, EditView):
    """The "edit fact sheet" screen, with the entry's checks."""


class NoUnpublishView(UnpublishView):
    """
    Replaces Wagtail's "Unpublish" screen for entries: it refuses (rule 2).

    The button is also removed from the edit screen (see the hook below), so
    this screen is only reached by typing its address.
    """

    def dispatch(self, request, *args, **kwargs):
        """Go back to the edit screen with an explanation, without unpublishing."""
        messages.error(
            request,
            f"A published {self.object._meta.verbose_name} cannot be unpublished. "
            "To withdraw it, retract it: set the retraction date and reason, then publish.",
        )
        return redirect(reverse(self.edit_url_name, args=(quote(self.object.pk),)))


class FactSheetViewSet(SnippetViewSet):
    """Admin screens for fact sheets."""

    model = FactSheet
    icon = "openquote"
    menu_label = "Fact sheets"
    menu_name = "fact-sheets"
    menu_order = 110
    # Put the item in the main menu and not under Wagtail's "Snippets" item.
    add_to_admin_menu = True
    # Columns of the list screen. The first one, the ID with the summary,
    # links to the edit screen. The last two are Wagtail's own: when the
    # sheet was last saved, and whether it is a draft or live.
    list_display = [
        "__str__",
        "rating",
        "speaker",
        "said_on_display",
        "retraction_display",
        UpdatedAtColumn(),
        LiveStatusTagColumn(),
    ]
    # Filters offered beside the list.
    list_filter = ["rating", "speaker"]
    # Wagtail's own screens, extended with the entry's checks, and an
    # unpublish screen that refuses.
    add_view_class = FactSheetCreateView
    copy_view_class = FactSheetCopyView
    edit_view_class = FactSheetEditView
    unpublish_view_class = NoUnpublishView


class ActionCreateView(EntryChecksMixin, CreateView):
    """The "add action" screen, with the entry's checks."""


class ActionCopyView(generic.CopyViewMixin, ActionCreateView):
    """
    The "copy action" screen: an add screen that starts from an existing one.

    The copy is a new draft. It gets its own number only when it is published.
    """


class ActionEditView(EntryChecksMixin, EditView):
    """The "edit action" screen, with the entry's checks."""


class ActionViewSet(SnippetViewSet):
    """Admin screens for actions."""

    model = Action
    icon = "tasks"
    menu_label = "Actions"
    menu_name = "actions"
    menu_order = 120
    # Put the item in the main menu and not under Wagtail's "Snippets" item.
    add_to_admin_menu = True
    # Columns of the list screen, as for fact sheets. "Contradicts" names the
    # linked fact sheet, or says the statement is stored in the action.
    list_display = [
        "__str__",
        "action_type",
        "actor",
        "acted_on_display",
        "contradicts_display",
        "retraction_display",
        UpdatedAtColumn(),
        LiveStatusTagColumn(),
    ]
    # Filters offered beside the list.
    list_filter = ["action_type", "actor"]
    # Wagtail's own screens, extended with the entry's checks, and an
    # unpublish screen that refuses.
    add_view_class = ActionCreateView
    copy_view_class = ActionCopyView
    edit_view_class = ActionEditView
    unpublish_view_class = NoUnpublishView


# Tell Wagtail about the viewsets.
register_snippet(FactSheetViewSet)
register_snippet(ActionViewSet)
register_snippet(SpeakerViewSet)
register_snippet(TopicViewSet)


# ---------------------------------------------------------------------------
# The public ID letters: a setting with its own main-menu item
# ---------------------------------------------------------------------------


@hooks.register("register_admin_menu_item")
def public_ids_menu_item():
    """Put the "Public IDs" setting in the main menu, like every other model."""
    return SettingMenuItem(PublicIdSettings, icon="clipboard-list", name="public-ids", order=160)


@hooks.register("construct_settings_menu")
def hide_public_ids_from_settings_menu(request, menu_items):
    """Remove the same setting from Wagtail's "Settings" menu, so it appears only once."""
    menu_items[:] = [
        item for item in menu_items if not (isinstance(item, SettingMenuItem) and item.model is PublicIdSettings)
    ]


# ---------------------------------------------------------------------------
# Rule 2: never unpublished, never deleted
# ---------------------------------------------------------------------------


@hooks.register("construct_snippet_action_menu")
def remove_unpublish_button(menu_items, request, context):
    """Take the "Unpublish" item out of the save menu of every kind of entry."""
    model = context.get("model")
    if model is not None and issubclass(model, Entry):
        menu_items[:] = [item for item in menu_items if item.name != "action-unpublish"]


@hooks.register("before_delete_snippet")
def refuse_protected_deletions(request, instances):
    """
    Stop the deletion of a published entry, or of a topic that an entry uses.

    Wagtail runs this before deleting one item and before deleting several
    chosen in the list. Returning a page stops the deletion; returning nothing
    lets it go ahead. Speakers and sources need nothing here: Wagtail itself
    refuses to delete them while an entry uses them.
    """
    published = [item for item in instances if isinstance(item, Entry) and has_been_published(item)]
    if published:
        names = ", ".join(f"“{item}”" for item in published)
        messages.error(
            request,
            f"Published entries are never deleted, so nothing was deleted: {names}. "
            "To withdraw an entry, retract it instead.",
        )
        return redirect(reverse(instances[0].snippet_viewset.get_url_name("list")))

    used_topics = [item for item in instances if isinstance(item, Topic) and topic_use_count(item)]
    if used_topics:
        names = ", ".join(f"“{item}”" for item in used_topics)
        messages.error(
            request,
            f"Topics that entries use cannot be deleted, so nothing was deleted: {names}. "
            "Remove the topic from those entries first.",
        )
        return redirect(reverse(instances[0].snippet_viewset.get_url_name("list")))

    return None
