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
        Action("open",  "Open"),
        Action("close", "Close"),
        Action("home",  "Home"),
    ],
    "vertical": [
        Action("raise", "Raise"),
        Action("lower", "Lower"),
        Action("home",  "Home"),
    ],
}
