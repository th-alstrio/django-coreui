from django.urls import path

from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('status/', views.status, name='status'),
    path('control/', views.control, name='control'),
    path("settings/", views.settings_view, name="settings"),
    path("control/", views.control_panel, name="control"),
    path("control/start/", views.start_job, name="control_start"),
    path("control/pause/", views.pause_job, name="control_pause"),
    path("control/resume/", views.resume_job, name="control_resume"),
    path("control/stop/", views.stop_job, name="control_stop"),
    path("control/module-action/", views.module_action, name="module_action"),
    path("control/module-action-status/", views.module_action_status, name="module_action_status"),
]
