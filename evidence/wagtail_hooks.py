"""
Wagtail admin screens for the "evidence" app.

Wagtail imports this module by itself at start-up. The viewset below gives
sources their list, add, edit and delete screens, and their own item in the
admin's main menu. Saved copies have no screens of their own: they are
edited inside the form of their source.

Menu positions (menu_order) are listed in entries/wagtail_hooks.py.
Sources are at 130.

The Wayback job (docs/spec.md, rule 8) adds three things here: the action
"Save and make a new Wayback copy" on a source's edit screen, a "Wayback
copy" filter on the list, and a panel on the admin's home page when saved
copies have failed.
"""

import django_filters
from django.contrib.admin.utils import quote
from django.db.models import Exists, OuterRef
from django.urls import reverse
from wagtail import hooks
from wagtail.admin import messages
from wagtail.admin.filters import WagtailFilterSet
from wagtail.admin.ui.components import Component
from wagtail.admin.views import generic
from wagtail.snippets.action_menu import ActionMenuItem
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import CreateView, EditView, SnippetViewSet

from . import wayback
from .models import Capture, Source

# The name the "Save and make a new Wayback copy" button posts with the form.
NEW_WAYBACK_COPY_ACTION = "action-wayback"

# The warning names at most this many other sources, and counts the rest.
SAME_URL_WARNING_LIMIT = 3


class SameUrlWarningMixin:
    """
    After a source is saved, warn if other sources have the same original URL.

    Two sources may share a URL, so nothing is refused: the source is saved
    first and the warning appears on the next screen, with a button to open
    each of the other sources.
    """

    def save_action(self):
        """Let Wagtail finish the save and build its answer, then add the warning."""
        response = super().save_action()
        # self.object is the source that was just saved.
        others = self.object.sources_with_same_url()
        total = others.count()
        if total:
            shown = list(others[:SAME_URL_WARNING_LIMIT])
            titles = ", ".join(f"“{other}”" for other in shown)
            if total > len(shown):
                titles += f" and {total - len(shown)} more"
            if total == 1:
                text = f"Another source has the same original URL: {titles}."
            else:
                text = f"{total} other sources have the same original URL: {titles}."
            messages.warning(
                self.request,
                text,
                # One button per named source, leading to its edit screen.
                buttons=[
                    messages.button(reverse(self.edit_url_name, args=(quote(other.pk),)), f"Open “{other}”")
                    for other in shown
                ],
            )
        return response


class SourceCreateView(SameUrlWarningMixin, CreateView):
    """The "add source" screen, with the same-URL warning."""


class SourceCopyView(generic.CopyViewMixin, SourceCreateView):
    """
    The "copy source" screen: an add screen that starts from an existing source.

    An automatic Wayback copy is the Wayback job's record for the original
    source, so it is not carried over as one. A saved one becomes an
    ordinary copy of the same link, which the editor may change; a pending
    or failed one is left out, as the new source asks for its own copy when
    it is saved. (Carried over as it was, it would show read-only fields
    that the browser does not send, and the new source could not be saved.)
    """

    def get_initial_form_instance(self):
        """The source to start from, with its automatic copies turned into ordinary ones or left out."""
        source = super().get_initial_form_instance()
        kept = []
        for capture in source.captures.all():
            if capture.is_automatic:
                if capture.status != Capture.Status.OK:
                    continue
                # Only in memory: the original copy is not changed.
                capture.requested_url = ""
            kept.append(capture)
        # Assigning a list to a modelcluster relation changes it in memory
        # only; nothing is saved here.
        source.captures = kept
        return source


class NewWaybackCopyMixin:
    """
    "Save and make a new Wayback copy": save the source as usual, then add a
    pending Wayback copy of its original URL, even if it has one already,
    for a page that has changed since it was captured (decided 1 December
    2026). The worker sends it within seconds.
    """

    def save_action(self):
        """Let Wagtail save, then queue the copy if this button was pressed."""
        response = super().save_action()
        if NEW_WAYBACK_COPY_ACTION in self.request.POST:
            if not self.object.original_url:
                messages.error(self.request, "No Wayback copy was asked for: this source has no original URL.")
            elif not wayback.keys_configured():
                messages.error(
                    self.request,
                    "No Wayback copy was asked for: the Internet Archive's keys are not set "
                    "(WAYBACK_ACCESS_KEY and WAYBACK_SECRET_KEY in .env).",
                )
            else:
                wayback.queue(self.object)
                messages.success(self.request, "A new Wayback copy was asked for. It appears among the saved copies.")
        return response


class SourceEditView(NewWaybackCopyMixin, SameUrlWarningMixin, EditView):
    """The "edit source" screen, with the same-URL warning and the new-Wayback-copy action."""


class NewWaybackCopyMenuItem(ActionMenuItem):
    """The button, in the menu beside "Save" on a source's edit screen."""

    name = NEW_WAYBACK_COPY_ACTION
    label = "Save and make a new Wayback copy"
    icon_name = "history"
    # After Wagtail's own items.
    order = 200

    def is_shown(self, context):
        """On the edit screen of a source only (a new source is captured when first saved)."""
        return context.get("view") == "edit" and super().is_shown(context)


@hooks.register("register_snippet_action_menu_item")
def register_new_wayback_copy_menu_item(model):
    """Offer the button for sources, and for no other snippet."""
    if model is Source:
        return NewWaybackCopyMenuItem()
    return None


class SourceFilterSet(WagtailFilterSet):
    """The filters beside the list: kind, language, and where the Wayback copy stands."""

    WAYBACK_STATES = [
        ("saved", "Saved"),
        ("pending", "Pending"),
        ("failed", "Failed"),
        ("none", "None"),
    ]

    wayback = django_filters.ChoiceFilter(
        label="Wayback copy", choices=WAYBACK_STATES, method="filter_wayback", empty_label="Any"
    )

    class Meta:
        model = Source
        fields = ["kind", "language"]

    def filter_wayback(self, queryset, name, value):
        """
        Saved: has a saved Wayback copy of its page. Pending: has a Wayback
        copy or screenshot still waiting. Failed: has a copy that failed.
        None: has no Wayback copy of its page at all.
        """
        captures = Capture.objects.filter(source=OuterRef("pk"))
        if value == "saved":
            return queryset.filter(Exists(captures.filter(method=Capture.Method.WAYBACK, status=Capture.Status.OK)))
        if value == "pending":
            return queryset.filter(
                Exists(captures.filter(method__in=Capture.WAYBACK_METHODS, status=Capture.Status.PENDING))
            )
        if value == "failed":
            return queryset.filter(Exists(captures.filter(status=Capture.Status.FAILED)))
        if value == "none":
            return queryset.exclude(Exists(captures.filter(method=Capture.Method.WAYBACK)))
        return queryset


class SourceViewSet(SnippetViewSet):
    """Admin screens for sources."""

    model = Source
    icon = "doc-full"
    menu_label = "Sources"
    menu_name = "sources"
    menu_order = 130
    # Put the item in the main menu and not under Wagtail's "Snippets" item.
    add_to_admin_menu = True
    # Columns of the list screen. The last two are methods of Source.
    list_display = ["title", "kind", "publisher", "published_display", "copy_count"]
    # Filters offered beside the list: kind, language and the Wayback copy.
    filterset_class = SourceFilterSet
    # Wagtail's own screens, extended with the same-URL warning.
    add_view_class = SourceCreateView
    copy_view_class = SourceCopyView
    edit_view_class = SourceEditView


# Tell Wagtail about the viewset.
register_snippet(SourceViewSet)


class FailedCopiesPanel(Component):
    """On the admin's home page: how many saved copies failed, with a link to their sources."""

    name = "failed_copies"
    template_name = "evidence/admin/failed_copies_panel.html"
    # After Wagtail's site summary (100) and before the analytics panel (150).
    order = 110

    def __init__(self, count):
        """Remember the count worked out by the hook below."""
        self.count = count

    def get_context_data(self, parent_context):
        """The count, and the Sources list filtered to failures."""
        context = super().get_context_data(parent_context)
        context["count"] = self.count
        context["url"] = reverse("wagtailsnippets_evidence_source:list") + "?wayback=failed"
        return context


@hooks.register("construct_homepage_panels")
def add_failed_copies_panel(request, panels):
    """
    Add the panel when at least one saved copy has failed (decided 1 December
    2026), for those who may change sources. A failed copy stays until it is
    removed from its source's form, so the panel stays until then too.
    """
    if not request.user.has_perm("evidence.change_source"):
        return
    count = Capture.objects.filter(status=Capture.Status.FAILED).count()
    if count:
        panels.append(FailedCopiesPanel(count))
