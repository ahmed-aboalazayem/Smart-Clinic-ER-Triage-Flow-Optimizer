"""Rule-based triage SIMULATION. This is not machine learning and not medically validated.

To use a real model later, replace the body of classify() and keep its
input (a patient dict) and output (priority, reasons).
"""
import re

from .priorities import PRIORITIES

ENGINE_NAME = "Rule-based simulation v1 (not a machine learning model)"

# Phrases looked for in the symptoms text, grouped by the level they suggest.
SYMPTOM_RULES = {
    "red": ["not breathing", "cannot breathe", "can't breathe", "unconscious", "unresponsive",
            "cardiac arrest", "severe bleeding", "heavy bleeding", "seizure", "anaphylaxis", "choking"],
    "orange": ["chest pain", "chest tightness", "shortness of breath", "difficulty breathing",
               "stroke", "slurred speech", "face drooping", "head injury", "severe allergic",
               "poisoning", "overdose", "suicidal", "severe burn"],
    "yellow": ["fracture", "broken", "vomiting", "abdominal pain", "stomach pain", "dehydration",
               "deep cut", "dizziness", "fainting", "fainted", "burn"],
    "green": ["sprain", "cough", "sore throat", "fever", "rash", "headache", "ear pain",
              "minor cut", "back pain", "runny nose"],
    "blue": ["prescription", "refill", "check-up", "checkup", "follow-up", "medical certificate"],
}

# Demo heart-rate limits by age, in beats per minute:
# (red below, orange below, yellow below, yellow above, orange above, red above)
HEART_RATE_LIMITS = [
    (1,   (80, 90, 100, 160, 180, 200)),   # under 1 year
    (6,   (60, 70, 80, 140, 160, 180)),    # 1-5 years
    (12,  (50, 60, 70, 120, 140, 160)),    # 6-11 years
    (999, (40, 45, 50, 100, 120, 140)),    # 12 and older
]


def _mentions(text, phrase):
    """True if the phrase appears and is not directly negated ("no chest pain")."""
    for match in re.finditer(rf"\b{re.escape(phrase)}s?\b", text):
        if not re.search(r"\b(no|not|denies|without)\s+$", text[:match.start()]):
            return True
    return False


def _check_vitals(p):
    """Yield (level, reason) for every abnormal measurement."""
    spo2, temp, hr, pain = p["spo2"], p["temperature"], p["heart_rate"], p["pain_level"]

    if spo2 < 90:
        yield "red", f"Oxygen saturation {spo2}% is below 90%"
    elif spo2 < 93:
        yield "orange", f"Oxygen saturation {spo2}% is low (90-92%)"
    elif spo2 < 95:
        yield "yellow", f"Oxygen saturation {spo2}% is slightly low (93-94%)"

    if temp >= 41 or temp < 32:
        yield "red", f"Body temperature {temp} °C is extreme"
    elif temp >= 39.5 or temp < 35:
        yield "orange", f"Body temperature {temp} °C is very abnormal"
    elif temp >= 38:
        # Fever in a baby is treated as more urgent.
        yield ("orange" if p["age"] < 1 else "yellow"), f"Body temperature {temp} °C indicates fever"
    elif temp >= 37.5:
        yield "green", f"Body temperature {temp} °C is slightly raised"

    limits = next(values for max_age, values in HEART_RATE_LIMITS if p["age"] < max_age)
    red_lo, orange_lo, yellow_lo, yellow_hi, orange_hi, red_hi = limits
    if hr < red_lo or hr > red_hi:
        yield "red", f"Heart rate {hr} bpm is dangerously abnormal for this age"
    elif hr < orange_lo or hr > orange_hi:
        yield "orange", f"Heart rate {hr} bpm is very abnormal for this age"
    elif hr < yellow_lo or hr > yellow_hi:
        yield "yellow", f"Heart rate {hr} bpm is outside the usual range for this age"

    if pain >= 8:
        yield "orange", f"Severe pain ({pain}/10)"
    elif pain >= 5:
        yield "yellow", f"Moderate pain ({pain}/10)"
    elif pain >= 3:
        yield "green", f"Mild pain ({pain}/10)"


def classify(patient):
    """Return (priority_key, explanation). The most urgent matching rule wins."""
    text = patient["symptoms"].lower().replace("’", "'")
    findings = list(_check_vitals(patient))
    recognised = False

    for level, phrases in SYMPTOM_RULES.items():
        for phrase in phrases:
            if _mentions(text, phrase):
                findings.append((level, f'Symptoms mention "{phrase}"'))
                recognised = True

    # Unknown wording must never be treated as "non-urgent".
    if not recognised:
        findings.append(("green", "Symptoms were not recognised by the demo rules, "
                                  "so staff should assess them"))

    priority = min((level for level, _ in findings), key=lambda k: PRIORITIES[k]["rank"])
    reasons = [reason for level, reason in findings if level == priority]
    return priority, ". ".join(reasons) + "."
