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
    "horizontal": [
        Action("home",  "Home"),
        Action("open_heater",  "Open Heater"),
        Action("close_heater", "Close Heater"),
        Action("led_on",  "LED ON"),
        Action("led_off", "LED OFF"),
    ],
    "vertical": [
        Action("home",  "Home"),
        Action("raise", "Raise"),
        Action("lower", "Lower"),
        Action("safety", "Safety"),
    ],
}
