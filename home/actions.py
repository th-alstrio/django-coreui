# home/actions.py
from dataclasses import dataclass

@dataclass(frozen=True)
class Action:
    slug: str
    label: str

# the selectable targets
HORIZONTALS = ["E1F", "E1O", "E2F", "E2O"]
VERTICALS   = ["1", "2", "3"]

# actions that render as buttons
MODULE_ACTIONS = {
    "cycle": [
        {"slug": "step",  "label": "Step",  "fields": []},
        {"slug": "elevator", "label": "Elevator", "fields": []},
        {"slug": "prepare", "label": "Prepare", "fields": []},
        {"slug": "measure", "label": "Measure", "fields": []},

    ],
    "horizontal": [
        # Movement profile actions
        {"slug": "movement_home", "label": "Movement Home", "fields": []},
        {"slug": "movement_for",  "label": "Movement For",  "fields": []},
        {"slug": "movement_back", "label": "Movement Back", "fields": []},
        {"slug": "movement_safe",  "label": "Movement Safe",  "fields": []},
        {
            "slug": "movement_moverelative",
            "label": "Movement Relative",
            "fields": [
                {"name": "angle relative", "label": "°", "type": "integer",
                 "min": 0, "max": 360, "step": 0.1, "required": True}
            ]
        },
        # Tray actions
        {"slug": "tray_open",  "label": "Tray Open",  "fields": []},
        {"slug": "tray_close", "label": "Tray Close", "fields": []},
        {"slug": "tray_safe", "label": "Tray Safe", "fields": []},
        {
            "slug": "tray_moveto",
            "label": "Tray MoveTo",
            "fields": [  # single inline number input
                {"name": "angle", "label": "deg", "type": "number",
                 "min": 0, "max": 95, "step": 0.1, "required": True}
            ]
        },
        # Holding profile actions
        {"slug": "holding_open", "label": "Holding Open", "fields": []},
        {"slug": "holding_close",  "label": "Holding Close",  "fields": []},
        {
            "slug": "holding_moveto",
            "label": "Holding MoveTo",
            "fields": [
                {"name": "angle", "label": "°", "type": "integer",
                 "min": 0, "max": 90, "step": 1, "required": True}
            ]
        },
        # Heater actions
        {"slug": "heater_on",  "label": "Heater ON",  "fields": []},
        {"slug": "heater_off", "label": "Heater OFF", "fields": []},
        {"slug": "get_temperature", "label": "Get Temperatures", "fields": []},
        # LED actions
        {"slug": "led_on",  "label": "LED ON",  "fields": []},
        {"slug": "led_off", "label": "LED OFF", "fields": []},
        {
            "slug": "led_dimm",
            "label": "LED %",
            "fields": [
                {"name": "brightness", "label": "%", "type": "integer",
                 "min": 0, "max": 100, "step": 1, "required": True}
            ]
        },
        # Measurement actions
        {"slug": "measure_red",  "label": "Measure Red",  "fields": []},
        {"slug": "measure_green", "label": "Measure Green", "fields": []},
        {"slug": "measure_cycle",  "label": "MeasureCycle",  "fields": []},
        {"slug": "get_measurement", "label": "Get Measurements", "fields": []},
    ],
    "vertical": [
        {"slug": "home", "label": "Home", "fields": []},
        {"slug": "raise", "label": "Raise", "fields": []},
        {"slug": "lower", "label": "Lower", "fields": []},
        {"slug": "safety", "label": "Safety", "fields": []},
        {
            "slug": "move",
            "label": "Move",
            "fields": [
                {"name": "position", "label": "deg", "type": "integer",
                 "min": 0, "max": 60, "step": 0.1, "required": True}
            ]
        },
    ],
}

HORIZONTALS = ["E1F","E1O","E2F","E2O"]
VERTICALS   = ["1","2","3"]
