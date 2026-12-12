"""Doctor suggestion. A placeholder for a future doctor/room optimisation algorithm."""

SPECIALTY_KEYWORDS = {
    "Cardiology": ["chest", "heart", "palpitation"],
    "Pediatrics": [],  # chosen by age, see below
    "Orthopedics": ["fracture", "broken", "sprain", "back pain", "ankle", "wrist"],
    "Neurology": ["stroke", "seizure", "slurred", "headache", "dizziness"],
}


def suggest_doctor(patient, available_doctors):
    """Pick a matching specialist if one is free, otherwise the first free doctor."""
    if not available_doctors:
        return None
    text = patient["symptoms"].lower()
    wanted = ["Pediatrics"] if patient["age"] < 14 else []
    wanted += [name for name, words in SPECIALTY_KEYWORDS.items() if any(w in text for w in words)]
    wanted.append("Emergency Medicine")
    for specialty in wanted:
        for doctor in available_doctors:
            if doctor["specialty"] == specialty:
                return doctor["id"]
    return available_doctors[0]["id"]
