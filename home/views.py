from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, Http404
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.utils import timezone

from statistics import fmean

from .models import SystemSettings
from home.services.events import event_counts
from core.forms import SettingsForm
from home.services.system_stats import get_system_stats
from core.forms import StartJobForm
from .models import ControlJob, ControllerCommand, ModuleCommand
from .actions import MODULE_ACTIONS, HORIZONTALS, VERTICALS
from home.models import Event, SystemSettings
from home.services.events import recent_events

# Create your views here.

TEMP_DELTA_MAX = 2.0  # °C – manual range for “OK vs red” (tweak in code)

def _pairs(small_list, large_list):
    # 9 pairs for the O-side (small, large)
    return [{"small": s, "large": l} for s, l in zip(small_list, large_list)]

def index(request):
    # Page from the theme 
    return render(request, 'home/index.html')

def _controller_names(num_levels: int):
    names = []
    # movement controllers (one more than levels): E1..E(n+1)
    for i in range(1, num_levels + 2):
        names.append(f"MC E{i}")
    # heater controllers: per level E#O1..3 and E#F1..3
    for lvl in range(1, num_levels + 1):
        for side in ("O", "F"):
            for idx in (1,2,3):
                names.append(f"HC E{lvl}{side}{idx}")
    return names

@login_required
def status(request):
    settings = SystemSettings.objects.first()
    num_levels = settings.num_levels if settings else 0
    names = _controller_names(num_levels)

    # last event (if any) per controller -> compute status
    latest = {n: Event.objects.filter(controller=n).order_by("-created_at").first()
              for n in names}

    def status_of(ev: Event|None):
        if not ev: return ("READY", "Ready")
        if ev.level == Event.Level.ERROR:   return ("ERROR", ev.message)
        if ev.level == Event.Level.WARNING: return ("WARNING", ev.message)
        return ("READY", "Ready")

    controllers = []
    for n in names:
        ev = latest[n]
        state, text = status_of(ev)
        controllers.append({
            "name": n,
            "state": state,            # READY / WARNING / ERROR
            "text": text,              # short message
            "when": getattr(ev, "created_at", None),
        })

    # CAN “terminal” — show recent CAN-tagged events
    can_msgs = recent_events(limit=200, controller="CAN")

    # temperature data placeholder (to be fed by your new module later)
    temps = {
        "E1F": [0.1]*36,                     # 36 small units
        "E2F": [0.2]*36,
        "E1O_pairs": _pairs([0.1]*9, [0.3]*9),  # 9 small + 9 large
        "E2O_pairs": _pairs([0.2]*9, [0.2]*9),
    }

    means = {
        "E1F": (fmean(abs(x) for x in temps["E1F"]) if temps["E1F"] else 0.0),
        "E2F": (fmean(abs(x) for x in temps["E2F"]) if temps["E2F"] else 0.0),
        # mean across both small & large for O-sides
        "E1O": fmean([abs(p["small"]) for p in temps["E1O_pairs"]] +
                    [abs(p["large"]) for p in temps["E1O_pairs"]]),
        "E2O": fmean([abs(p["small"]) for p in temps["E2O_pairs"]] +
                    [abs(p["large"]) for p in temps["E2O_pairs"]]),
    }

    ctx = {
        "controllers": controllers,
        "can_msgs": can_msgs,
        "temps": temps,
        "num_levels": num_levels,
        "temp_means": means,
        "TEMP_DELTA_MAX": TEMP_DELTA_MAX,
        # CAN messages list of dicts or model objects
        "can_msgs": can_msgs,  # iterable with fields: ts/message/level/source (whatever you have)
        # Optional: latest temperature snapshot (wire real data later)
        # "temps": {"E1F":[...36...], "E1O":[...9 pairs...], "E2F":[...36...], "E2O":[...9 pairs...]}

        # Ranges for template loops
        "r36": range(1, 37),
        "r9": range(1, 10),
    }
    return render(request, "status.html", ctx)

@login_required
def control(request):
    job = ControlJob.objects.filter(is_active=True).order_by("-created_at").first()
    ctx = {
        "job": job,
        "actions": MODULE_ACTIONS,
        "HORIZONTALS": HORIZONTALS,
        "VERTICALS": VERTICALS,
    }
    return render(request, "control.html", ctx)

def settings(request):
    return render(request, 'settings.html')

@login_required
def settings_view(request):
    instance = SystemSettings.objects.first()
    if request.method == "POST":
        form = SettingsForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            return redirect("settings")
    else:
        form = SettingsForm(instance=instance)

    context = {
        "form": form,
        "stats": get_system_stats(),
    }
    return render(request, "settings.html", context)

@login_required
def control_panel(request):
    job = ControlJob.objects.filter(is_active=True).order_by("-created_at").first()
    form = StartJobForm(initial={"mode": ControlJob.Mode.SINGLE})
    return render(request, "home/control.html", {"form": form, "job": job})

@login_required
def start_job(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    form = StartJobForm(request.POST)
    if not form.is_valid():
        job = ControlJob.objects.filter(is_active=True).first()
        return render(request, "home/control.html", {"form": form, "job": job}, status=400)

    try:
        with transaction.atomic():
            # Ensure no active job already exists
            if ControlJob.objects.select_for_update().filter(is_active=True).exists():
                messages.error(request, "A run is already active. Pause/Stop it before starting another.")
                return redirect("control")

            job = ControlJob.objects.create(
                mode=form.cleaned_data["mode"],
                cycles_target=form.cleaned_data.get("cycles_target"),
                samples_target=form.cleaned_data.get("samples_target"),
                status=ControlJob.Status.PENDING,
                is_active=True,
                created_by=request.user,
            )
    except IntegrityError:
        messages.error(request, "Could not start the run (another run became active). Try again.")
        return redirect("control")

    messages.success(request, f"Started: {job.get_mode_display()}")
    return redirect("control")

@login_required
def pause_job(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    job = ControlJob.objects.filter(is_active=True).first()
    if not job:
        messages.info(request, "No active run.")
        return redirect("control")

    ControllerCommand.objects.create(job=job, command=ControllerCommand.Command.PAUSE)
    job.status = ControlJob.Status.PAUSED  # optimistic UI; controller can update later
    job.save(update_fields=["status"])
    messages.success(request, "Pause requested.")
    return redirect("control")

@login_required
def resume_job(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    job = ControlJob.objects.filter(is_active=True).first()
    if not job:
        messages.info(request, "No active run.")
        return redirect("control")

    ControllerCommand.objects.create(job=job, command=ControllerCommand.Command.RESUME)
    job.status = ControlJob.Status.RUNNING
    job.save(update_fields=["status"])
    messages.success(request, "Resume requested.")
    return redirect("control")

@login_required
def stop_job(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    job = ControlJob.objects.filter(is_active=True).first()
    if not job:
        messages.info(request, "No active run.")
        return redirect("control")

    # You can add safety checks here (e.g., machine empty) before allowing stop.
    ControllerCommand.objects.create(job=job, command=ControllerCommand.Command.STOP)
    job.status = ControlJob.Status.STOPPING
    job.save(update_fields=["status"])
    messages.warning(request, "Stop requested. The controller will bring the machine to a safe state.")
    return redirect("control")

# @login_required
# def control_view(request):
#     # ... your existing context construction (job, etc.)
#     ctx = {
#         "job": job,  # you already have this
#         "actions": MODULE_ACTIONS,
#         "HORIZONTALS": HORIZONTALS,
#         "VERTICALS": VERTICALS,
#     }
#     print("ACTIONS:", MODULE_ACTIONS)  # should log both lists
#     return render(request, "control.html", ctx)

@require_POST
@login_required
def module_action(request):
    """Create one-or-many ModuleCommand rows and return their tokens for polling."""
    group = request.POST.get("group")
    action = request.POST.get("action")
    target = request.POST.get("target")  # either a single target like "E1F" or "ALL"

    if group not in ("H", "V") or not action:
        return HttpResponseBadRequest("bad params")

    targets = []
    if group == "H":
        targets = HORIZONTALS if target == "ALL" else [target]
    else:
        targets = VERTICALS if target == "ALL" else [target]

    created = []
    with transaction.atomic():
        for t in targets:
            cmd = ModuleCommand.objects.create(group=group, target=t, action=action)
            created.append({"id": cmd.id, "token": str(cmd.ack_token), "target": t})

    return JsonResponse({"ok": True, "commands": created})

@login_required
def module_action_status(request):
    """Poll by ids or tokens to see if commands finished."""
    ids = request.GET.getlist("ids[]")
    tokens = request.GET.getlist("tokens[]")

    qs = ModuleCommand.objects.all()
    if ids:
        qs = qs.filter(id__in=ids)
    if tokens:
        qs = qs.filter(ack_token__in=tokens)

    data = [
        {
            "id": c.id,
            "token": str(c.ack_token),
            "status": c.status,
            "target": c.target,
        }
        for c in qs
    ]
    return JsonResponse({"ok": True, "commands": data})

@login_required
def settings_view(request):
    instance = SystemSettings.objects.first()
    if request.method == "POST":
        form = SettingsForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            return redirect("settings")
    else:
        form = SettingsForm(instance=instance)

    # if you have a cycle-start timestamp handy, pass it; else None
    since = request.session.get("power_cycle_started_at")  # or from your stats service
    ctx = {
        "form": form,
        "stats": get_system_stats(),
        "event_counts": event_counts(since=since),
    }
    return render(request, "settings.html", ctx)