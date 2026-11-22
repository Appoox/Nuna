"""
What may not be deleted (rule 2 of the specification, and the owner's decisions).

- A published entry is never deleted. Only a draft that was never published
  can be deleted. A published entry is retracted instead.
- A topic that any entry uses cannot be deleted. (Speakers and sources are
  protected by their links themselves, which use on_delete=PROTECT. Topics
  are a many-to-many link, which has no such option.)

The admin refuses these with a message (see entries/wagtail_hooks.py). The
signal handlers below refuse them for any other code too, such as the shell.
"""

from django.apps import apps
from django.db.models import ProtectedError
from django.db.models.signals import pre_delete


def entry_models():
    """Every concrete kind of entry: fact sheets now, actions later."""
    from .models import Entry

    return [model for model in apps.get_app_config("entries").get_models() if issubclass(model, Entry)]


def has_been_published(entry):
    """
    True for an entry that is live or has ever been published.

    An entry that went live has a public number and a first publication
    time. Either is enough, so the check holds even if one were missing.
    """
    return entry.live or entry.public_id is not None or entry.first_published_at is not None


def topic_use_count(topic):
    """How many entries, of every kind, are tagged with the topic."""
    return sum(model.objects.filter(topics=topic).count() for model in entry_models())


def refuse_deleting_a_published_entry(sender, instance, **kwargs):
    """Signal handler: stop the deletion of an entry that has been published."""
    if has_been_published(instance):
        raise ProtectedError(
            f"“{instance}” has been published, so it cannot be deleted. Retract it instead.",
            {instance},
        )


def refuse_deleting_a_used_topic(sender, instance, **kwargs):
    """Signal handler: stop the deletion of a topic that an entry uses."""
    if topic_use_count(instance):
        raise ProtectedError(
            f"The topic “{instance}” is used by an entry, so it cannot be deleted.",
            {instance},
        )


def connect_signal_handlers():
    """
    Attach the handlers. Called once, when the app is ready (see apps.py).

    pre_delete runs for every row a deletion removes, also when a whole list
    is deleted at once, so a refusal stops the deletion before anything is
    removed.
    """
    from .models import Topic

    for model in entry_models():
        pre_delete.connect(refuse_deleting_a_published_entry, sender=model, dispatch_uid=f"protect-{model.__name__}")
    pre_delete.connect(refuse_deleting_a_used_topic, sender=Topic, dispatch_uid="protect-Topic")
