from datetime import datetime
from django.utils.timezone import now, make_aware, is_naive
from django.db import transaction
from home.models import SystemVariables

# --- typed getters/setters -------------------------------------------------

def _get_var(key, default=None):
    try:
        return SystemVariables.objects.get(key=key).value
    except SystemVariables.DoesNotExist:
        return default

def _set_var(key, value):
    obj, _ = SystemVariables.objects.get_or_create(key=key)
    obj.value = value
    obj.save(update_fields=["value", "updated_at"])

def _get_int(key, default=0):
    v = _get_var(key, default)
    try:
        return int(v)
    except Exception:
        return default

def _set_int(key, value):
    _set_var(key, int(value))

def _get_dt(key):
    v = _get_var(key)
    if not v:
        return None
    # v may be ISO string from JSON — parse defensively
    try:
        dt = datetime.fromisoformat(v)
        return make_aware(dt) if is_naive(dt) else dt
    except Exception:
        return None

def _set_dt(key, dt):
    if dt is None:
        _set_var(key, None)
    else:
        _set_var(key, dt.isoformat())

# --- public API you can call from elsewhere (hardware events, tasks, etc.) -

def record_power_on():
    """Call when system goes from OFF -> ON."""
    _set_dt("current_on_start", now())
    _set_int("current_cycle_count", 0)
    _set_int("current_sample_count", 0)

@transaction.atomic
def record_power_off():
    """Call when system goes from ON -> OFF: roll current into totals."""
    stats = get_system_stats()
    _set_int("total_on_time_s", _get_int("total_on_time_s", 0) + stats["current_on_time_s"])
    _set_int("total_cycles",    _get_int("total_cycles", 0)    + stats["current_cycles"])
    _set_int("total_samples",   _get_int("total_samples", 0)   + stats["current_samples"])
    # reset current-on markers
    _set_dt("current_on_start", None)
    _set_int("current_cycle_count", 0)
    _set_int("current_sample_count", 0)

def inc_cycle(n=1):
    _set_int("current_cycle_count", _get_int("current_cycle_count", 0) + int(n))

def inc_sample(n=1):
    _set_int("current_sample_count", _get_int("current_sample_count", 0) + int(n))

def inc_error(n=1):
    _set_int("error_count", _get_int("error_count", 0) + int(n))

def inc_warning(n=1):
    _set_int("warning_count", _get_int("warning_count", 0) + int(n))

# --- the computed snapshot shown on the Settings page ----------------------

def get_system_stats():
    start = _get_dt("current_on_start")
    cur_on_s = 0
    if start:
        cur_on_s = int((now() - start).total_seconds())

    current_cycles  = _get_int("current_cycle_count", 0)
    current_samples = _get_int("current_sample_count", 0)

    total_on_s   = _get_int("total_on_time_s", 0) + cur_on_s
    total_cycles = _get_int("total_cycles", 0)    + current_cycles
    total_samples= _get_int("total_samples", 0)   + current_samples

    return {
        "current_on_time_s": cur_on_s,
        "current_cycles": current_cycles,
        "current_samples": current_samples,
        "total_on_time_s": total_on_s,
        "total_cycles": total_cycles,
        "total_samples": total_samples,
        "error_count": _get_int("error_count", 0),
        "warning_count": _get_int("warning_count", 0),
    }