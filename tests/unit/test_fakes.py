import pytest
import time
from unittest.mock import Mock, patch
from controller.drivers.fakes import FakeCanBus, FakeUartChain, FakeClock
from controller.protocol.frames import CommandFrame, AckFrame, HeartbeatFrame


class TestFakeCanBus:
    
    @pytest.fixture
    def fake_can(self):
        return FakeCanBus()

    def test_send_frame_success(self, fake_can):
        frame = CommandFrame(
            target_id=0x201,
            command="open",
            token="test-token"
        )
        
        result = fake_can.send_frame(frame)
        
        assert result is True
        # Should queue auto-ACK
        assert len(fake_can._ack_queue) == 1
        
        ack = fake_can._ack_queue[0]
        assert ack.source_id == 0x201
        assert ack.token == "test-token"
        assert ack.success is True

    def test_send_frame_with_failure_rate(self, fake_can):
        fake_can.failure_rate = 0.5  # 50% failure rate
        
        # Mock random to control failure
        with patch('random.random', return_value=0.3):  # Below failure rate
            result = fake_can.send_frame(CommandFrame(0x201, "test", "token"))
            assert result is False  # Should fail
            assert len(fake_can._ack_queue) == 0
            
        with patch('random.random', return_value=0.7):  # Above failure rate  
            result = fake_can.send_frame(CommandFrame(0x201, "test", "token"))
            assert result is True   # Should succeed

    def test_receive_frame_ack(self, fake_can):
        # Send command first to generate ACK
        cmd = CommandFrame(0x202, "close", "ack-token")
        fake_can.send_frame(cmd)
        
        # Receive the auto-generated ACK
        ack = fake_can.receive_frame(timeout=1.0)
        
        assert isinstance(ack, AckFrame)
        assert ack.source_id == 0x202
        assert ack.token == "ack-token"
        assert ack.success is True

    def test_receive_frame_timeout(self, fake_can):
        # No frames in queue
        start_time = time.time()
        frame = fake_can.receive_frame(timeout=0.1)
        elapsed = time.time() - start_time
        
        assert frame is None
        assert elapsed >= 0.1  # Should wait for timeout

    def test_receive_frame_no_timeout(self, fake_can):
        frame = fake_can.receive_frame(timeout=0)
        assert frame is None  # Should return immediately

    def test_heartbeat_generation(self, fake_can):
        # Enable heartbeats for module
        fake_can.enable_heartbeats(0x201, interval_s=0.1)
        
        # Wait for heartbeat
        time.sleep(0.15)
        
        heartbeat = fake_can.receive_frame(timeout=0.1)
        
        assert isinstance(heartbeat, HeartbeatFrame)
        assert heartbeat.source_id == 0x201
        assert heartbeat.status in ["READY", "BUSY", "WARN", "ERROR"]

    def test_multiple_module_heartbeats(self, fake_can):
        # Enable heartbeats for multiple modules
        modules = [0x201, 0x202, 0x301]
        for module_id in modules:
            fake_can.enable_heartbeats(module_id, interval_s=0.05)
            
        time.sleep(0.1)  # Wait for heartbeats
        
        received_heartbeats = []
        for _ in range(5):  # Try to receive multiple
            hb = fake_can.receive_frame(timeout=0.01)
            if hb and isinstance(hb, HeartbeatFrame):
                received_heartbeats.append(hb.source_id)
                
        # Should receive heartbeats from multiple modules
        assert len(set(received_heartbeats)) >= 2

    def test_ack_delay_simulation(self, fake_can):
        fake_can.ack_delay_s = 0.1  # 100ms delay
        
        cmd = CommandFrame(0x203, "home", "delay-token")
        send_time = time.time()
        fake_can.send_frame(cmd)
        
        # ACK should not be immediately available
        ack = fake_can.receive_frame(timeout=0.05)
        assert ack is None
        
        # But should be available after delay
        time.sleep(0.1)
        ack = fake_can.receive_frame(timeout=0.01)
        assert isinstance(ack, AckFrame)
        assert time.time() - send_time >= 0.1

    def test_nack_simulation(self, fake_can):
        fake_can.nack_rate = 1.0  # Always NACK
        
        cmd = CommandFrame(0x204, "invalid", "nack-token")
        fake_can.send_frame(cmd)
        
        ack = fake_can.receive_frame(timeout=0.1)
        
        assert isinstance(ack, AckFrame)
        assert ack.success is False
        assert ack.error_code > 0

    def test_frame_queue_overflow(self, fake_can):
        fake_can.max_queue_size = 3
        
        # Fill queue beyond capacity
        for i in range(5):
            cmd = CommandFrame(0x200 + i, "test", f"token-{i}")
            fake_can.send_frame(cmd)
            
        # Should only have max_queue_size items
        acks_received = 0
        while True:
            ack = fake_can.receive_frame(timeout=0.01)
            if ack is None:
                break
            acks_received += 1
            
        assert acks_received == 3  # Limited by max_queue_size


class TestFakeUartChain:
    
    @pytest.fixture  
    def fake_uart(self):
        return FakeUartChain()

    def test_request_temperatures_basic(self, fake_uart):
        result = fake_uart.request_temperatures(module_id=1, side='F')
        
        assert result is not None
        assert result['module_id'] == 1
        assert len(result['temperatures']) == 36
        assert all(20.0 <= temp <= 60.0 for temp in result['temperatures'])
        assert 'timestamp' in result

    def test_request_temperatures_o_side(self, fake_uart):
        result = fake_uart.request_temperatures(module_id=2, side='O')
        
        assert result['module_id'] == 2
        assert len(result['temperatures']) == 36  # Still 36 physical positions

    def test_temperature_variation(self, fake_uart):
        # Multiple requests should give different temperatures (within reason)
        results = []
        for _ in range(3):
            result = fake_uart.request_temperatures(module_id=1, side='F')
            results.append(result['temperatures'][0])  # First temperature
            
        # Should have some variation but not too much
        temps = results
        assert max(temps) - min(temps) > 0.1  # Some variation
        assert max(temps) - min(temps) < 10.0  # But not too much

    def test_temperature_heating_simulation(self, fake_uart):
        fake_uart.heating_target = 45.0
        fake_uart.heating_rate = 2.0  # 2°C per second
        
        # Initial temperature
        result1 = fake_uart.request_temperatures(module_id=1, side='F')
        initial_temp = sum(result1['temperatures']) / len(result1['temperatures'])
        
        # Wait and check temperature rise
        time.sleep(1.0)
        result2 = fake_uart.request_temperatures(module_id=1, side='F')
        heated_temp = sum(result2['temperatures']) / len(result2['temperatures'])
        
        # Temperature should increase towards target
        if initial_temp < fake_uart.heating_target:
            assert heated_temp > initial_temp

    def test_communication_failure_simulation(self, fake_uart):
        fake_uart.failure_rate = 1.0  # Always fail
        
        result = fake_uart.request_temperatures(module_id=1, side='F')
        
        assert result is None

    def test_response_delay_simulation(self, fake_uart):
        fake_uart.response_delay_s = 0.1
        
        start_time = time.time()
        result = fake_uart.request_temperatures(module_id=1, side='F')
        elapsed = time.time() - start_time
        
        assert result is not None
        assert elapsed >= 0.1

    def test_temperature_buffer_simulation(self, fake_uart):
        # Test that temperature buffer builds over time
        fake_uart.buffer_size = 5
        
        # Fill buffer with multiple requests
        for i in range(7):  # More than buffer size
            fake_uart.request_temperatures(module_id=1, side='F')
            
        # Buffer should contain only most recent entries
        assert len(fake_uart._temp_buffer) == 5

    def test_multiple_module_independence(self, fake_uart):
        # Different modules should have independent temperature profiles
        result1 = fake_uart.request_temperatures(module_id=1, side='F')
        result2 = fake_uart.request_temperatures(module_id=5, side='F')
        
        temps1 = result1['temperatures']
        temps2 = result2['temperatures']
        
        # Should be different (with high probability)
        assert temps1 != temps2

    def test_realistic_temperature_patterns(self, fake_uart):
        # Test that temperatures follow realistic patterns
        result = fake_uart.request_temperatures(module_id=1, side='F')
        temperatures = result['temperatures']
        
        # Check for reasonable temperature gradients (no wild jumps)
        for i in range(1, len(temperatures)):
            temp_diff = abs(temperatures[i] - temperatures[i-1])
            assert temp_diff < 5.0  # No more than 5°C difference between adjacent positions


class TestFakeClock:
    
    @pytest.fixture
    def fake_clock(self):
        return FakeClock()

    def test_time_starts_at_zero(self, fake_clock):
        assert fake_clock.time() == 0.0

    def test_manual_time_advancement(self, fake_clock):
        fake_clock.advance(5.0)
        assert fake_clock.time() == 5.0
        
        fake_clock.advance(2.5)
        assert fake_clock.time() == 7.5

    def test_time_acceleration(self, fake_clock):
        fake_clock.set_acceleration(10.0)  # 10x speed
        
        initial_time = fake_clock.time()
        real_start = time.time()
        
        time.sleep(0.1)  # Sleep 100ms real time
        
        elapsed_fake = fake_clock.time() - initial_time
        elapsed_real = time.time() - real_start
        
        # Fake time should advance faster
        assert elapsed_fake > elapsed_real * 5  # At least 5x faster

    def test_sleep_with_acceleration(self, fake_clock):
        fake_clock.set_acceleration(5.0)
        
        start_real = time.time()
        start_fake = fake_clock.time()
        
        fake_clock.sleep(1.0)  # 1 second fake time
        
        elapsed_real = time.time() - start_real
        elapsed_fake = fake_clock.time() - start_fake
        
        assert elapsed_fake >= 1.0  # Fake time advanced by 1 second
        assert elapsed_real < 0.5   # Real time was much less

    def test_sleep_manual_mode(self, fake_clock):
        fake_clock.manual_mode = True
        
        start_time = fake_clock.time()
        fake_clock.sleep(2.0)
        
        # In manual mode, sleep should just advance fake time
        assert fake_clock.time() == start_time + 2.0

    def test_jitter_timing(self, fake_clock):
        fake_clock.enable_jitter(0.1)  # 100ms jitter
        
        # Multiple sleep calls should have slight variations
        durations = []
        for _ in range(5):
            start = time.time()
            fake_clock.sleep(0.2)
            durations.append(time.time() - start)
            
        # Should have some variation due to jitter
        assert max(durations) - min(durations) > 0.01


class TestFakeDriverIntegration:
    
    def test_can_uart_coordination(self):
        fake_can = FakeCanBus()
        fake_uart = FakeUartChain()
        
        # Send temperature request via CAN
        temp_cmd = CommandFrame(0x201, "get_temp", "temp-token")
        fake_can.send_frame(temp_cmd)
        
        # Get ACK
        ack = fake_can.receive_frame(timeout=0.1)
        assert ack.success is True
        
        # Request temperatures via UART (simulating controller behavior)
        temp_result = fake_uart.request_temperatures(module_id=1, side='F')
        assert temp_result is not None
        assert len(temp_result['temperatures']) == 36

    def test_realistic_system_simulation(self):
        # Test coordinated fake system behavior
        fake_can = FakeCanBus()
        fake_uart = FakeUartChain()
        fake_clock = FakeClock()
        
        # Enable heartbeats
        fake_can.enable_heartbeats(0x201, interval_s=1.0)
        
        # Start heating simulation
        fake_uart.start_heating(target_temp=50.0, rate=1.0)
        
        # Advance time and check system state
        fake_clock.advance(5.0)
        
        # Should receive heartbeats
        heartbeat = fake_can.receive_frame(timeout=0.01)
        assert isinstance(heartbeat, HeartbeatFrame)
        
        # Temperatures should be progressing towards target
        temp_result = fake_uart.request_temperatures(module_id=1, side='F')
        avg_temp = sum(temp_result['temperatures']) / len(temp_result['temperatures'])
        assert 25.0 < avg_temp < 55.0  # Reasonable range


# Mock implementations - would be in actual fakes.py
class FakeCanBus:
    def __init__(self):
        self._ack_queue = []
        self._heartbeat_modules = {}
        self.failure_rate = 0.0
        self.nack_rate = 0.0
        self.ack_delay_s = 0.0
        self.max_queue_size = 100
        
    def send_frame(self, frame):
        import random
        
        if random.random() < self.failure_rate:
            return False
            
        # Generate auto-ACK for commands
        if isinstance(frame, CommandFrame):
            success = random.random() >= self.nack_rate
            error_code = 0 if success else random.randint(1, 10)
            
            ack = AckFrame(
                source_id=frame.target_id,
                token=frame.token,
                success=success,
                error_code=error_code
            )
            
            if len(self._ack_queue) < self.max_queue_size:
                import threading, time
                if self.ack_delay_s > 0:
                    def delayed_ack():
                        time.sleep(self.ack_delay_s)
                        self._ack_queue.append(ack)
                    threading.Thread(target=delayed_ack).start()
                else:
                    self._ack_queue.append(ack)
                    
        return True
        
    def receive_frame(self, timeout=1.0):
        import time
        
        start_time = time.time()
        while timeout == 0 or (time.time() - start_time) < timeout:
            if self._ack_queue:
                return self._ack_queue.pop(0)
            if timeout == 0:
                break
            time.sleep(0.001)  # Small delay to prevent busy wait
            
        return None
        
    def enable_heartbeats(self, module_id, interval_s=1.0):
        import threading, time, random
        
        def heartbeat_sender():
            while module_id in self._heartbeat_modules:
                if len(self._ack_queue) < self.max_queue_size:
                    status = random.choice(["READY", "BUSY", "WARN", "ERROR"])
                    error_flags = random.randint(0, 15) if status in ["WARN", "ERROR"] else 0
                    
                    heartbeat = HeartbeatFrame(
                        source_id=module_id,
                        status=status,
                        timestamp=time.time(),
                        error_flags=error_flags
                    )
                    self._ack_queue.append(heartbeat)
                    
                time.sleep(interval_s)
                
        self._heartbeat_modules[module_id] = True
        threading.Thread(target=heartbeat_sender, daemon=True).start()


class FakeUartChain:
    def __init__(self):
        self.failure_rate = 0.0
        self.response_delay_s = 0.0
        self.heating_target = 25.0
        self.heating_rate = 0.5  # °C per second
        self.buffer_size = 10
        self._temp_buffer = []
        self._module_temps = {}
        
    def request_temperatures(self, module_id, side):
        import random, time
        
        if random.random() < self.failure_rate:
            return None
            
        if self.response_delay_s > 0:
            time.sleep(self.response_delay_s)
            
        # Generate realistic temperatures
        base_key = f"{module_id}_{side}"
        if base_key not in self._module_temps:
            self._module_temps[base_key] = 25.0 + random.uniform(-5, 5)
            
        current_temp = self._module_temps[base_key]
        
        # Simulate heating towards target
        if current_temp < self.heating_target:
            current_temp += self.heating_rate * 0.1  # Small increment
            self._module_temps[base_key] = current_temp
            
        # Generate 36 temperatures with variation
        temperatures = []
        for i in range(36):
            variation = random.uniform(-2.0, 2.0)  
            pos_temp = current_temp + variation
            temperatures.append(max(20.0, min(60.0, pos_temp)))  # Clamp range
            
        result = {
            'module_id': module_id,
            'temperatures': temperatures,
            'timestamp': time.time()
        }
        
        # Store in buffer
        self._temp_buffer.append(result)
        if len(self._temp_buffer) > self.buffer_size:
            self._temp_buffer.pop(0)
            
        return result
        
    def start_heating(self, target_temp, rate):
        self.heating_target = target_temp
        self.heating_rate = rate


class FakeClock:
    def __init__(self):
        self._fake_time = 0.0
        self._acceleration = 1.0
        self._start_real_time = None
        self.manual_mode = False
        self._jitter_s = 0.0
        
    def time(self):
        if self.manual_mode:
            return self._fake_time
            
        if self._start_real_time is None:
            import time
            self._start_real_time = time.time()
            
        import time
        real_elapsed = time.time() - self._start_real_time
        return self._fake_time + (real_elapsed * self._acceleration)
        
    def advance(self, seconds):
        self._fake_time += seconds
        
    def set_acceleration(self, factor):
        # Save current time before changing acceleration
        current = self.time()
        self._fake_time = current
        import time
        self._start_real_time = time.time()
        self._acceleration = factor
        
    def sleep(self, seconds):
        if self.manual_mode:
            self._fake_time += seconds
            return
            
        import random, time
        jitter = random.uniform(-self._jitter_s, self._jitter_s) if self._jitter_s > 0 else 0
        actual_sleep = (seconds / self._acceleration) + jitter
        time.sleep(max(0, actual_sleep))
        
    def enable_jitter(self, max_jitter_s):
        self._jitter_s = max_jitter_s