import factory
import uuid
from django.utils import timezone
from faker import Faker
from home.models import (
    SystemSettings, ControlJob, ControllerCommand, ModuleCommand,
    StatusModule, Event, TemperatureReading, Measurement, SystemVariables
)


fake = Faker()


class SystemSettingsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SystemSettings

    cycle_count = 10
    num_levels = 3
    cycle_duration_s = 300.0
    temp_low = 25.0
    temp_high = 85.0
    astep = 100
    atime = 256
    again = 16


class ControlJobFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ControlJob

    mode = ControlJob.Mode.FIXED
    status = ControlJob.Status.PENDING
    is_active = False
    cycles_target = 5
    cycles_completed = 0
    created_at = factory.LazyFunction(timezone.now)
    note = factory.Faker('sentence', nb_words=4)


class ControllerCommandFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ControllerCommand

    job = factory.SubFactory(ControlJobFactory)
    command = ControllerCommand.Command.PAUSE
    payload = factory.Dict({})
    created_at = factory.LazyFunction(timezone.now)


class ModuleCommandFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ModuleCommand

    group = ModuleCommand.Group.H
    target = "E1F"
    action = "open"
    status = ModuleCommand.Status.PENDING
    created_at = factory.LazyFunction(timezone.now)
    ack_token = factory.LazyFunction(uuid.uuid4)


class StatusModuleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StatusModule

    module_id = factory.Sequence(lambda n: n + 1)
    module_type = "HC"
    module_position = factory.LazyAttribute(lambda obj: f"E{obj.module_id}F")
    module_stage = "heating"
    timestamp = factory.LazyFunction(timezone.now)
    status = 1  # Information
    error_message = ""
    last_error = ""


class EventFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Event

    level = Event.Level.WARNING
    code = "TEST_CODE"
    message = factory.Faker('sentence', nb_words=6)
    detail = factory.Faker('text', max_nb_chars=200)
    controller = "HC E1F"
    created_at = factory.LazyFunction(timezone.now)


class TemperatureReadingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TemperatureReading

    timestamp = factory.LazyFunction(timezone.now)
    module_id = factory.Sequence(lambda n: n + 1)
    cycle_number = factory.Sequence(lambda n: n + 1)
    temp_data = factory.Dict({
        "Position1": [25.0, 26.1],
        "Position2": [24.8, 25.9],
        "Position3": [25.2, 26.3],
    })


class MeasurementFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Measurement

    timestamp = factory.LazyFunction(timezone.now)
    module_id = factory.Sequence(lambda n: n + 1)
    cycle_number = factory.Sequence(lambda n: n + 1)
    sensor_data = factory.Dict({
        "Position1": [1024, 1056],
        "Position2": [998, 1023],
        "Position3": [1045, 1078],
    })


class SystemVariablesFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SystemVariables

    key = factory.Sequence(lambda n: f"test_key_{n}")
    value = factory.Dict({"test": True, "number": 42})
    updated_at = factory.LazyFunction(timezone.now)
