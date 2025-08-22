from django.shortcuts import render
from django.http import HttpResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.http import JsonResponse, Http404
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404

from .models import SystemSettings
from core.forms import SettingsForm

# Create your views here.

def index(request):
    # Page from the theme 
    return render(request, 'home/index.html')

def status(request):
    return render(request, 'status.html')

def control(request):
    return render(request, 'control.html')

def settings(request):
    return render(request, 'settings.html')

@login_required
def settings_view(request):
    obj, _ = SystemSettings.objects.get_or_create(pk=1)
    if request.method == "POST":
        form = SettingsForm(request.POST, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, "Settings saved.")
            return redirect("settings")  # your URL name for /settings/
    else:
        form = SettingsForm(instance=obj)

    return render(request, "settings.html", {"form": form})
