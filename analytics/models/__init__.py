"""
Models of the "analytics" app: what the site records about its own use.

The models are split over modules, as in the other apps. Django only looks
in this package, so every model is imported here.
"""

from .records import DailyTotal, Device, Event, EventKind, PageView, Screen, ServerHit

# The names other code may import from `analytics.models`. Device, Screen
# and EventKind are choice lists, not tables.
__all__ = ["DailyTotal", "Device", "Event", "EventKind", "PageView", "Screen", "ServerHit"]
