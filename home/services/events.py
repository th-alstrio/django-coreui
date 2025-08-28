from django.utils import timezone
from django.db.models import Count, Q
from home.models import Event

def log_event(level, message, *, code="", controller="", detail=""):
    return Event.objects.create(level=level, code=code, controller=controller,
                                message=message, detail=detail)

def event_counts(since=None):
    qs = Event.objects.all()
    if since:
        qs_since = qs.filter(created_at__gte=since)
    else:
        qs_since = qs.none()

    def count(q, lvl): return q.filter(level=lvl).count()

    return {
        "error_total":   count(qs, Event.Level.ERROR),
        "warning_total": count(qs, Event.Level.WARNING),
        "error_current": count(qs_since, Event.Level.ERROR),
        "warning_current": count(qs_since, Event.Level.WARNING),
    }

def recent_events(limit=200, controller=None):
    qs = Event.objects.all()
    if controller:
        qs = qs.filter(controller=controller)
    return list(qs.order_by("-created_at")[:limit])

