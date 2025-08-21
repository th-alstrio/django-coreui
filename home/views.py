from django.shortcuts import render
from django.http import HttpResponse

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