from django.contrib import admin
from .models import (
    Measurement,
    TemperatureReading,
    StatusModule,
    SystemSettings,
    ControlJob, 
    ControllerCommand
)

@admin.register(Measurement)
class MeasurementAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'module_id', 'cycle_number')
    list_filter = ('module_id', 'cycle_number')
    search_fields = ('module_id',)

@admin.register(TemperatureReading)
class TemperatureReadingAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'module_id', 'cycle_number')
    list_filter = ('module_id', 'cycle_number')
    search_fields = ('module_id',)

@admin.register(StatusModule)
class StatusModuleAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'module_id', 'status', 'module_stage')
    list_filter = ('status', 'module_id', 'module_stage')
    search_fields = ('module_id', 'error_message')

@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "cycle_count", "num_levels",
        "cycle_duration_s", "temp_low", "temp_high",
        "astep", "atime", "again",
    )

@admin.register(ControlJob)
class ControlJobAdmin(admin.ModelAdmin):
    list_display = ("id", "mode", "status", "is_active", "cycles_target", "cycles_completed", "created_by", "created_at")
    list_filter  = ("mode", "status", "is_active", "created_at")
    search_fields = ("id", "note")

@admin.register(ControllerCommand)
class ControllerCommandAdmin(admin.ModelAdmin):
    list_display = ("id", "command", "job", "created_at", "processed_at")
    list_filter = ("command", "processed_at")
    search_fields = ("id",)

# @admin.register(SystemVariables)
# class SystemVariablesAdmin(admin.ModelAdmin):
#     list_display = ('cycles_overall', 'cycles_this_power_cycle', 'on_time', 'error_count', 'warning_count', 'debug_time')

