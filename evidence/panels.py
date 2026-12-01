"""
Admin form pieces for saved copies (docs/spec.md, rule 8).

An automatic Wayback copy is filled in by the background worker while an
editor may have its source open. Two things keep the editor's next save
from undoing the worker's work:

- CaptureInlinePanel is Wagtail's InlinePanel with one change: on an
  automatic copy, the method, link, file and time are read-only. A
  read-only field is not taken from what the browser sends, so a form
  opened before the worker finished cannot blank the link it found.
- Copies the worker adds (a screenshot) are new rows; the admin keeps rows
  that exist in the database when the form is saved (django-modelcluster
  reads them afresh), so they survive an open form too.

CaptureStatusPanel shows where an automatic copy stands, as one sentence.
"""

from wagtail.admin.forms import WagtailAdminModelForm
from wagtail.admin.panels import InlinePanel, Panel


class LockAutomaticCopyMixin:
    """Make an automatic copy's own fields read-only on its form."""

    # The fields only the Wayback job sets on an automatic copy.
    LOCKED_FIELDS = ("method", "url", "file", "captured_at")

    def __init__(self, *args, **kwargs):
        """Build the form as usual, then lock the fields if the copy is automatic."""
        super().__init__(*args, **kwargs)
        if getattr(self.instance, "is_automatic", False):
            for name in self.LOCKED_FIELDS:
                if name in self.fields:
                    self.fields[name].disabled = True


class CaptureInlinePanel(InlinePanel):
    """The saved copies of a source, with automatic copies locked (see above)."""

    def get_form_options(self):
        """Wagtail's options for the copies' forms, with the locking form class added."""
        options = super().get_form_options()
        formset = options["formsets"][self.relation_name]
        # Wagtail sets its own form class only in some cases; keep it if so.
        base = formset.get("form", WagtailAdminModelForm)
        formset["form"] = type("CaptureForm", (LockAutomaticCopyMixin, base), {})
        return options


class CaptureStatusPanel(Panel):
    """One line on an automatic copy: waiting, being saved, saved, or failed and why."""

    def __init__(self, heading="Automatic copy", **kwargs):
        """A panel with a heading and nothing to edit."""
        super().__init__(heading=heading, **kwargs)

    class BoundPanel(Panel.BoundPanel):
        """The panel as drawn for one copy."""

        template_name = "evidence/panels/capture_status.html"

        def is_shown(self):
            """Only on an automatic copy; a copy added by hand has nothing to report."""
            return self.instance is not None and getattr(self.instance, "is_automatic", False)

        def get_context_data(self, parent_context=None):
            """The sentence, and the status for its styling."""
            context = super().get_context_data(parent_context)
            context["text"] = self.instance.status_text()
            context["status"] = self.instance.status
            return context
