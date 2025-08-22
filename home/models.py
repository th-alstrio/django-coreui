from django.db import models
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.utils import timezone
from django.db.models import JSONField



class Measurement(models.Model):
    timestamp = models.DateTimeField(default=timezone.now)
    module_id = models.IntegerField()
    cycle_number = models.IntegerField()
    sensor_data = JSONField()  # e.g. {"Position1": [x1, x2], "Position2": [x1, x2]}

    def __str__(self):
        return f"Measurement M{self.module_id} C{self.cycle_number}"

    class Meta:
        unique_together = ("module_id", "cycle_number")


class TemperatureReading(models.Model):
    timestamp = models.DateTimeField(default=timezone.now)
    module_id = models.IntegerField()
    cycle_number = models.IntegerField()
    temp_data = JSONField()  # e.g. {"Position1": [x1, x2], "Position2": [x1, x2]}

    def __str__(self):
        return f"Temperature M{self.module_id} C{self.cycle_number}"

    class Meta:
        unique_together = ("module_id", "cycle_number")


class StatusModule(models.Model):
    STATUS_CHOICES = [
        (1, 'Information'),
        (2, 'Warning'),
        (3, 'Error'),
    ]

    module_id = models.IntegerField()
    module_type = models.CharField(max_length=50)
    module_position = models.CharField(max_length=50)
    module_stage = models.CharField(max_length=50)
    timestamp = models.DateTimeField(default=timezone.now)
    status = models.IntegerField(choices=STATUS_CHOICES)
    error_message = models.TextField(blank=True, null=True)
    last_error = models.TextField(blank=True, null=True)
    last_reset = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Status M{self.module_id} - {self.get_status_display()}"


class SystemSettings(models.Model):
    # General configuration
    cycle_count = models.PositiveIntegerField(default=1)
    num_levels = models.PositiveIntegerField(default=1)

    # Cycle configuration
    cycle_duration_s = models.FloatField(default=0)  # seconds
    temp_low = models.FloatField(default=0)
    temp_high = models.FloatField(default=0)
    astep = models.PositiveIntegerField(default=1)
    atime = models.PositiveIntegerField(default=1)

    # AGAIN: 2^n up to x256
    AGAIN_CHOICES = [(v, f"x{v}") for v in (1, 2, 4, 8, 16, 32, 64, 128, 256)]
    again = models.PositiveSmallIntegerField(choices=AGAIN_CHOICES, default=1)

    class Meta:
        verbose_name = "System Settings"

    def __str__(self):
        return "System Settings"

    @classmethod
    def load(cls):
        # simple singleton
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj



class SystemVariables(models.Model):
    cycles_overall = models.BigIntegerField(default=0)
    cycles_this_power_cycle = models.IntegerField(default=0)
    on_time = models.DurationField(default=timezone.timedelta)
    error_count = models.IntegerField(default=0)
    warning_count = models.IntegerField(default=0)
    debug_time = models.DurationField(default=timezone.timedelta)

    def __str__(self):
        return "System Variables"