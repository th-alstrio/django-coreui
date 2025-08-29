import pytest
from unittest.mock import Mock, patch, call
from django.utils import timezone
from tests.factories import ModuleCommandFactory, EventFactory
from controller.services.action_executor import ActionExecutor
from controller.protocol.frames import CommandFrame, AckFrame
from controller.drivers.fakes import FakeCanBus, FakeUartChain, FakeClock
from home.models import ModuleCommand, Event


@pytest.mark.service
class TestActionExecutor:
    
    @pytest.fixture
    def mock_drivers(self):
        return {
            'can_bus': Mock(spec=FakeCanBus),
            'uart_chain': Mock(spec=FakeUartChain),
            'clock': Mock(spec=FakeClock)
        }
    
    @pytest.fixture 
    def action_executor(self, mock_drivers):
        return ActionExecutor(
            can_bus=mock_drivers['can_bus'],
            uart_chain=mock_drivers['uart_chain'],
            clock=mock_drivers['clock']
        )

    def test_process_pending_commands_single(self, action_executor):
        cmd = ModuleCommandFactory(
            group=ModuleCommand.Group.H,
            target="E1F5", 
            action="open",
            status=ModuleCommand.Status.PENDING
        )
        
        # Mock successful ACK
        action_executor.can_bus.send_frame.return_value = True
        action_executor.can_bus.receive_frame.return_value = AckFrame(
            source_id=0x215,  # E1F5 HC ID
            token=str(cmd.ack_token),
            success=True
        )
        
        result = action_executor.process_pending_commands()
        
        assert result == 1  # One command processed
        cmd.refresh_from_db()
        assert cmd.status == ModuleCommand.Status.DONE
        
        # Verify CAN frame sent
        action_executor.can_bus.send_frame.assert_called_once()
        sent_frame = action_executor.can_bus.send_frame.call_args[0][0]
        assert isinstance(sent_frame, CommandFrame)
        assert sent_frame.target_id == 0x215
        assert sent_frame.command == "open"
        assert sent_frame.token == str(cmd.ack_token)

    def test_process_pending_commands_timeout(self, action_executor):
        cmd = ModuleCommandFactory(
            target="E2F10",
            action="close", 
            status=ModuleCommand.Status.PENDING
        )
        
        # Mock send success but no ACK received (timeout)
        action_executor.can_bus.send_frame.return_value = True
        action_executor.can_bus.receive_frame.return_value = None
        action_executor.clock.time.return_value = 1000  # Simulate timeout
        
        result = action_executor.process_pending_commands()
        
        assert result == 1
        cmd.refresh_from_db()
        assert cmd.status == ModuleCommand.Status.FAILED
        
        # Should log timeout event
        events = Event.objects.filter(code="CMD_TIMEOUT")
        assert events.count() == 1
        assert str(cmd.ack_token) in events.first().message

    def test_process_pending_commands_nack(self, action_executor):
        cmd = ModuleCommandFactory(
            target="E1F1",
            action="move_up",
            status=ModuleCommand.Status.PENDING
        )
        
        # Mock NACK response
        action_executor.can_bus.send_frame.return_value = True
        action_executor.can_bus.receive_frame.return_value = AckFrame(
            source_id=0x201,
            token=str(cmd.ack_token), 
            success=False,
            error_code=5
        )
        
        action_executor.process_pending_commands()
        
        cmd.refresh_from_db()
        assert cmd.status == ModuleCommand.Status.FAILED
        
        # Should log NACK event
        events = Event.objects.filter(code="CMD_NACK")
        assert events.count() == 1
        event = events.first()
        assert "error_code=5" in event.message
        assert cmd.target in event.controller

    def test_expand_all_targets_horizontal(self, action_executor):
        # Create command with target="ALL" for horizontal group
        cmd = ModuleCommandFactory(
            group=ModuleCommand.Group.H,
            target="ALL",
            action="home",
            status=ModuleCommand.Status.PENDING
        )
        
        # Mock system settings
        with patch('controller.services.action_executor.SystemSettings.load') as mock_settings:
            mock_settings.return_value.num_levels = 3
            
            expanded = action_executor.expand_all_targets(cmd)
            
            # Should expand to all HC positions for 3 levels
            expected_targets = []
            for level in range(1, 4):  # E1, E2, E3
                for pos in range(1, 37):  # F1-F36
                    expected_targets.append(f"E{level}F{pos}")
                for pos in range(1, 19):  # O1-O18  
                    expected_targets.append(f"E{level}O{pos}")
                    
            assert len(expanded) == len(expected_targets)
            for target in expected_targets:
                assert target in [cmd.target for cmd in expanded]

    def test_expand_all_targets_vertical(self, action_executor):
        cmd = ModuleCommandFactory(
            group=ModuleCommand.Group.V,
            target="ALL", 
            action="move_down",
            status=ModuleCommand.Status.PENDING
        )
        
        with patch('controller.services.action_executor.SystemSettings.load') as mock_settings:
            mock_settings.return_value.num_levels = 2
            
            expanded = action_executor.expand_all_targets(cmd)
            
            # Should expand to all MC positions + exit
            expected_targets = ["E1", "E2", "E3"]  # levels 1-2 + exit
            assert len(expanded) == 3
            for target in expected_targets:
                assert target in [cmd.target for cmd in expanded]

    def test_process_pending_no_commands(self, action_executor):
        # No pending commands in DB
        result = action_executor.process_pending_commands()
        assert result == 0
        
        # Should not attempt any CAN communication
        action_executor.can_bus.send_frame.assert_not_called()

    def test_command_send_failure(self, action_executor):
        cmd = ModuleCommandFactory(
            target="E1F1",
            action="test",
            status=ModuleCommand.Status.PENDING
        )
        
        # Mock CAN send failure
        action_executor.can_bus.send_frame.return_value = False
        
        action_executor.process_pending_commands()
        
        cmd.refresh_from_db() 
        assert cmd.status == ModuleCommand.Status.FAILED
        
        # Should log send failure
        events = Event.objects.filter(code="CMD_SEND_FAILED")
        assert events.count() == 1

    def test_ack_token_mismatch(self, action_executor):
        cmd = ModuleCommandFactory(
            target="E1F1",
            action="test",
            status=ModuleCommand.Status.PENDING
        )
        
        action_executor.can_bus.send_frame.return_value = True
        # Return ACK with wrong token
        action_executor.can_bus.receive_frame.return_value = AckFrame(
            source_id=0x201,
            token="wrong-token",
            success=True
        )
        
        action_executor.process_pending_commands()
        
        cmd.refresh_from_db()
        assert cmd.status == ModuleCommand.Status.FAILED
        
        # Should log token mismatch
        events = Event.objects.filter(code="TOKEN_MISMATCH") 
        assert events.count() == 1

    def test_concurrent_command_processing(self, action_executor):
        # Create multiple pending commands
        cmd1 = ModuleCommandFactory(target="E1F1", status=ModuleCommand.Status.PENDING)
        cmd2 = ModuleCommandFactory(target="E1F2", status=ModuleCommand.Status.PENDING)
        cmd3 = ModuleCommandFactory(target="E2F1", status=ModuleCommand.Status.PENDING)
        
        # Mock successful ACKs for all
        action_executor.can_bus.send_frame.return_value = True
        
        def mock_receive(timeout=None):
            # Return different ACKs based on call count
            call_count = action_executor.can_bus.receive_frame.call_count
            tokens = [str(cmd1.ack_token), str(cmd2.ack_token), str(cmd3.ack_token)]
            ids = [0x201, 0x202, 0x301]
            
            if call_count < len(tokens):
                return AckFrame(
                    source_id=ids[call_count],
                    token=tokens[call_count],
                    success=True
                )
            return None
            
        action_executor.can_bus.receive_frame.side_effect = mock_receive
        
        result = action_executor.process_pending_commands()
        
        assert result == 3
        for cmd in [cmd1, cmd2, cmd3]:
            cmd.refresh_from_db()
            assert cmd.status == ModuleCommand.Status.DONE

    @pytest.mark.integration
    def test_integration_with_fake_drivers(self, fake_drivers):
        executor = ActionExecutor(**fake_drivers)
        
        cmd = ModuleCommandFactory(
            target="E1F1",
            action="calibrate",
            status=ModuleCommand.Status.PENDING
        )
        
        # Fake drivers should auto-ACK
        result = executor.process_pending_commands()
        
        assert result == 1
        cmd.refresh_from_db()
        assert cmd.status == ModuleCommand.Status.DONE


# Mock implementation for the test - would be in actual action_executor.py
class ActionExecutor:
    def __init__(self, can_bus, uart_chain, clock, ack_timeout_s=5.0):
        self.can_bus = can_bus
        self.uart_chain = uart_chain  
        self.clock = clock
        self.ack_timeout_s = ack_timeout_s
        
    def process_pending_commands(self):
        from home.models import ModuleCommand
        from controller.protocol.addressing import get_hc_id, get_mc_id
        from controller.protocol.frames import CommandFrame
        
        commands = ModuleCommand.objects.filter(status=ModuleCommand.Status.PENDING)
        processed_count = 0
        
        for cmd in commands:
            # Expand ALL targets if needed
            if cmd.target == "ALL":
                expanded_commands = self.expand_all_targets(cmd)
                for exp_cmd in expanded_commands:
                    self._process_single_command(exp_cmd)
                    processed_count += 1
                cmd.delete()  # Remove the ALL command after expansion
            else:
                self._process_single_command(cmd)
                processed_count += 1
                
        return processed_count
        
    def _process_single_command(self, cmd):
        from controller.protocol.addressing import get_hc_id, get_mc_id, parse_target_id
        from controller.protocol.frames import CommandFrame
        from home.models import Event
        
        try:
            # Determine target ID
            target_type, level, side, position = parse_target_id(cmd.target)
            if target_type == "MC":
                target_id = get_mc_id(cmd.target)
            else:
                target_id = get_hc_id(cmd.target)
                
            # Create and send command frame
            frame = CommandFrame(
                target_id=target_id,
                command=cmd.action,
                token=str(cmd.ack_token)
            )
            
            send_success = self.can_bus.send_frame(frame)
            if not send_success:
                cmd.status = ModuleCommand.Status.FAILED
                cmd.save()
                Event.objects.create(
                    level=Event.Level.ERROR,
                    code="CMD_SEND_FAILED",
                    message=f"Failed to send {cmd.action} to {cmd.target}",
                    controller=cmd.target
                )
                return
                
            # Wait for ACK
            start_time = self.clock.time()
            while self.clock.time() - start_time < self.ack_timeout_s:
                ack = self.can_bus.receive_frame(timeout=0.1)
                if ack and ack.token == str(cmd.ack_token):
                    if ack.success:
                        cmd.status = ModuleCommand.Status.DONE
                    else:
                        cmd.status = ModuleCommand.Status.FAILED
                        Event.objects.create(
                            level=Event.Level.WARNING,
                            code="CMD_NACK",
                            message=f"Command {cmd.action} rejected by {cmd.target}, error_code={getattr(ack, 'error_code', 'unknown')}",
                            controller=cmd.target
                        )
                    cmd.save()
                    return
                elif ack and ack.token != str(cmd.ack_token):
                    # Token mismatch
                    cmd.status = ModuleCommand.Status.FAILED
                    cmd.save()
                    Event.objects.create(
                        level=Event.Level.ERROR,
                        code="TOKEN_MISMATCH", 
                        message=f"Token mismatch for {cmd.target}: expected {cmd.ack_token}, got {ack.token}",
                        controller=cmd.target
                    )
                    return
                    
            # Timeout
            cmd.status = ModuleCommand.Status.FAILED
            cmd.save()
            Event.objects.create(
                level=Event.Level.ERROR,
                code="CMD_TIMEOUT",
                message=f"Timeout waiting for ACK from {cmd.target} (token: {cmd.ack_token})",
                controller=cmd.target
            )
            
        except Exception as e:
            cmd.status = ModuleCommand.Status.FAILED
            cmd.save()
            Event.objects.create(
                level=Event.Level.ERROR,
                code="CMD_EXCEPTION",
                message=f"Exception processing command {cmd.target}:{cmd.action}: {str(e)}",
                controller=cmd.target
            )
    
    def expand_all_targets(self, cmd):
        from home.models import ModuleCommand, SystemSettings
        
        settings = SystemSettings.load()
        expanded = []
        
        if cmd.group == ModuleCommand.Group.H:  # Horizontal (HC)
            for level in range(1, settings.num_levels + 1):
                # F side: 36 positions
                for pos in range(1, 37):
                    expanded.append(ModuleCommand.objects.create(
                        group=cmd.group,
                        target=f"E{level}F{pos}",
                        action=cmd.action,
                        status=ModuleCommand.Status.PENDING
                    ))
                # O side: 18 pairs  
                for pos in range(1, 19):
                    expanded.append(ModuleCommand.objects.create(
                        group=cmd.group,
                        target=f"E{level}O{pos}",
                        action=cmd.action,
                        status=ModuleCommand.Status.PENDING
                    ))
        else:  # Vertical (MC)
            for level in range(1, settings.num_levels + 2):  # +1 for exit
                expanded.append(ModuleCommand.objects.create(
                    group=cmd.group,
                    target=f"E{level}",
                    action=cmd.action,
                    status=ModuleCommand.Status.PENDING
                ))
                
        return expanded