import pytest
from controller.protocol.addressing import (
    get_mc_id, get_hc_id, parse_target_id, 
    get_position_mapping, validate_target,
    MCAddressing, HCAddressing
)


class TestMCAddressing:
    def test_mc_id_generation(self):
        # Movement controllers: E1 .. E{levels+1}
        assert get_mc_id("E1") == 0x101
        assert get_mc_id("E2") == 0x102  
        assert get_mc_id("E5") == 0x105
        
    def test_mc_id_bounds(self):
        # Test valid range
        for level in range(1, 11):  # Assume max 10 levels + exit
            mc_id = get_mc_id(f"E{level}")
            assert 0x101 <= mc_id <= 0x10B
            
    def test_invalid_mc_target(self):
        with pytest.raises(ValueError, match="Invalid MC target"):
            get_mc_id("X1")
        with pytest.raises(ValueError, match="Invalid MC target"):
            get_mc_id("E0")  # Level 0 doesn't exist
        with pytest.raises(ValueError, match="Invalid MC target"):
            get_mc_id("E")   # Missing level number


class TestHCAddressing:
    def test_hc_id_generation_f_side(self):
        # F side: 36 positions (6x6 grid)
        assert get_hc_id("E1F1") == 0x201
        assert get_hc_id("E1F36") == 0x224  # 0x201 + 35
        assert get_hc_id("E2F1") == 0x301   # Next level
        assert get_hc_id("E3F15") == 0x40F  # Level 3, position 15
        
    def test_hc_id_generation_o_side(self):
        # O side: rendered as 9 pairs but stored as 36 positions
        assert get_hc_id("E1O1") == 0x225   # After F side positions
        assert get_hc_id("E1O18") == 0x236  # 0x225 + 17
        assert get_hc_id("E2O1") == 0x325   # Next level O side
        
    def test_hc_id_bounds_checking(self):
        # F side valid range: 1-36
        with pytest.raises(ValueError, match="Invalid position"):
            get_hc_id("E1F0")
        with pytest.raises(ValueError, match="Invalid position"):
            get_hc_id("E1F37")
            
        # O side valid range: 1-18 (pairs)
        with pytest.raises(ValueError, match="Invalid position"):
            get_hc_id("E1O0") 
        with pytest.raises(ValueError, match="Invalid position"):
            get_hc_id("E1O19")
            
    def test_invalid_hc_target_format(self):
        with pytest.raises(ValueError, match="Invalid HC target"):
            get_hc_id("E1X1")   # Invalid side
        with pytest.raises(ValueError, match="Invalid HC target"):
            get_hc_id("E1F")    # Missing position
        with pytest.raises(ValueError, match="Invalid HC target"):
            get_hc_id("F1")     # Missing level


class TestTargetParsing:
    def test_parse_mc_target(self):
        target_type, level, side, position = parse_target_id("E3")
        assert target_type == "MC"
        assert level == 3
        assert side is None
        assert position is None
        
    def test_parse_hc_target_f(self):
        target_type, level, side, position = parse_target_id("E2F15")
        assert target_type == "HC"
        assert level == 2
        assert side == "F"
        assert position == 15
        
    def test_parse_hc_target_o(self):
        target_type, level, side, position = parse_target_id("E1O9")
        assert target_type == "HC"  
        assert level == 1
        assert side == "O"
        assert position == 9
        
    def test_parse_invalid_targets(self):
        with pytest.raises(ValueError):
            parse_target_id("X1")
        with pytest.raises(ValueError):
            parse_target_id("E")
        with pytest.raises(ValueError):
            parse_target_id("")


class TestPositionMapping:
    def test_f_side_36_column_mapping(self):
        # F side: 6x6 grid mapped to columns 1-36
        mapping = get_position_mapping("E1F")
        assert len(mapping) == 36
        
        # Check that all positions 1-36 are represented
        positions = [pos["position"] for pos in mapping]
        assert set(positions) == set(range(1, 37))
        
        # Check grid coordinates make sense
        for pos_info in mapping:
            assert 1 <= pos_info["row"] <= 6
            assert 1 <= pos_info["col"] <= 6
            
    def test_o_side_18_pair_mapping(self):
        # O side: 9 pairs (S+L) flattened to 36 columns  
        mapping = get_position_mapping("E1O")
        assert len(mapping) == 18  # 9 pairs
        
        # Each pair should map to 2 physical positions
        total_positions = sum(len(pair["positions"]) for pair in mapping)
        assert total_positions == 36
        
    def test_position_mapping_consistency(self):
        # Same level should have same structure across F/O
        f_mapping = get_position_mapping("E2F")
        o_mapping = get_position_mapping("E2O")
        
        assert len(f_mapping) == 36  # Individual positions
        assert len(o_mapping) == 18  # Pairs


class TestTargetValidation:
    def test_validate_mc_targets(self):
        # Valid MC targets
        assert validate_target("E1") == True
        assert validate_target("E5") == True
        
        # Invalid MC targets  
        assert validate_target("E0") == False
        assert validate_target("E") == False
        assert validate_target("X1") == False
        
    def test_validate_hc_targets(self):
        # Valid HC targets
        assert validate_target("E1F1") == True
        assert validate_target("E2F36") == True
        assert validate_target("E1O1") == True
        assert validate_target("E3O18") == True
        
        # Invalid HC targets
        assert validate_target("E1F0") == False
        assert validate_target("E1F37") == False
        assert validate_target("E1O19") == False
        assert validate_target("E1X1") == False


class TestAddressingConstants:
    def test_mc_addressing_constants(self):
        # Movement controller addressing base
        assert MCAddressing.BASE_ID == 0x100
        assert MCAddressing.MAX_LEVEL == 10  # Configurable
        
    def test_hc_addressing_constants(self):
        # Heater controller addressing
        assert HCAddressing.BASE_ID == 0x200
        assert HCAddressing.F_POSITIONS == 36
        assert HCAddressing.O_PAIRS == 18
        assert HCAddressing.O_POSITIONS == 36  # Flattened


class TestAddressRoundtrip:
    def test_mc_address_roundtrip(self):
        targets = ["E1", "E2", "E5", "E10"]
        for target in targets:
            mc_id = get_mc_id(target)
            # Should be able to reverse lookup
            restored_target = id_to_target(mc_id)
            assert restored_target == target
            
    def test_hc_address_roundtrip(self):
        targets = ["E1F1", "E1F36", "E2F15", "E1O1", "E1O18", "E3O9"]
        for target in targets:
            hc_id = get_hc_id(target)
            # Should be able to reverse lookup
            restored_target = id_to_target(hc_id)
            assert restored_target == target


# Mock implementations - these would be in the actual addressing.py

class MCAddressing:
    BASE_ID = 0x100
    MAX_LEVEL = 10

class HCAddressing:
    BASE_ID = 0x200
    F_POSITIONS = 36
    O_PAIRS = 18
    O_POSITIONS = 36

def get_mc_id(target):
    if not target.startswith("E") or len(target) < 2:
        raise ValueError("Invalid MC target format")
    
    try:
        level = int(target[1:])
        if level < 1 or level > MCAddressing.MAX_LEVEL:
            raise ValueError("Invalid MC target level")
        return MCAddressing.BASE_ID + level
    except ValueError:
        raise ValueError("Invalid MC target")

def get_hc_id(target):
    if len(target) < 4 or not target.startswith("E"):
        raise ValueError("Invalid HC target format")
        
    try:
        # Parse E{level}{side}{position}
        level_end = 1
        while level_end < len(target) and target[level_end].isdigit():
            level_end += 1
            
        level = int(target[1:level_end])
        side = target[level_end]
        position = int(target[level_end + 1:])
        
        if side not in ["F", "O"]:
            raise ValueError("Invalid HC target side")
            
        if side == "F":
            if position < 1 or position > HCAddressing.F_POSITIONS:
                raise ValueError("Invalid position for F side")
            return HCAddressing.BASE_ID + (level - 1) * 0x100 + position
        else:  # O side
            if position < 1 or position > HCAddressing.O_PAIRS:
                raise ValueError("Invalid position for O side")
            return HCAddressing.BASE_ID + (level - 1) * 0x100 + HCAddressing.F_POSITIONS + position
            
    except ValueError:
        raise ValueError("Invalid HC target")

def parse_target_id(target):
    if not target.startswith("E"):
        raise ValueError("Invalid target format")
        
    # Find where level number ends
    level_end = 1
    while level_end < len(target) and target[level_end].isdigit():
        level_end += 1
        
    if level_end == 1:
        raise ValueError("Missing level number")
        
    level = int(target[1:level_end])
    
    if level_end == len(target):
        # MC target: E{level}
        return "MC", level, None, None
    else:
        # HC target: E{level}{side}{position}
        side = target[level_end]
        position = int(target[level_end + 1:])
        return "HC", level, side, position

def get_position_mapping(target_base):
    target_type, level, side, _ = parse_target_id(target_base + "1")
    
    if side == "F":
        # 6x6 grid: 36 individual positions
        mapping = []
        for pos in range(1, 37):
            row = ((pos - 1) // 6) + 1
            col = ((pos - 1) % 6) + 1
            mapping.append({
                "position": pos,
                "row": row,
                "col": col,
                "target": f"E{level}F{pos}"
            })
        return mapping
    else:  # O side
        # 9 pairs (S+L) = 18 logical positions mapping to 36 physical
        mapping = []
        for pair in range(1, 19):
            physical_start = (pair - 1) * 2 + 1
            mapping.append({
                "pair": pair,
                "positions": [physical_start, physical_start + 1],
                "target": f"E{level}O{pair}"
            })
        return mapping

def validate_target(target):
    try:
        target_type, level, side, position = parse_target_id(target)
        
        if target_type == "MC":
            return 1 <= level <= MCAddressing.MAX_LEVEL
        else:  # HC
            if side == "F":
                return 1 <= position <= HCAddressing.F_POSITIONS
            else:  # O
                return 1 <= position <= HCAddressing.O_PAIRS
    except ValueError:
        return False

def id_to_target(address_id):
    if MCAddressing.BASE_ID <= address_id < HCAddressing.BASE_ID:
        level = address_id - MCAddressing.BASE_ID
        return f"E{level}"
    elif address_id >= HCAddressing.BASE_ID:
        offset = address_id - HCAddressing.BASE_ID
        level = (offset // 0x100) + 1
        position = offset % 0x100
        
        if position <= HCAddressing.F_POSITIONS:
            return f"E{level}F{position}"
        else:
            o_position = position - HCAddressing.F_POSITIONS
            return f"E{level}O{o_position}"
    else:
        raise ValueError("Unknown address ID")