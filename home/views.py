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

from .models import SystemSettings
from core.forms import SettingsForm
from home.services.system_stats import get_system_stats
from core.forms import StartJobForm
from .models import ControlJob, ControllerCommand, ModuleCommand
from .actions import MODULE_ACTIONS, HORIZONTALS, VERTICALS

# Create your views here.

def index(request):
    # Page from the theme 
    return render(request, 'home/index.html')

def status(request):
    return render(request, 'status.html')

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