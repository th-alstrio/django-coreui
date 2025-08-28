from django.db import models
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.utils import timezone
from django.db.models import JSONField
from django.db.models import Q
import uuid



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
        verbose_name = "System settings"
        verbose_name_plural = "System settings"

    def __str__(self):
        return "System Settings"

    @classmethod
    def load(cls):
        # simple singleton
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj



class SystemVariables(models.Model):
    key = models.CharField(max_length=64, unique=True)
    # Use JSON so we can store ints, strings, datetimes (as ISO strings), etc.
    value = models.JSONField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "System variable"
        verbose_name_plural = "System variables"

    def __str__(self):
        return f"{self.key}={self.value}"
    
class ControlJob(models.Model):
    class Mode(models.TextChoices):
        SINGLE = "SINGLE", "Run 1 cycle"
        INFINITE = "INFINITE", "Run indefinitely"
        FIXED = "FIXED", "Run N cycles"
        BY_SAMPLES = "BY_SAMPLES", "Run by samples"

    class Status(models.TextChoices):
        PENDING   = "PENDING", "Pending"
        RUNNING   = "RUNNING", "Running"
        PAUSED    = "PAUSED", "Paused"
        STOPPING  = "STOPPING", "Stopping"
        STOPPED   = "STOPPED", "Stopped"
        COMPLETED = "COMPLETED", "Completed"
        FAILED    = "FAILED", "Failed"

    # What to do
    mode = models.CharField(max_length=16, choices=Mode.choices)

    # Lifecycle
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    is_active = models.BooleanField(default=False)  # <= used to enforce single active job

    # Targets / progress
    cycles_target = models.PositiveIntegerField(null=True, blank=True)
    samples_target = models.PositiveIntegerField(null=True, blank=True)
    cycles_completed = models.PositiveIntegerField(default=0)

    # Audit
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            # At most one row with is_active=True (Postgres partial unique)
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="only_one_active_control_job",
            ),
        ]

    def __str__(self):
        tgt = self.cycles_target if self.mode == self.Mode.FIXED else "-"
        return f"[{self.get_mode_display()} #{self.pk}] {self.status} (target={tgt})"


class ControllerCommand(models.Model):
    class Command(models.TextChoices):
        PAUSE  = "PAUSE", "Pause"
        RESUME = "RESUME", "Resume"
        STOP   = "STOP", "Stop"

    job = models.ForeignKey(ControlJob, on_delete=models.CASCADE, related_name="commands", null=True, blank=True)
    command = models.CharField(max_length=12, choices=Command.choices)
    payload = models.JSONField(default=dict, blank=True)  # optional extra info
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        j = f"job={self.job_id}" if self.job_id else "job=-"
        return f"{self.command} ({j})"
    
class ModuleCommand(models.Model):
    class Group(models.TextChoices):
        H = "H", "Horizontal"
        V = "V", "Vertical"

    class Status(models.TextChoices):
        PENDING  = "PENDING", "Pending"
        ACKED    = "ACKED",   "Acknowledged"
        DONE     = "DONE",    "Done"
        FAILED   = "FAILED",  "Failed"

    group   = models.CharField(max_length=1, choices=Group.choices)
    target  = models.CharField(max_length=8)     # e.g. E1F or "1"
    action  = models.CharField(max_length=50)    # e.g. "open"
    status  = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    ack_token  = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Optionally: payload/params later
    # payload = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"{self.get_group_display()} {self.target} -> {self.action} [{self.status}]"
    
class Event(models.Model):
    class Level(models.TextChoices):
        WARNING = "WARNING", "Warning"
        ERROR   = "ERROR",   "Error"

    level          = models.CharField(max_length=7, choices=Level.choices, db_index=True)
    code           = models.CharField(max_length=32, blank=True, db_index=True)   # e.g. HC_OVERTEMP
    message        = models.CharField(max_length=200)                              # short text
    detail         = models.TextField(blank=True)                                  # optional
    controller     = models.CharField(max_length=16, blank=True, db_index=True)   # e.g. "HC E2F3"
    created_at     = models.DateTimeField(default=timezone.now, db_index=True)

    def __str__(self):
        return f"[{self.level}] {self.code or '-'} — {self.message[:40]}"