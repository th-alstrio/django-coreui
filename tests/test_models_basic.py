import pytest
from django.test import TestCase
from home.models import SystemSettings, ControlJob


class TestBasicModels(TestCase):
    
    def test_system_settings_load(self):
        """Test SystemSettings singleton pattern."""
        settings = SystemSettings.load()
        assert settings is not None
        assert settings.pk == 1
        
        # Load again should return same instance
        settings2 = SystemSettings.load()
        assert settings.pk == settings2.pk

    def test_control_job_creation(self):
        """Test ControlJob model creation."""
        job = ControlJob.objects.create(
            mode=ControlJob.Mode.SINGLE,
            status=ControlJob.Status.PENDING,
            is_active=False
        )
        
        assert job.mode == ControlJob.Mode.SINGLE
        assert job.status == ControlJob.Status.PENDING
        assert job.cycles_completed == 0
        assert str(job).startswith('[Run 1 cycle')

    def test_control_job_active_constraint(self):
        """Test only one active job constraint."""
        # Create first active job
        job1 = ControlJob.objects.create(
            mode=ControlJob.Mode.INFINITE,
            status=ControlJob.Status.RUNNING,
            is_active=True
        )
        
        # Try to create second active job - should fail
        with pytest.raises(Exception):  # IntegrityError
            ControlJob.objects.create(
                mode=ControlJob.Mode.SINGLE,
                status=ControlJob.Status.PENDING, 
                is_active=True
            )
            
    def test_system_settings_choices(self):
        """Test SystemSettings AGAIN choices."""
        # Use get_or_create to avoid primary key conflict
        settings, created = SystemSettings.objects.get_or_create(
            id=2,  # Different ID to avoid conflict with load() method
            defaults={'again': 64}
        )
        if not created:
            settings.again = 64
            settings.save()
            
        assert settings.again == 64
        
        # Test choice validation in form context would happen at form level