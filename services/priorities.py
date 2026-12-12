"""The five urgency levels. rank 1 is the most urgent."""

PRIORITIES = {
    "red":    {"rank": 1, "label": "Red - Critical",    "minutes": 45},
    "orange": {"rank": 2, "label": "Orange - High",     "minutes": 30},
    "yellow": {"rank": 3, "label": "Yellow - Moderate", "minutes": 20},
    "green":  {"rank": 4, "label": "Green - Low",       "minutes": 15},
    "blue":   {"rank": 5, "label": "Blue - Non-urgent", "minutes": 10},
}
# "minutes" is an invented average treatment time, used only by the wait simulation.
