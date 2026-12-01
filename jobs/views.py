"""
The "Background jobs" screen and its two buttons (docs/spec.md, section 4c).

For superusers only (decided 1 December 2026): anyone else is refused, and
the menu item is hidden from them (jobs/wagtail_hooks.py). The buttons are
forms that POST, with Django's CSRF check, and then come back to the screen
with a message.
"""

from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.http import require_POST
from django_q.models import Failure, Schedule
from wagtail.admin import messages

from . import status


def _require_superuser(request):
    """Refuse anyone who is not a superuser."""
    if not request.user.is_superuser:
        raise PermissionDenied


def background_jobs(request):
    """The screen: the worker, its schedules, the waiting tasks and the finished ones."""
    _require_superuser(request)
    waiting_count, waiting = status.waiting()
    return TemplateResponse(
        request,
        "jobs/background_jobs.html",
        {
            "workers": status.worker_status(),
            "schedules": status.schedules(),
            "waiting_count": waiting_count,
            "waiting": waiting,
            "tasks": status.recent_tasks(),
            "recent_limit": status.RECENT_LIMIT,
        },
    )


@require_POST
def run_schedule(request, pk):
    """The "Run now" button on a schedule: hand its job to the worker at once."""
    _require_superuser(request)
    schedule = get_object_or_404(Schedule, pk=pk)
    status.run_now(schedule)
    messages.success(request, f"“{schedule.name or schedule.func}” was handed to the worker and runs in a moment.")
    return redirect("jobs_background_jobs")


@require_POST
def retry_task(request, task_id):
    """The "Try again" button on a failed task: hand the same job to the worker again."""
    _require_superuser(request)
    task = get_object_or_404(Failure, id=task_id)
    status.try_again(task)
    messages.success(request, f"“{task.name}” was handed to the worker again. Its new result will appear below.")
    return redirect("jobs_background_jobs")
