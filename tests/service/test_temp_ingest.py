import pytest
from unittest.mock import Mock, patch
from django.utils import timezone
from tests.factories import TemperatureReadingFactory, SystemSettingsFactory
from controller.services.temp_ingest import TempIngest, TemperatureSnapshot
from controller.protocol.frames import HeartbeatFrame
from home.models import TemperatureReading, SystemSettings


@pytest.mark.service
class TestTempIngest:
    
    @pytest.fixture
    def mock_drivers(self):
        return {
            'can_bus': Mock(),
            'uart_chain': Mock(),
            'clock': Mock()
        }
    
    @pytest.fixture
    def temp_ingest(self, mock_drivers):
        return TempIngest(
            can_bus=mock_drivers['can_bus'],
            uart_chain=mock_drivers['uart_chain'],
            clock=mock_drivers['clock']
        )

    def test_poll_module_temperatures_single(self, temp_ingest):
        # Mock UART response with 36 temperatures
        temp_data = [25.0 + i * 0.1 for i in range(36)]  # 25.0 to 28.5
        
        temp_ingest.uart_chain.request_temperatures.return_value = {
            'module_id': 1,
            'temperatures': temp_data,
            'timestamp': 1234567890
        }
        
        result = temp_ingest.poll_module_temperatures("E1F")
        
        assert result is not None
        assert len(result['temperatures']) == 36
        assert result['module_id'] == 1
        
        # Verify UART request was made
        temp_ingest.uart_chain.request_temperatures.assert_called_once_with(
            module_id=1, side='F'
        )

    def test_poll_module_temperatures_o_side(self, temp_ingest):
        # O side should have 36 temperatures but organized as pairs
        temp_data = [26.0 + i * 0.05 for i in range(36)]
        
        temp_ingest.uart_chain.request_temperatures.return_value = {
            'module_id': 2,
            'temperatures': temp_data,
            'timestamp': 1234567890
        }
        
        result = temp_ingest.poll_module_temperatures("E2O")
        
        assert result is not None
        assert len(result['temperatures']) == 36
        
        temp_ingest.uart_chain.request_temperatures.assert_called_once_with(
            module_id=2, side='O'
        )

    def test_create_temperature_snapshot_f_side(self, temp_ingest):
        # Test F side 6x6 grid mapping
        temp_data = [25.0 + i for i in range(36)]  # 25-60°C
        
        with patch('controller.services.temp_ingest.SystemSettings.load') as mock_settings:
            mock_settings.return_value.temp_low = 30.0
            mock_settings.return_value.temp_high = 50.0
            
            snapshot = temp_ingest.create_temperature_snapshot(
                module_position="E1F",
                temperatures=temp_data,
                cycle_number=5
            )
            
            assert snapshot.module_position == "E1F" 
            assert snapshot.cycle_number == 5
            assert len(snapshot.temp_grid_f) == 36
            
            # Check setpoint deviation calculation
            expected_setpoint = 40.0  # (30 + 50) / 2
            assert abs(snapshot.mean_deviation_f - 10.5) < 0.1  # Mean deviation from 40°C

    def test_create_temperature_snapshot_o_side(self, temp_ingest):
        temp_data = [45.0 + i * 0.2 for i in range(36)]  # 45-52°C
        
        with patch('controller.services.temp_ingest.SystemSettings.load') as mock_settings:
            mock_settings.return_value.temp_low = 40.0
            mock_settings.return_value.temp_high = 50.0
            
            snapshot = temp_ingest.create_temperature_snapshot(
                module_position="E2O", 
                temperatures=temp_data,
                cycle_number=10
            )
            
            assert snapshot.module_position == "E2O"
            assert len(snapshot.temp_grid_o) == 36
            assert snapshot.temp_grid_f is None  # O side doesn't populate F grid
            
            # Should calculate deviation from setpoint
            expected_setpoint = 45.0
            assert snapshot.mean_deviation_o > 0

    def test_flatten_grid_mapping(self, temp_ingest):
        # Test 6x6 grid flattening to 36 positions
        grid_temps = [
            [20, 21, 22, 23, 24, 25],  # Row 1
            [26, 27, 28, 29, 30, 31],  # Row 2  
            [32, 33, 34, 35, 36, 37],  # Row 3
            [38, 39, 40, 41, 42, 43],  # Row 4
            [44, 45, 46, 47, 48, 49],  # Row 5
            [50, 51, 52, 53, 54, 55],  # Row 6
        ]
        
        flattened = temp_ingest.flatten_grid(grid_temps)
        
        assert len(flattened) == 36
        assert flattened[0] == 20  # Position 1 (row 1, col 1)
        assert flattened[5] == 25  # Position 6 (row 1, col 6)
        assert flattened[6] == 26  # Position 7 (row 2, col 1)
        assert flattened[35] == 55 # Position 36 (row 6, col 6)

    def test_calculate_deviation_statistics(self, temp_ingest):
        temperatures = [48.0, 52.0, 45.0, 53.0, 47.0, 49.0]  # Around 49°C average
        setpoint = 50.0
        
        mean_dev, max_dev = temp_ingest.calculate_deviation_stats(temperatures, setpoint)
        
        assert abs(mean_dev - 2.0) < 0.1  # Mean deviation from 50°C
        assert abs(max_dev - 5.0) < 0.1   # Max deviation (45°C)

    def test_poll_all_modules(self, temp_ingest):
        # Mock system with 2 levels
        with patch('controller.services.temp_ingest.SystemSettings.load') as mock_settings:
            mock_settings.return_value.num_levels = 2
            
        # Mock UART responses
        def mock_request(module_id, side):
            base_temp = 30.0 + module_id * 5.0
            temps = [base_temp + i * 0.1 for i in range(36)]
            return {
                'module_id': module_id,
                'temperatures': temps,
                'timestamp': 1000 + module_id
            }
            
        temp_ingest.uart_chain.request_temperatures.side_effect = mock_request
        
        snapshots = temp_ingest.poll_all_modules(cycle_number=3)
        
        # Should poll 2 levels × 2 sides = 4 modules
        assert len(snapshots) == 4
        
        positions = [s.module_position for s in snapshots]
        assert "E1F" in positions
        assert "E1O" in positions  
        assert "E2F" in positions
        assert "E2O" in positions

    def test_poll_cadence_timing(self, temp_ingest):
        # Test polling rate compliance
        with patch('controller.services.temp_ingest.SystemSettings.load') as mock_settings:
            mock_settings.return_value.temp_poll_rate_s = 5.0  # 5 second intervals
            
        temp_ingest.clock.time.side_effect = [1000.0, 1003.0, 1008.0]  # First call too soon, second call OK
        temp_ingest.last_poll_time = 1000.0
        
        # First call - too soon
        should_poll = temp_ingest.should_poll_now()
        assert should_poll is False
        
        # Second call - enough time passed
        should_poll = temp_ingest.should_poll_now()
        assert should_poll is True

    def test_temperature_validation(self, temp_ingest):
        # Test handling of invalid temperature readings
        invalid_temps = [
            25.0, 26.0, -999.0,  # Sensor error
            27.0, 150.0, 28.0,   # Over-temperature
            29.0, 30.0, 31.0
        ] + [25.0] * 27  # Fill to 36
        
        validated = temp_ingest.validate_temperatures(invalid_temps)
        
        # Should flag or correct invalid readings
        assert len(validated) == 36
        assert -999.0 not in validated  # Sensor error should be handled
        assert 150.0 not in validated   # Over-temp should be handled

    def test_uart_communication_failure(self, temp_ingest):
        # Test handling of UART communication failures
        temp_ingest.uart_chain.request_temperatures.return_value = None
        
        result = temp_ingest.poll_module_temperatures("E1F")
        
        assert result is None
        
        # Should log error event
        with patch('home.models.Event.objects.create') as mock_event:
            temp_ingest.poll_module_temperatures("E1F")
            mock_event.assert_called_once()
            
            call_args = mock_event.call_args[1]
            assert "UART_COMM_FAIL" in call_args['code']

    def test_o_side_pair_mapping(self, temp_ingest):
        # Test O side pair organization (9 pairs × 2 = 18 logical, 36 physical)
        temp_data = list(range(36))  # 0-35
        
        pairs = temp_ingest.organize_o_side_pairs(temp_data)
        
        assert len(pairs) == 18  # 18 logical pairs
        
        # Each pair should have 2 temperatures
        for i, pair in enumerate(pairs):
            assert len(pair) == 2
            # Verify correct pairing: positions 0,1 then 2,3 etc
            expected_indices = [i * 2, i * 2 + 1]
            assert pair == [temp_data[expected_indices[0]], temp_data[expected_indices[1]]]

    def test_temperature_snapshot_persistence(self, temp_ingest):
        # Test saving snapshots to database
        snapshot = TemperatureSnapshot(
            module_position="E1F",
            cycle_number=7,
            temp_grid_f=[25.0] * 36,
            mean_deviation_f=2.5,
            max_deviation_f=5.0,
            timestamp=timezone.now()
        )
        
        saved = temp_ingest.save_temperature_snapshot(snapshot)
        
        # Should create TemperatureReading record
        assert saved.id is not None
        
        # Verify data integrity
        reading = TemperatureReading.objects.get(id=saved.id)
        assert reading.module_id == 1  # Extracted from E1F
        assert reading.cycle_number == 7
        assert len(reading.temp_data['grid_f']) == 36

    def test_concurrent_polling(self, temp_ingest):
        # Test concurrent temperature polling doesn't interfere
        def slow_uart_request(module_id, side):
            # Simulate slower UART response
            temp_ingest.clock.sleep(0.1)
            return {
                'module_id': module_id,
                'temperatures': [30.0] * 36,
                'timestamp': temp_ingest.clock.time()
            }
            
        temp_ingest.uart_chain.request_temperatures.side_effect = slow_uart_request
        temp_ingest.clock.sleep = Mock()
        temp_ingest.clock.time.return_value = 2000.0
        
        with patch('controller.services.temp_ingest.SystemSettings.load') as mock_settings:
            mock_settings.return_value.num_levels = 1
            
        snapshots = temp_ingest.poll_all_modules(cycle_number=1)
        
        # Should complete without errors despite mock delays
        assert len(snapshots) == 2  # E1F and E1O

    @pytest.mark.integration 
    def test_full_temperature_cycle(self, temp_ingest):
        # Integration test: full temperature polling and processing
        
        # Setup system with 1 level
        settings = SystemSettingsFactory(
            num_levels=1,
            temp_low=30.0,
            temp_high=50.0,
            temp_poll_rate_s=1.0
        )
        
        # Mock realistic temperature data
        def mock_temps(module_id, side):
            base = 40.0 if side == 'F' else 42.0
            return {
                'module_id': module_id,
                'temperatures': [base + (i % 6) * 0.5 for i in range(36)],
                'timestamp': timezone.now().timestamp()
            }
            
        temp_ingest.uart_chain.request_temperatures.side_effect = mock_temps
        temp_ingest.clock.time.return_value = 3000.0
        temp_ingest.last_poll_time = 2990.0  # Allow polling
        
        # Execute full cycle
        snapshots = temp_ingest.poll_all_modules(cycle_number=1)
        
        assert len(snapshots) == 2
        
        # Verify snapshots were saved
        readings = TemperatureReading.objects.all()
        assert readings.count() == 2
        
        # Verify temperature statistics
        for snapshot in snapshots:
            if 'F' in snapshot.module_position:
                assert snapshot.mean_deviation_f >= 0
                assert snapshot.max_deviation_f >= snapshot.mean_deviation_f
            else:
                assert snapshot.mean_deviation_o >= 0
                assert snapshot.max_deviation_o >= snapshot.mean_deviation_o


# Mock implementation - would be in actual temp_ingest.py
class TemperatureSnapshot:
    def __init__(self, module_position, cycle_number, temp_grid_f=None, temp_grid_o=None,
                 mean_deviation_f=None, mean_deviation_o=None, max_deviation_f=None, max_deviation_o=None,
                 timestamp=None):
        self.module_position = module_position
        self.cycle_number = cycle_number
        self.temp_grid_f = temp_grid_f
        self.temp_grid_o = temp_grid_o
        self.mean_deviation_f = mean_deviation_f
        self.mean_deviation_o = mean_deviation_o
        self.max_deviation_f = max_deviation_f
        self.max_deviation_o = max_deviation_o
        self.timestamp = timestamp or timezone.now()
        self.id = None

class TempIngest:
    def __init__(self, can_bus, uart_chain, clock):
        self.can_bus = can_bus
        self.uart_chain = uart_chain
        self.clock = clock
        self.last_poll_time = 0.0
        
    def poll_module_temperatures(self, module_position):
        from controller.protocol.addressing import parse_target_id
        from home.models import Event
        
        try:
            target_type, level, side, position = parse_target_id(module_position + "1")
            
            result = self.uart_chain.request_temperatures(
                module_id=level,
                side=side
            )
            
            if result is None:
                Event.objects.create(
                    level=Event.Level.ERROR,
                    code="UART_COMM_FAIL",
                    message=f"Failed to get temperatures from {module_position}",
                    controller=f"HC {module_position}"
                )
                return None
                
            return result
            
        except Exception as e:
            Event.objects.create(
                level=Event.Level.ERROR,
                code="TEMP_POLL_ERROR",
                message=f"Temperature polling error for {module_position}: {str(e)}"
            )
            return None
            
    def create_temperature_snapshot(self, module_position, temperatures, cycle_number):
        from home.models import SystemSettings
        
        settings = SystemSettings.load()
        setpoint = (settings.temp_low + settings.temp_high) / 2.0
        
        validated_temps = self.validate_temperatures(temperatures)
        
        snapshot = TemperatureSnapshot(
            module_position=module_position,
            cycle_number=cycle_number,
            timestamp=timezone.now()
        )
        
        if 'F' in module_position:
            snapshot.temp_grid_f = validated_temps
            snapshot.mean_deviation_f, snapshot.max_deviation_f = self.calculate_deviation_stats(
                validated_temps, setpoint
            )
        else:  # O side
            snapshot.temp_grid_o = validated_temps
            snapshot.mean_deviation_o, snapshot.max_deviation_o = self.calculate_deviation_stats(
                validated_temps, setpoint
            )
            
        return snapshot
        
    def poll_all_modules(self, cycle_number):
        from home.models import SystemSettings
        
        settings = SystemSettings.load()
        snapshots = []
        
        for level in range(1, settings.num_levels + 1):
            for side in ['F', 'O']:
                module_pos = f"E{level}{side}"
                
                temp_result = self.poll_module_temperatures(module_pos)
                if temp_result:
                    snapshot = self.create_temperature_snapshot(
                        module_pos,
                        temp_result['temperatures'],
                        cycle_number
                    )
                    
                    saved = self.save_temperature_snapshot(snapshot)
                    snapshots.append(saved)
                    
        return snapshots
        
    def should_poll_now(self):
        from home.models import SystemSettings
        
        settings = SystemSettings.load()
        current_time = self.clock.time()
        
        return (current_time - self.last_poll_time) >= settings.temp_poll_rate_s
        
    def validate_temperatures(self, temperatures):
        # Remove/correct invalid readings
        validated = []
        for temp in temperatures:
            if temp < -100 or temp > 200:  # Invalid range
                validated.append(25.0)  # Default fallback
            else:
                validated.append(temp)
        return validated
        
    def calculate_deviation_stats(self, temperatures, setpoint):
        deviations = [abs(temp - setpoint) for temp in temperatures]
        mean_dev = sum(deviations) / len(deviations)
        max_dev = max(deviations)
        return mean_dev, max_dev
        
    def flatten_grid(self, grid_2d):
        # Flatten 6x6 grid to 36-element list
        flattened = []
        for row in grid_2d:
            flattened.extend(row)
        return flattened
        
    def organize_o_side_pairs(self, temp_data):
        # Organize 36 temperatures into 18 pairs
        pairs = []
        for i in range(0, len(temp_data), 2):
            pairs.append([temp_data[i], temp_data[i + 1]])
        return pairs
        
    def save_temperature_snapshot(self, snapshot):
        from home.models import TemperatureReading
        from controller.protocol.addressing import parse_target_id
        
        # Extract module ID from position
        target_type, level, side, position = parse_target_id(snapshot.module_position + "1")
        
        # Create database record
        reading = TemperatureReading.objects.create(
            module_id=level,
            cycle_number=snapshot.cycle_number,
            temp_data={
                'grid_f': snapshot.temp_grid_f,
                'grid_o': snapshot.temp_grid_o,
                'mean_dev_f': snapshot.mean_deviation_f,
                'mean_dev_o': snapshot.mean_deviation_o,
                'max_dev_f': snapshot.max_deviation_f,
                'max_dev_o': snapshot.max_deviation_o,
                'module_position': snapshot.module_position
            },
            timestamp=snapshot.timestamp
        )
        
        snapshot.id = reading.id
        return snapshot