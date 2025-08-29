import pytest
from unittest.mock import Mock, patch
from django.utils import timezone
from tests.factories import ControlJobFactory, ControllerCommandFactory, SystemSettingsFactory
from controller.services.job_runner import JobRunner, JobState
from home.models import ControlJob, ControllerCommand, Event


@pytest.mark.service  
class TestJobRunner:
    
    @pytest.fixture
    def mock_drivers(self):
        return {
            'can_bus': Mock(),
            'uart_chain': Mock(), 
            'clock': Mock()
        }
    
    @pytest.fixture
    def job_runner(self, mock_drivers):
        return JobRunner(**mock_drivers)

    def test_single_mode_execution(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.SINGLE,
            status=ControlJob.Status.PENDING,
            is_active=True,
            cycles_target=None,
            cycles_completed=0
        )
        
        # Mock cycle execution
        with patch.object(job_runner, '_execute_cycle') as mock_cycle:
            mock_cycle.return_value = True  # Successful cycle
            
            result = job_runner.process_active_job()
            
            assert result is True
            job.refresh_from_db()
            assert job.status == ControlJob.Status.COMPLETED
            assert job.cycles_completed == 1
            assert job.finished_at is not None
            mock_cycle.assert_called_once()

    def test_fixed_mode_execution(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.FIXED,
            status=ControlJob.Status.RUNNING,
            is_active=True,
            cycles_target=3,
            cycles_completed=1
        )
        
        with patch.object(job_runner, '_execute_cycle') as mock_cycle:
            mock_cycle.return_value = True
            
            # First call - should continue running
            result = job_runner.process_active_job()
            
            assert result is True
            job.refresh_from_db()
            assert job.status == ControlJob.Status.RUNNING
            assert job.cycles_completed == 2
            
            # Second call - should complete
            result = job_runner.process_active_job()
            
            job.refresh_from_db()
            assert job.status == ControlJob.Status.COMPLETED
            assert job.cycles_completed == 3

    def test_infinite_mode_execution(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.INFINITE,
            status=ControlJob.Status.RUNNING,
            is_active=True,
            cycles_completed=99
        )
        
        with patch.object(job_runner, '_execute_cycle') as mock_cycle:
            mock_cycle.return_value = True
            
            # Should continue indefinitely
            for i in range(5):
                result = job_runner.process_active_job()
                assert result is True
                job.refresh_from_db()
                assert job.status == ControlJob.Status.RUNNING
                assert job.cycles_completed == 100 + i

    def test_by_samples_mode_execution(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.BY_SAMPLES,
            status=ControlJob.Status.RUNNING,
            is_active=True,
            samples_target=1000,
            cycles_completed=2
        )
        
        with patch.object(job_runner, '_execute_cycle') as mock_cycle:
            mock_cycle.return_value = True
            
        with patch.object(job_runner, '_get_total_samples') as mock_samples:
            mock_samples.return_value = 950  # Not yet reached target
            
            result = job_runner.process_active_job()
            
            assert result is True
            job.refresh_from_db()
            assert job.status == ControlJob.Status.RUNNING
            assert job.cycles_completed == 3
            
            # Now reach target
            mock_samples.return_value = 1050
            result = job_runner.process_active_job()
            
            job.refresh_from_db()
            assert job.status == ControlJob.Status.COMPLETED

    def test_pause_command_handling(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.INFINITE,
            status=ControlJob.Status.RUNNING,
            is_active=True
        )
        
        # Create pause command
        pause_cmd = ControllerCommandFactory(
            job=job,
            command=ControllerCommand.Command.PAUSE,
            processed_at=None
        )
        
        result = job_runner.process_commands()
        
        assert result == 1  # One command processed
        job.refresh_from_db()
        assert job.status == ControlJob.Status.PAUSED
        
        pause_cmd.refresh_from_db()
        assert pause_cmd.processed_at is not None

    def test_resume_command_handling(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.FIXED,
            status=ControlJob.Status.PAUSED,
            is_active=True,
            cycles_target=5,
            cycles_completed=2
        )
        
        resume_cmd = ControllerCommandFactory(
            job=job,
            command=ControllerCommand.Command.RESUME
        )
        
        result = job_runner.process_commands()
        
        assert result == 1
        job.refresh_from_db()
        assert job.status == ControlJob.Status.RUNNING
        
        resume_cmd.refresh_from_db()
        assert resume_cmd.processed_at is not None

    def test_stop_command_handling(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.INFINITE,
            status=ControlJob.Status.RUNNING,
            is_active=True,
            cycles_completed=10
        )
        
        stop_cmd = ControllerCommandFactory(
            job=job,
            command=ControllerCommand.Command.STOP
        )
        
        result = job_runner.process_commands()
        
        assert result == 1
        job.refresh_from_db()
        assert job.status == ControlJob.Status.STOPPED
        assert job.is_active is False  # Should deactivate
        assert job.finished_at is not None

    def test_cycle_execution_failure(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.SINGLE,
            status=ControlJob.Status.RUNNING,
            is_active=True
        )
        
        with patch.object(job_runner, '_execute_cycle') as mock_cycle:
            mock_cycle.return_value = False  # Failed cycle
            
            result = job_runner.process_active_job()
            
            assert result is False
            job.refresh_from_db()
            assert job.status == ControlJob.Status.FAILED
            assert job.is_active is False
            
            # Should log failure event
            events = Event.objects.filter(code="CYCLE_FAILED")
            assert events.count() == 1

    def test_no_active_job(self, job_runner):
        # No active job in database
        result = job_runner.process_active_job()
        assert result is None
        
        result = job_runner.process_commands()
        assert result == 0

    def test_job_state_machine_transitions(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.FIXED,
            status=ControlJob.Status.PENDING,
            is_active=True,
            cycles_target=2
        )
        
        with patch.object(job_runner, '_execute_cycle', return_value=True):
            # PENDING -> RUNNING (first cycle)
            result = job_runner.process_active_job()
            job.refresh_from_db()
            assert job.status == ControlJob.Status.RUNNING
            assert job.started_at is not None
            
            # RUNNING -> RUNNING (second cycle)
            result = job_runner.process_active_job()
            job.refresh_from_db()
            assert job.status == ControlJob.Status.RUNNING
            
            # RUNNING -> COMPLETED (target reached)
            result = job_runner.process_active_job() 
            job.refresh_from_db()
            assert job.status == ControlJob.Status.COMPLETED

    def test_stopping_state_handling(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.INFINITE,
            status=ControlJob.Status.STOPPING,  # Transitioning state
            is_active=True,
            cycles_completed=5
        )
        
        with patch.object(job_runner, '_safe_shutdown') as mock_shutdown:
            mock_shutdown.return_value = True
            
            result = job_runner.process_active_job()
            
            job.refresh_from_db()
            assert job.status == ControlJob.Status.STOPPED
            assert job.is_active is False
            mock_shutdown.assert_called_once()

    def test_concurrent_job_enforcement(self, job_runner):
        # Should enforce only one active job constraint
        job1 = ControlJobFactory(is_active=True, status=ControlJob.Status.RUNNING)
        
        # Try to create second active job - should fail at DB level
        with pytest.raises(Exception):  # Unique constraint violation
            ControlJobFactory(is_active=True, status=ControlJob.Status.PENDING)

    def test_cycle_timing_and_progress(self, job_runner):
        settings = SystemSettingsFactory(cycle_duration_s=10.0)
        job = ControlJobFactory(
            mode=ControlJob.Mode.FIXED,
            status=ControlJob.Status.RUNNING,
            cycles_target=3,
            cycles_completed=0
        )
        
        job_runner.clock.time.return_value = 1000.0  # Mock timestamp
        
        with patch.object(job_runner, '_execute_heating_phase') as mock_heat:
            with patch.object(job_runner, '_execute_measurement_phase') as mock_measure:
                mock_heat.return_value = True
                mock_measure.return_value = True
                
                success = job_runner._execute_cycle(job, settings)
                
                assert success is True
                mock_heat.assert_called_once_with(job, settings)
                mock_measure.assert_called_once_with(job, settings)

    @pytest.mark.integration
    def test_full_job_lifecycle(self, job_runner):
        job = ControlJobFactory(
            mode=ControlJob.Mode.FIXED,
            status=ControlJob.Status.PENDING,
            is_active=True,
            cycles_target=2,
            cycles_completed=0
        )
        
        with patch.object(job_runner, '_execute_cycle', return_value=True):
            # Process through complete lifecycle
            states = []
            
            # Execute until completion
            for _ in range(5):  # More iterations than needed
                result = job_runner.process_active_job()
                job.refresh_from_db()
                states.append(job.status)
                
                if job.status == ControlJob.Status.COMPLETED:
                    break
                    
            # Verify state progression
            assert ControlJob.Status.RUNNING in states
            assert states[-1] == ControlJob.Status.COMPLETED
            assert job.cycles_completed == job.cycles_target


# Mock implementation - would be in actual job_runner.py
class JobState:
    PENDING = "PENDING"
    RUNNING = "RUNNING" 
    PAUSED = "PAUSED"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class JobRunner:
    def __init__(self, can_bus, uart_chain, clock):
        self.can_bus = can_bus
        self.uart_chain = uart_chain
        self.clock = clock
        
    def process_active_job(self):
        from home.models import ControlJob, SystemSettings, Event
        
        try:
            job = ControlJob.objects.get(is_active=True)
        except ControlJob.DoesNotExist:
            return None
            
        settings = SystemSettings.load()
        
        if job.status == ControlJob.Status.PENDING:
            job.status = ControlJob.Status.RUNNING
            job.started_at = timezone.now()
            job.save()
            
        if job.status == ControlJob.Status.RUNNING:
            return self._handle_running_job(job, settings)
        elif job.status == ControlJob.Status.STOPPING:
            return self._handle_stopping_job(job)
        elif job.status in [ControlJob.Status.PAUSED, ControlJob.Status.COMPLETED, ControlJob.Status.STOPPED]:
            return False
            
        return False
        
    def _handle_running_job(self, job, settings):
        from home.models import Event
        
        success = self._execute_cycle(job, settings)
        if not success:
            job.status = ControlJob.Status.FAILED
            job.is_active = False
            job.finished_at = timezone.now()
            job.save()
            
            Event.objects.create(
                level=Event.Level.ERROR,
                code="CYCLE_FAILED", 
                message=f"Cycle execution failed for job {job.pk}",
                detail=f"Failed at cycle {job.cycles_completed + 1}"
            )
            return False
            
        job.cycles_completed += 1
        
        # Check completion conditions
        if job.mode == ControlJob.Mode.SINGLE and job.cycles_completed >= 1:
            self._complete_job(job)
        elif job.mode == ControlJob.Mode.FIXED and job.cycles_completed >= job.cycles_target:
            self._complete_job(job)
        elif job.mode == ControlJob.Mode.BY_SAMPLES and self._get_total_samples() >= job.samples_target:
            self._complete_job(job)
        # INFINITE mode continues indefinitely
        
        job.save()
        return True
        
    def _handle_stopping_job(self, job):
        success = self._safe_shutdown()
        if success:
            job.status = ControlJob.Status.STOPPED
            job.is_active = False
            job.finished_at = timezone.now()
            job.save()
        return success
        
    def _complete_job(self, job):
        job.status = ControlJob.Status.COMPLETED
        job.is_active = False
        job.finished_at = timezone.now()
        
    def _execute_cycle(self, job, settings):
        heating_success = self._execute_heating_phase(job, settings)
        if not heating_success:
            return False
            
        measurement_success = self._execute_measurement_phase(job, settings)
        return measurement_success
        
    def _execute_heating_phase(self, job, settings):
        # Mock implementation
        return True
        
    def _execute_measurement_phase(self, job, settings): 
        # Mock implementation
        return True
        
    def _safe_shutdown(self):
        # Mock implementation
        return True
        
    def _get_total_samples(self):
        # Mock - would count samples from Measurement table
        return 500
        
    def process_commands(self):
        from home.models import ControllerCommand
        
        commands = ControllerCommand.objects.filter(processed_at__isnull=True)
        processed = 0
        
        for cmd in commands:
            self._process_command(cmd)
            processed += 1
            
        return processed
        
    def _process_command(self, cmd):
        from django.utils import timezone
        
        job = cmd.job
        if not job or not job.is_active:
            cmd.processed_at = timezone.now()
            cmd.save()
            return
            
        if cmd.command == ControllerCommand.Command.PAUSE:
            job.status = ControlJob.Status.PAUSED
        elif cmd.command == ControllerCommand.Command.RESUME:
            job.status = ControlJob.Status.RUNNING  
        elif cmd.command == ControllerCommand.Command.STOP:
            job.status = ControlJob.Status.STOPPED
            job.is_active = False
            job.finished_at = timezone.now()
            
        job.save()
        cmd.processed_at = timezone.now()
        cmd.save()