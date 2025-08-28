from django.utils import timezone
from datetime import timedelta
from home.services.events import event_counts as _event_counts

def event_counts(request):
    # If you already track "power cycle start", use it here.
    # As a fallback we don't pass 'since' (only totals will show).
    since = request.session.get("power_cycle_started_at")
    counts = _event_counts(since=since)
    return {"event_counts": counts}
