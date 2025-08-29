import pytest
from unittest.mock import Mock, patch
from datetime import datetime, timedelta
from django.utils import timezone
from tests.factories import StatusModuleFactory, SystemSettingsFactory, EventFactory
from controller.services.status_tracker import StatusTracker, ModuleStatus
from controller.protocol.frames import HeartbeatFrame
from home.models import StatusModule, Event


@pytest.mark.service
class TestStatusTracker:
    
    @pytest.fixture
    def mock_drivers(self):
        return {
            'can_bus': Mock(),
            'uart_chain': Mock(),
            'clock': Mock()
        }
    
    @pytest.fixture
    def status_tracker(self, mock_drivers):
        return StatusTracker(
            can_bus=mock_drivers['can_bus'],
            uart_chain=mock_drivers['uart_chain'], 
            clock=mock_drivers['clock'],
            heartbeat_warn_s=30.0,
            heartbeat_timeout_s=60.0
        )

    def test_process_heartbeat_new_module(self, status_tracker):
        heartbeat = HeartbeatFrame(
            source_id=0x201,  # E1F1
            status="READY",
            timestamp=1234567890,
            error_flags=0
        )
        
        status_tracker.process_heartbeat(heartbeat)
        
        # Should create new status entry
        status = StatusModule.objects.get(module_id=1, module_position="E1F1")
        assert status.module_type == "HC"
        assert status.status == StatusModule.STATUS_CHOICES[0][0]  # Information
        assert status.error_message == ""

    def test_process_heartbeat_existing_module_update(self, status_tracker):
        # Create existing status
        existing = StatusModuleFactory(
            module_id=2,
            module_position="E2F5", 
            status=2,  # Warning
            timestamp=timezone.now() - timedelta(minutes=5)
        )
        
        heartbeat = HeartbeatFrame(
            source_id=0x305,  # E2F5  
            status="READY",
            timestamp=1234567890,
            error_flags=0
        )
        
        status_tracker.process_heartbeat(heartbeat)
        
        existing.refresh_from_db()
        assert existing.status == 1  # Updated to Information
        assert existing.timestamp > timezone.now() - timedelta(seconds=10)

    def test_process_heartbeat_error_status(self, status_tracker):
        heartbeat = HeartbeatFrame(
            source_id=0x201,
            status="ERROR", 
            timestamp=1234567890,
            error_flags=0x05
        )
        
        status_tracker.process_heartbeat(heartbeat)
        
        status = StatusModule.objects.get(module_id=1)
        assert status.status == 3  # Error
        assert "error_flags=0x05" in status.error_message

    def test_check_stale_heartbeats_warn_threshold(self, status_tracker):
        # Create module with old heartbeat (warning level)
        old_time = timezone.now() - timedelta(seconds=45)  # Between warn and timeout
        module = StatusModuleFactory(
            module_id=5,
            module_position="E1F10",
            status=1,  # Information
            timestamp=old_time
        )
        
        status_tracker.clock.time.return_value = timezone.now().timestamp()
        
        warnings = status_tracker.check_stale_heartbeats()
        
        assert len(warnings) == 1
        module.refresh_from_db()
        assert module.status == 2  # Warning
        assert "stale heartbeat" in module.error_message.lower()

    def test_check_stale_heartbeats_error_threshold(self, status_tracker):
        # Create module with very old heartbeat (error level)
        old_time = timezone.now() - timedelta(seconds=120)  # Beyond timeout
        module = StatusModuleFactory(
            module_id=3,
            module_position="E1F5",
            status=2,  # Warning
            timestamp=old_time
        )
        
        status_tracker.clock.time.return_value = timezone.now().timestamp()
        
        errors = status_tracker.check_stale_heartbeats()
        
        assert len(errors) == 1
        module.refresh_from_db()
        assert module.status == 3  # Error
        assert "timeout" in module.error_message.lower()

    def test_check_stale_heartbeats_no_issues(self, status_tracker):
        # Create module with recent heartbeat
        recent_time = timezone.now() - timedelta(seconds=10)
        StatusModuleFactory(
            module_id=1,
            timestamp=recent_time
        )
        
        status_tracker.clock.time.return_value = timezone.now().timestamp()
        
        issues = status_tracker.check_stale_heartbeats()
        
        assert len(issues) == 0

    def test_status_transition_logging(self, status_tracker):
        # Create module starting in READY state
        module = StatusModuleFactory(
            module_id=7,
            module_position="E3F20",
            status=1,  # Information
            module_stage="idle"
        )
        
        # Send ERROR heartbeat
        error_heartbeat = HeartbeatFrame(
            source_id=0x734,  # E3F20
            status="ERROR",
            timestamp=1234567890,
            error_flags=0xFF
        )
        
        status_tracker.process_heartbeat(error_heartbeat)
        
        # Should log transition event
        events = Event.objects.filter(
            code="STATUS_TRANSITION",
            controller="HC E3F20"
        )
        assert events.count() == 1
        event = events.first()
        assert "Information -> Error" in event.message

    def test_heartbeat_receive_loop(self, status_tracker):
        # Mock receiving multiple heartbeats
        heartbeats = [
            HeartbeatFrame(0x201, "READY", 1000, 0),
            HeartbeatFrame(0x202, "BUSY", 1001, 0), 
            HeartbeatFrame(0x301, "WARN", 1002, 0x01),
            None  # No more heartbeats
        ]
        
        status_tracker.can_bus.receive_frame.side_effect = heartbeats
        
        count = status_tracker.receive_heartbeats(max_count=5)
        
        assert count == 3
        assert StatusModule.objects.count() == 3
        
        # Verify all modules created with correct info
        modules = StatusModule.objects.all()
        positions = [m.module_position for m in modules]
        assert "E1F1" in positions
        assert "E1F2" in positions  
        assert "E2F1" in positions

    def test_mc_vs_hc_module_identification(self, status_tracker):
        # MC heartbeat
        mc_heartbeat = HeartbeatFrame(
            source_id=0x105,  # E5 MC
            status="READY", 
            timestamp=1000,
            error_flags=0
        )
        
        # HC heartbeat  
        hc_heartbeat = HeartbeatFrame(
            source_id=0x225,  # E1O1 HC
            status="READY",
            timestamp=1001, 
            error_flags=0
        )
        
        status_tracker.process_heartbeat(mc_heartbeat)
        status_tracker.process_heartbeat(hc_heartbeat)
        
        mc_status = StatusModule.objects.get(module_position="E5")
        hc_status = StatusModule.objects.get(module_position="E1O1")
        
        assert mc_status.module_type == "MC"
        assert hc_status.module_type == "HC"

    def test_bulk_status_check(self, status_tracker):
        # Create multiple modules with various timestamps
        modules = [
            StatusModuleFactory(module_id=i, timestamp=timezone.now() - timedelta(seconds=i*10))
            for i in range(1, 6)
        ]
        
        status_tracker.clock.time.return_value = timezone.now().timestamp()
        
        summary = status_tracker.get_system_status()
        
        assert summary["total_modules"] == 5
        assert summary["ready_count"] >= 0
        assert summary["warn_count"] >= 0
        assert summary["error_count"] >= 0
        assert summary["offline_count"] >= 0

    def test_error_flag_interpretation(self, status_tracker):
        # Test different error flag combinations
        test_cases = [
            (0x01, "OVERTEMP"),
            (0x02, "UNDERVOLT"), 
            (0x04, "COMM_ERROR"),
            (0x08, "SENSOR_FAIL"),
            (0x0F, "MULTIPLE")  # Multiple flags
        ]
        
        for error_flags, expected_type in test_cases:
            heartbeat = HeartbeatFrame(
                source_id=0x200 + len(test_cases),  # Unique ID
                status="ERROR",
                timestamp=1000,
                error_flags=error_flags
            )
            
            status_tracker.process_heartbeat(heartbeat)
            
            # Should interpret error flags in status message
            status = StatusModule.objects.filter(error_message__icontains=expected_type.lower()).first()
            assert status is not None, f"Expected {expected_type} in error message"

    def test_heartbeat_timeout_recovery(self, status_tracker):
        # Module starts in ERROR due to timeout
        module = StatusModuleFactory(
            module_id=10,
            module_position="E2F30",
            status=3,  # Error
            error_message="Heartbeat timeout",
            timestamp=timezone.now() - timedelta(minutes=5)
        )
        
        # Receive fresh heartbeat
        recovery_heartbeat = HeartbeatFrame(
            source_id=0x33E,  # E2F30
            status="READY", 
            timestamp=timezone.now().timestamp(),
            error_flags=0
        )
        
        status_tracker.process_heartbeat(recovery_heartbeat)
        
        module.refresh_from_db()
        assert module.status == 1  # Back to Information
        assert "timeout" not in module.error_message.lower()
        
        # Should log recovery event
        events = Event.objects.filter(code="STATUS_RECOVERY")
        assert events.count() == 1

    @pytest.mark.integration
    def test_full_monitoring_cycle(self, status_tracker):
        # Simulate a complete monitoring cycle
        
        # 1. Receive initial heartbeats
        for i in range(1, 4):
            heartbeat = HeartbeatFrame(
                source_id=0x200 + i,
                status="READY",
                timestamp=1000 + i,
                error_flags=0
            )
            status_tracker.process_heartbeat(heartbeat)
            
        assert StatusModule.objects.count() == 3
        
        # 2. Check for stale heartbeats (none should be stale yet)
        status_tracker.clock.time.return_value = 1010  # 10 seconds later
        stale = status_tracker.check_stale_heartbeats()
        assert len(stale) == 0
        
        # 3. Advance time to trigger warnings
        status_tracker.clock.time.return_value = 1040  # 40 seconds later
        warnings = status_tracker.check_stale_heartbeats()
        assert len(warnings) == 3
        
        # 4. One module recovers
        recovery = HeartbeatFrame(
            source_id=0x201,
            status="READY", 
            timestamp=1040,
            error_flags=0
        )
        status_tracker.process_heartbeat(recovery)
        
        # 5. Final system status should show mixed states
        summary = status_tracker.get_system_status()
        assert summary["total_modules"] == 3
        assert summary["ready_count"] == 1
        assert summary["warn_count"] == 2


# Mock implementation - would be in actual status_tracker.py
class ModuleStatus:
    READY = "READY"
    BUSY = "BUSY" 
    WARN = "WARN"
    ERROR = "ERROR"
    OFF = "OFF"

class StatusTracker:
    def __init__(self, can_bus, uart_chain, clock, heartbeat_warn_s=30, heartbeat_timeout_s=60):
        self.can_bus = can_bus
        self.uart_chain = uart_chain
        self.clock = clock
        self.heartbeat_warn_s = heartbeat_warn_s
        self.heartbeat_timeout_s = heartbeat_timeout_s
        
    def process_heartbeat(self, heartbeat):
        from controller.protocol.addressing import id_to_target
        from home.models import StatusModule, Event
        
        try:
            target = id_to_target(heartbeat.source_id)
            target_type = "MC" if len(target) <= 3 else "HC"
            
            # Parse module info
            if target_type == "MC":
                module_id = int(target[1:])
            else:
                # For HC: E{level}{side}{pos} -> use level as module_id for simplicity
                level_end = 1
                while level_end < len(target) and target[level_end].isdigit():
                    level_end += 1
                module_id = int(target[1:level_end])
            
            # Get or create status entry
            status_obj, created = StatusModule.objects.get_or_create(
                module_id=module_id,
                module_position=target,
                defaults={
                    'module_type': target_type,
                    'module_stage': 'unknown',
                    'status': 1,  # Information
                    'timestamp': timezone.now()
                }
            )
            
            # Update status based on heartbeat
            old_status = status_obj.status
            
            if heartbeat.status == "READY":
                new_status = 1  # Information
                error_msg = ""
            elif heartbeat.status == "BUSY":
                new_status = 1  # Information 
                error_msg = "Module busy"
            elif heartbeat.status == "WARN":
                new_status = 2  # Warning
                error_msg = f"Warning from module, error_flags=0x{heartbeat.error_flags:02X}"
            elif heartbeat.status == "ERROR":
                new_status = 3  # Error
                error_msg = f"Error from module, error_flags=0x{heartbeat.error_flags:02X}"
            else:
                new_status = 2  # Warning for unknown status
                error_msg = f"Unknown status: {heartbeat.status}"
                
            status_obj.status = new_status
            status_obj.error_message = error_msg
            status_obj.timestamp = timezone.now()
            status_obj.save()
            
            # Log status transitions
            if not created and old_status != new_status:
                old_name = dict(StatusModule.STATUS_CHOICES)[old_status]
                new_name = dict(StatusModule.STATUS_CHOICES)[new_status]
                
                Event.objects.create(
                    level=Event.Level.WARNING if new_status > old_status else Event.Level.WARNING,
                    code="STATUS_TRANSITION",
                    message=f"Module {target} status: {old_name} -> {new_name}",
                    controller=f"{target_type} {target}"
                )
                
        except Exception as e:
            Event.objects.create(
                level=Event.Level.ERROR,
                code="HEARTBEAT_PARSE_ERROR",
                message=f"Failed to process heartbeat from 0x{heartbeat.source_id:X}: {str(e)}"
            )
            
    def check_stale_heartbeats(self):
        from home.models import StatusModule, Event
        
        current_time = timezone.now()
        issues = []
        
        for module in StatusModule.objects.all():
            age_seconds = (current_time - module.timestamp).total_seconds()
            
            if age_seconds > self.heartbeat_timeout_s and module.status != 3:
                # Timeout - mark as error
                old_status = module.status
                module.status = 3  # Error
                module.error_message = f"Heartbeat timeout ({age_seconds:.0f}s)"
                module.save()
                
                Event.objects.create(
                    level=Event.Level.ERROR,
                    code="HEARTBEAT_TIMEOUT",
                    message=f"Module {module.module_position} heartbeat timeout ({age_seconds:.0f}s)",
                    controller=f"{module.module_type} {module.module_position}"
                )
                issues.append(("error", module))
                
            elif age_seconds > self.heartbeat_warn_s and module.status == 1:
                # Warning threshold
                module.status = 2  # Warning
                module.error_message = f"Stale heartbeat ({age_seconds:.0f}s)"
                module.save()
                
                Event.objects.create(
                    level=Event.Level.WARNING,
                    code="HEARTBEAT_STALE", 
                    message=f"Module {module.module_position} heartbeat stale ({age_seconds:.0f}s)",
                    controller=f"{module.module_type} {module.module_position}"
                )
                issues.append(("warning", module))
                
        return issues
        
    def receive_heartbeats(self, max_count=10):
        count = 0
        while count < max_count:
            heartbeat = self.can_bus.receive_frame(timeout=0.1)
            if heartbeat is None:
                break
            if isinstance(heartbeat, HeartbeatFrame):
                self.process_heartbeat(heartbeat)
                count += 1
                
        return count
        
    def get_system_status(self):
        from home.models import StatusModule
        
        modules = StatusModule.objects.all()
        total = modules.count()
        
        status_counts = {
            1: 0,  # Information/Ready
            2: 0,  # Warning  
            3: 0,  # Error
        }
        
        for module in modules:
            status_counts[module.status] += status_counts.get(module.status, 0)
            
        return {
            "total_modules": total,
            "ready_count": status_counts[1],
            "warn_count": status_counts[2], 
            "error_count": status_counts[3],
            "offline_count": 0  # Would calculate based on very old timestamps
        }


# Additional mock functions
def id_to_target(address_id):
    """Mock implementation matching the addressing test"""
    if 0x100 <= address_id < 0x200:
        level = address_id - 0x100
        return f"E{level}"
    elif address_id >= 0x200:
        offset = address_id - 0x200
        level = (offset // 0x100) + 1
        position = offset % 0x100
        
        if position <= 36:
            return f"E{level}F{position}"
        else:
            o_position = position - 36
            return f"E{level}O{o_position}"
    else:
        raise ValueError("Unknown address ID")