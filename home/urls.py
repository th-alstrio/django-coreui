from django.urls import path

from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('status/', views.status, name='status'),
    path('control/', views.control, name='control'),
    path("settings/", views.settings_view, name="settings"),
]
