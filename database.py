"""SQLite storage: table definitions and fictional sample data."""
import sqlite3
from datetime import datetime, timedelta

from services import triage

SCHEMA = """
CREATE TABLE IF NOT EXISTS doctors (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL,
    specialty TEXT NOT NULL,
    available INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS patients (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    name               TEXT NOT NULL,
    age                INTEGER NOT NULL,
    gender             TEXT NOT NULL,
    symptoms           TEXT NOT NULL,
    pain_level         INTEGER NOT NULL,
    temperature        REAL NOT NULL,
    heart_rate         INTEGER NOT NULL,
    spo2               INTEGER NOT NULL,
    arrival_time       TEXT NOT NULL,
    suggested_priority TEXT NOT NULL,   -- what the triage engine proposed
    priority           TEXT NOT NULL,   -- what is actually used (staff may change it)
    explanation        TEXT NOT NULL,
    reviewed           INTEGER NOT NULL DEFAULT 0,
    status             TEXT NOT NULL DEFAULT 'waiting',  -- waiting | in_treatment | completed
    doctor_id          INTEGER REFERENCES doctors(id),
    treatment_start    TEXT,
    completed_time     TEXT
);
"""

DOCTORS = [
    ("Dr. Lina Haddad", "Emergency Medicine"),
    ("Dr. Omar Farouk", "Cardiology"),
    ("Dr. Sara Nabil", "Pediatrics"),
    ("Dr. Karim Adel", "Orthopedics"),
    ("Dr. Mona Selim", "Neurology"),
]

# name, age, gender, symptoms, pain, temperature, heart rate, SpO2, minutes since arrival
PATIENTS = [
    ("Hassan Demo",  67, "Male",   "Chest pain and sweating",               8, 37.0, 118, 91, 50),
    ("Nour Sample",  29, "Female", "Severe allergic reaction, cannot breathe", 6, 37.2, 132, 87, 6),
    ("Youssef Test", 8,  "Male",   "High fever and cough",                  4, 39.6, 128, 96, 35),
    ("Mariam Mock",  45, "Female", "Abdominal pain and vomiting",           6, 37.8, 96, 97, 40),
    ("Ahmed Example", 33, "Male",  "Twisted ankle, possible sprain",        4, 36.8, 82, 99, 55),
    ("Salma Fiction", 24, "Female", "Sore throat and runny nose",           2, 37.6, 78, 98, 30),
    ("Tarek Placeholder", 52, "Male", "Prescription refill",                1, 36.7, 74, 98, 65),
    ("Dina Imaginary", 71, "Female", "Dizziness and fainting",              3, 36.5, 104, 94, 20),
    ("Ramy Pretend", 19, "Male",   "Deep cut on hand",                      5, 36.9, 90, 99, 45),
    ("Heba Specimen", 38, "Female", "Follow-up check-up",                   1, 36.6, 70, 99, 90),
]


def connect(path):
    """Open a connection whose rows behave like dictionaries."""
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def now():
    """Current local time as text, e.g. 2026-01-31T14:05:00."""
    return datetime.now().isoformat(timespec="seconds")


def init_db(path):
    """Create the tables and, if the database is empty, add the sample data."""
    con = connect(path)
    with con:
        con.executescript(SCHEMA)
        if con.execute("SELECT COUNT(*) FROM doctors").fetchone()[0] == 0:
            _seed(con)
    con.close()


def _seed(con):
    con.executemany("INSERT INTO doctors (name, specialty) VALUES (?, ?)", DOCTORS)
    current = datetime.now()

    def ago(minutes):
        return (current - timedelta(minutes=minutes)).isoformat(timespec="seconds")

    for name, age, gender, symptoms, pain, temp, hr, spo2, minutes in PATIENTS:
        priority, explanation = triage.classify(dict(
            age=age, symptoms=symptoms, pain_level=pain,
            temperature=temp, heart_rate=hr, spo2=spo2))
        con.execute(
            """INSERT INTO patients (name, age, gender, symptoms, pain_level, temperature,
               heart_rate, spo2, arrival_time, suggested_priority, priority, explanation)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (name, age, gender, symptoms, pain, temp, hr, spo2, ago(minutes),
             priority, priority, explanation))

    # Show every stage of the journey: two in treatment, one completed.
    for patient, doctor, minutes in (("Hassan Demo", 2, 15), ("Ramy Pretend", 4, 10)):
        con.execute("UPDATE patients SET status='in_treatment', doctor_id=?, treatment_start=? "
                    "WHERE name=?", (doctor, ago(minutes), patient))
        con.execute("UPDATE doctors SET available=0 WHERE id=?", (doctor,))
    con.execute("UPDATE patients SET status='completed', doctor_id=1, treatment_start=?, "
                "completed_time=?, reviewed=1 WHERE name='Heba Specimen'", (ago(80), ago(68)))
    con.execute("UPDATE doctors SET available=0 WHERE id=5")  # e.g. on a break
