"""Smart Clinic & ER Triage Flow Optimizer - Flask application.

EDUCATIONAL PROTOTYPE ONLY. Never use it to make real medical decisions.
"""
import math
import os
from datetime import datetime

from flask import Flask, g, jsonify, render_template, request

import database
from services import allocation, triage, wait_time
from services.priorities import PRIORITIES

# field: (label, type, minimum, maximum)
NUMBER_FIELDS = {
    "age": ("Age", int, 0, 120),
    "pain_level": ("Pain level", int, 1, 10),
    "temperature": ("Body temperature", float, 25, 45),
    "heart_rate": ("Heart rate", int, 20, 300),
    "spo2": ("Oxygen saturation", int, 40, 100),
}


class ApiError(Exception):
    """An error whose message is safe to show to the user."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def validate_patient(data):
    """Check the registration form and return clean values."""
    clean, errors = {}, []
    for field, label, limit in (("name", "Patient name", 80), ("symptoms", "Main symptoms", 500)):
        value = str(data.get(field) or "").strip()
        if not value or len(value) > limit:
            errors.append(f"{label} is required (up to {limit} characters).")
        clean[field] = value
    clean["gender"] = data.get("gender")
    if clean["gender"] not in ("Female", "Male"):
        errors.append("Please select a gender.")
    for field, (label, kind, low, high) in NUMBER_FIELDS.items():
        try:
            number = float(data.get(field))
            if not math.isfinite(number) or not low <= number <= high:
                raise ValueError
            if kind is int and not number.is_integer():
                raise ValueError
            clean[field] = int(number) if kind is int else round(number, 1)
        except (TypeError, ValueError):
            whole = "a whole number" if kind is int else "a number"
            errors.append(f"{label} must be {whole} from {low} to {high}.")
    if errors:
        raise ApiError(" ".join(errors))
    return clean


def minutes_since(timestamp):
    return (datetime.now() - datetime.fromisoformat(timestamp)).total_seconds() / 60


def load_state(db):
    """Read everything the screens need, with the queue sorted and waits estimated."""
    doctors = [dict(row) for row in db.execute("SELECT * FROM doctors ORDER BY id")]
    patients = [dict(row) for row in db.execute(
        """SELECT p.*, d.name AS doctor_name FROM patients p
           LEFT JOIN doctors d ON d.id = p.doctor_id""")]

    for p in patients:
        p["priority_label"] = PRIORITIES[p["priority"]]["label"]
        p["suggested_label"] = PRIORITIES[p["suggested_priority"]]["label"]
        p["estimated_wait"] = None
        p["suggested_doctor_id"] = None

    for d in doctors:
        d["current_patient"] = next(
            (p["name"] for p in patients
             if p["doctor_id"] == d["id"] and p["status"] == "in_treatment"), None)

    # Urgency first, then arrival time.
    waiting = sorted((p for p in patients if p["status"] == "waiting"),
                     key=lambda p: (PRIORITIES[p["priority"]]["rank"], p["arrival_time"], p["id"]))
    treating = sorted((p for p in patients if p["status"] == "in_treatment"),
                      key=lambda p: p["treatment_start"])
    completed = sorted((p for p in patients if p["status"] == "completed"),
                       key=lambda p: p["completed_time"], reverse=True)

    free = [d for d in doctors if d["available"]]
    # Time left for each busy doctor (at least 5 minutes while still treating).
    remaining = [max(5, round(PRIORITIES[p["priority"]]["minutes"] - minutes_since(p["treatment_start"])))
                 for p in treating]
    waits = wait_time.estimate_waits(waiting, len(free), remaining)

    top_rank = PRIORITIES[waiting[0]["priority"]]["rank"] if waiting else None
    for p in waiting:
        p["estimated_wait"] = waits[p["id"]]
        # Only the most urgent waiting level may be called in.
        p["can_start"] = bool(free) and PRIORITIES[p["priority"]]["rank"] == top_rank
        p["suggested_doctor_id"] = allocation.suggest_doctor(p, free)

    return doctors, waiting, treating, completed


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DATABASE"] = db_path or os.path.join(app.root_path, "clinic.db")
    database.init_db(app.config["DATABASE"])

    def get_db():
        if "db" not in g:
            g.db = database.connect(app.config["DATABASE"])
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        db = g.pop("db", None)
        if db:
            db.close()

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return jsonify(error=error.message), error.status

    def json_body():
        # Requiring JSON also stops other websites from posting forms to this app.
        data = request.get_json(silent=True) if request.is_json else None
        if not isinstance(data, dict):
            raise ApiError("A JSON request body is required.")
        return data

    def find(db, table, row_id):
        # "table" is always a fixed string from this file, never user input.
        row = db.execute(f"SELECT * FROM {table} WHERE id=?", (row_id,)).fetchone()
        if row is None:
            raise ApiError("Record not found.", 404)
        return row

    # ---------- Pages ----------
    @app.get("/")
    def dashboard():
        return render_template("dashboard.html", page="dashboard", title="Dashboard")

    @app.get("/register")
    def register():
        return render_template("register.html", page="register", title="Register patient")

    @app.get("/queue")
    def queue():
        return render_template("queue.html", page="queue", title="Waiting queue")

    @app.get("/doctors")
    def doctors_page():
        return render_template("doctors.html", page="doctors", title="Doctors")

    # ---------- API ----------
    @app.get("/api/state")
    def api_state():
        doctors, waiting, treating, completed = load_state(get_db())
        active = waiting + treating
        estimates = [p["estimated_wait"] for p in waiting if p["estimated_wait"] is not None]
        stats = {
            "total": len(active) + len(completed),
            "waiting": len(waiting),
            "critical": sum(p["priority"] == "red" for p in active),
            "treating": len(treating),
            "average_wait": round(sum(estimates) / len(estimates)) if estimates else None,
            "available_doctors": sum(d["available"] for d in doctors),
            "by_priority": {k: sum(p["priority"] == k for p in active) for k in PRIORITIES},
        }
        return jsonify(stats=stats, doctors=doctors, waiting=waiting,
                       treating=treating, completed=completed)

    @app.post("/api/patients")
    def register_patient():
        patient = validate_patient(json_body())
        priority, explanation = triage.classify(patient)
        patient.update(arrival_time=database.now(), suggested_priority=priority,
                       priority=priority, explanation=explanation)
        columns = ", ".join(patient)  # fixed keys built above
        marks = ", ".join("?" * len(patient))
        db = get_db()
        with db:
            new_id = db.execute(f"INSERT INTO patients ({columns}) VALUES ({marks})",
                                list(patient.values())).lastrowid
        return jsonify(id=new_id, priority=priority, priority_label=PRIORITIES[priority]["label"],
                       explanation=explanation, engine=triage.ENGINE_NAME,
                       arrival_time=patient["arrival_time"]), 201

    @app.post("/api/patients/<int:patient_id>/review")
    def review_priority(patient_id):
        """Medical staff confirm or change the suggested priority."""
        priority = json_body().get("priority")
        if priority not in PRIORITIES:
            raise ApiError("Unknown priority level.")
        db = get_db()
        with db:
            if find(db, "patients", patient_id)["status"] == "completed":
                raise ApiError("This visit is already completed.", 409)
            db.execute("UPDATE patients SET priority=?, reviewed=1 WHERE id=?",
                       (priority, patient_id))
        return jsonify(ok=True)

    @app.post("/api/patients/<int:patient_id>/start")
    def start_treatment(patient_id):
        doctor_id = json_body().get("doctor_id")
        if type(doctor_id) is not int:
            raise ApiError("Please choose a doctor.")
        db = get_db()
        with db:
            db.execute("BEGIN IMMEDIATE")  # two clicks cannot take the same doctor
            patient = find(db, "patients", patient_id)
            doctor = find(db, "doctors", doctor_id)
            if patient["status"] != "waiting":
                raise ApiError("This patient is no longer waiting.", 409)
            if not doctor["available"]:
                raise ApiError(f"{doctor['name']} is busy.", 409)
            rank = PRIORITIES[patient["priority"]]["rank"]
            waiting = db.execute("SELECT priority FROM patients WHERE status='waiting'")
            if any(PRIORITIES[row["priority"]]["rank"] < rank for row in waiting):
                raise ApiError("A more urgent patient is waiting and must be seen first.", 409)
            db.execute("UPDATE patients SET status='in_treatment', doctor_id=?, treatment_start=? "
                       "WHERE id=?", (doctor_id, database.now(), patient_id))
            db.execute("UPDATE doctors SET available=0 WHERE id=?", (doctor_id,))
        return jsonify(ok=True)

    @app.post("/api/patients/<int:patient_id>/complete")
    def complete_treatment(patient_id):
        json_body()
        db = get_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            patient = find(db, "patients", patient_id)
            if patient["status"] != "in_treatment":
                raise ApiError("Only a patient in treatment can be completed.", 409)
            db.execute("UPDATE patients SET status='completed', completed_time=? WHERE id=?",
                       (database.now(), patient_id))
            db.execute("UPDATE doctors SET available=1 WHERE id=?", (patient["doctor_id"],))
        return jsonify(ok=True)

    @app.post("/api/doctors/<int:doctor_id>/availability")
    def set_availability(doctor_id):
        available = json_body().get("available")
        if type(available) is not bool:
            raise ApiError("'available' must be true or false.")
        db = get_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            doctor = find(db, "doctors", doctor_id)
            treating = db.execute("SELECT 1 FROM patients WHERE doctor_id=? AND status='in_treatment'",
                                  (doctor_id,)).fetchone()
            if available and treating:
                raise ApiError(f"{doctor['name']} is treating a patient. "
                               "Complete that treatment first.", 409)
            db.execute("UPDATE doctors SET available=? WHERE id=?", (int(available), doctor_id))
        return jsonify(ok=True)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
