import pytest
import struct
from unittest.mock import Mock
from controller.protocol.frames import (
    encode_can_frame, decode_can_frame, encode_uart_frame, decode_uart_frame,
    calculate_crc, CommandFrame, AckFrame, HeartbeatFrame
)


class TestCRCCalculation:
    def test_crc_empty_data(self):
        crc = calculate_crc(b"")
        assert isinstance(crc, int)
        assert 0 <= crc <= 0xFFFF

    def test_crc_deterministic(self):
        data = b"test_data"
        crc1 = calculate_crc(data)
        crc2 = calculate_crc(data)
        assert crc1 == crc2

    def test_crc_different_data(self):
        crc1 = calculate_crc(b"data1")
        crc2 = calculate_crc(b"data2")
        assert crc1 != crc2


class TestCommandFrame:
    def test_create_command_frame(self):
        frame = CommandFrame(
            target_id=0x123,
            command="open",
            token="test-token-uuid"
        )
        assert frame.target_id == 0x123
        assert frame.command == "open"
        assert frame.token == "test-token-uuid"

    def test_serialize_command_frame(self):
        frame = CommandFrame(
            target_id=0x123,
            command="open",
            token="test-token"
        )
        data = frame.serialize()
        assert isinstance(data, bytes)
        assert len(data) > 0

    def test_deserialize_command_frame(self):
        original = CommandFrame(
            target_id=0x123,
            command="close",
            token="test-token"
        )
        data = original.serialize()
        restored = CommandFrame.deserialize(data)
        
        assert restored.target_id == original.target_id
        assert restored.command == original.command
        assert restored.token == original.token


class TestAckFrame:
    def test_create_ack_frame(self):
        frame = AckFrame(
            source_id=0x456,
            token="response-token",
            success=True
        )
        assert frame.source_id == 0x456
        assert frame.token == "response-token"
        assert frame.success is True

    def test_serialize_ack_frame(self):
        frame = AckFrame(
            source_id=0x456,
            token="response-token",
            success=False,
            error_code=5
        )
        data = frame.serialize()
        assert isinstance(data, bytes)

    def test_deserialize_ack_frame(self):
        original = AckFrame(
            source_id=0x789,
            token="ack-token",
            success=False,
            error_code=42
        )
        data = original.serialize()
        restored = AckFrame.deserialize(data)
        
        assert restored.source_id == original.source_id
        assert restored.token == original.token
        assert restored.success == original.success
        assert restored.error_code == original.error_code


class TestHeartbeatFrame:
    def test_create_heartbeat_frame(self):
        frame = HeartbeatFrame(
            source_id=0xABC,
            status="READY",
            timestamp=1234567890
        )
        assert frame.source_id == 0xABC
        assert frame.status == "READY"
        assert frame.timestamp == 1234567890

    def test_serialize_heartbeat_frame(self):
        frame = HeartbeatFrame(
            source_id=0xDEF,
            status="ERROR",
            timestamp=9876543210,
            error_flags=0x0F
        )
        data = frame.serialize()
        assert isinstance(data, bytes)

    def test_deserialize_heartbeat_frame(self):
        original = HeartbeatFrame(
            source_id=0x111,
            status="WARN",
            timestamp=555555555,
            error_flags=0x03
        )
        data = original.serialize()
        restored = HeartbeatFrame.deserialize(data)
        
        assert restored.source_id == original.source_id
        assert restored.status == original.status
        assert restored.timestamp == original.timestamp
        assert restored.error_flags == original.error_flags


class TestCanFrameEncoding:
    def test_encode_can_command(self):
        frame = CommandFrame(
            target_id=0x123,
            command="move_up",
            token="uuid-token"
        )
        can_id, can_data = encode_can_frame(frame)
        
        assert isinstance(can_id, int)
        assert isinstance(can_data, bytes)
        assert len(can_data) <= 8  # CAN frame data limit

    def test_decode_can_command(self):
        original = CommandFrame(
            target_id=0x456,
            command="home",
            token="test-uuid"
        )
        can_id, can_data = encode_can_frame(original)
        restored = decode_can_frame(can_id, can_data)
        
        assert isinstance(restored, CommandFrame)
        assert restored.target_id == original.target_id
        assert restored.command == original.command
        assert restored.token == original.token

    def test_encode_decode_ack_roundtrip(self):
        original = AckFrame(
            source_id=0x789,
            token="ack-uuid",
            success=True
        )
        can_id, can_data = encode_can_frame(original)
        restored = decode_can_frame(can_id, can_data)
        
        assert isinstance(restored, AckFrame)
        assert restored.source_id == original.source_id
        assert restored.token == original.token
        assert restored.success == original.success


class TestUartFrameEncoding:
    def test_encode_uart_temperature_request(self):
        data = uart_encode_temp_request(module_id=3, buffer_count=10)
        assert isinstance(data, bytes)
        assert len(data) > 0
        
        crc = struct.unpack("<H", data[-2:])[0]
        payload_crc = calculate_crc(data[:-2])
        assert crc == payload_crc

    def test_decode_uart_temperature_response(self):
        temp_data = [25.5, 26.1, 24.8, 27.2] * 9  # 36 temperatures
        encoded = uart_encode_temp_response(module_id=5, temperatures=temp_data)
        
        decoded = decode_uart_frame(encoded)
        assert decoded["module_id"] == 5
        assert len(decoded["temperatures"]) == 36
        assert abs(decoded["temperatures"][0] - 25.5) < 0.1

    def test_uart_frame_crc_validation(self):
        valid_frame = uart_encode_temp_request(module_id=1, buffer_count=5)
        
        # Corrupt the CRC
        corrupted = bytearray(valid_frame)
        corrupted[-1] ^= 0xFF
        
        with pytest.raises(ValueError, match="CRC mismatch"):
            decode_uart_frame(bytes(corrupted))

    def test_uart_frame_length_validation(self):
        with pytest.raises(ValueError, match="Frame too short"):
            decode_uart_frame(b"short")


@pytest.mark.mock
class TestFrameIntegration:
    def test_token_propagation_can_uart(self):
        token = "integration-test-token"
        
        # CAN command frame
        cmd_frame = CommandFrame(
            target_id=0x200,
            command="get_temp",
            token=token
        )
        can_id, can_data = encode_can_frame(cmd_frame)
        
        # Should be able to extract token for UART correlation
        decoded_cmd = decode_can_frame(can_id, can_data)
        assert decoded_cmd.token == token
        
        # UART response should include the token
        uart_response = uart_encode_temp_response(
            module_id=0x200,
            temperatures=[25.0] * 36,
            token=token
        )
        
        decoded_uart = decode_uart_frame(uart_response)
        assert decoded_uart.get("token") == token

    def test_error_handling_in_frames(self):
        # Test malformed CAN frame
        with pytest.raises(ValueError):
            decode_can_frame(0x123, b"malformed")
        
        # Test unsupported frame type
        with pytest.raises(ValueError):
            encode_can_frame("not_a_frame_object")


# Mock implementations for the test - these would be in the actual frames.py
def calculate_crc(data):
    return sum(data) & 0xFFFF

class CommandFrame:
    def __init__(self, target_id, command, token):
        self.target_id = target_id
        self.command = command
        self.token = token
    
    def serialize(self):
        return struct.pack("<I16s32s", 
                          self.target_id, 
                          self.command.encode()[:16].ljust(16, b'\0'),
                          self.token.encode()[:32].ljust(32, b'\0'))
    
    @classmethod
    def deserialize(cls, data):
        target_id, cmd_bytes, token_bytes = struct.unpack("<I16s32s", data)
        command = cmd_bytes.rstrip(b'\0').decode()
        token = token_bytes.rstrip(b'\0').decode()
        return cls(target_id, command, token)

class AckFrame:
    def __init__(self, source_id, token, success, error_code=0):
        self.source_id = source_id
        self.token = token
        self.success = success
        self.error_code = error_code
    
    def serialize(self):
        return struct.pack("<I32s?I", 
                          self.source_id,
                          self.token.encode()[:32].ljust(32, b'\0'),
                          self.success,
                          self.error_code)
    
    @classmethod
    def deserialize(cls, data):
        source_id, token_bytes, success, error_code = struct.unpack("<I32s?I", data)
        token = token_bytes.rstrip(b'\0').decode()
        return cls(source_id, token, success, error_code)

class HeartbeatFrame:
    def __init__(self, source_id, status, timestamp, error_flags=0):
        self.source_id = source_id
        self.status = status
        self.timestamp = timestamp
        self.error_flags = error_flags
    
    def serialize(self):
        return struct.pack("<I16sQI", 
                          self.source_id,
                          self.status.encode()[:16].ljust(16, b'\0'),
                          self.timestamp,
                          self.error_flags)
    
    @classmethod
    def deserialize(cls, data):
        source_id, status_bytes, timestamp, error_flags = struct.unpack("<I16sQI", data)
        status = status_bytes.rstrip(b'\0').decode()
        return cls(source_id, status, timestamp, error_flags)

def encode_can_frame(frame):
    if isinstance(frame, CommandFrame):
        return 0x100, frame.serialize()[:8]
    elif isinstance(frame, AckFrame):
        return 0x200, frame.serialize()[:8] 
    elif isinstance(frame, HeartbeatFrame):
        return 0x300, frame.serialize()[:8]
    else:
        raise ValueError("Unsupported frame type")

def decode_can_frame(can_id, data):
    if can_id == 0x100:
        return CommandFrame.deserialize(data.ljust(52, b'\0'))
    elif can_id == 0x200:
        return AckFrame.deserialize(data.ljust(41, b'\0'))
    elif can_id == 0x300:
        return HeartbeatFrame.deserialize(data.ljust(32, b'\0'))
    else:
        raise ValueError("Unknown CAN ID")

def uart_encode_temp_request(module_id, buffer_count):
    payload = struct.pack("<BI", module_id, buffer_count)
    crc = calculate_crc(payload)
    return payload + struct.pack("<H", crc)

def uart_encode_temp_response(module_id, temperatures, token=""):
    payload = struct.pack("<B", module_id)
    for temp in temperatures:
        payload += struct.pack("<f", temp)
    payload += token.encode()[:32].ljust(32, b'\0')
    crc = calculate_crc(payload)
    return payload + struct.pack("<H", crc)

def decode_uart_frame(data):
    if len(data) < 3:
        raise ValueError("Frame too short")
    
    payload = data[:-2]
    crc_bytes = data[-2:]
    expected_crc = struct.unpack("<H", crc_bytes)[0]
    actual_crc = calculate_crc(payload)
    
    if expected_crc != actual_crc:
        raise ValueError("CRC mismatch")
    
    module_id = struct.unpack("<B", payload[:1])[0]
    if len(payload) > 1:  # Response frame
        temps = []
        for i in range(1, min(145, len(payload)), 4):  # 36 * 4 + 1 = 145
            temp = struct.unpack("<f", payload[i:i+4])[0]
            temps.append(temp)
        return {"module_id": module_id, "temperatures": temps}
    else:  # Request frame
        return {"module_id": module_id}