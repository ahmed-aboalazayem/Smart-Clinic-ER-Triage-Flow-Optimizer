"""Run with:  python -m pytest"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app  # noqa: E402
from services import triage  # noqa: E402

NORMAL = dict(name="Test Person", age=30, gender="Female", symptoms="follow-up visit",
              pain_level=1, temperature=36.8, heart_rate=75, spo2=99)


@pytest.fixture
def client(tmp_path):
    return create_app(str(tmp_path / "test.db")).test_client()


def state(client):
    return client.get("/api/state").get_json()


@pytest.mark.parametrize("changes,expected", [
    ({}, "blue"),
    ({"spo2": 89}, "red"),
    ({"symptoms": "chest pain"}, "orange"),
    ({"temperature": 38.2}, "yellow"),
    ({"symptoms": "mild cough"}, "green"),
    ({"symptoms": "something unusual"}, "green"),
    ({"symptoms": "follow-up, no chest pain"}, "blue"),
    ({"symptoms": "seizures"}, "red"),
    ({"age": 0, "heart_rate": 140}, "blue"),
])
def test_triage_rules(changes, expected):
    assert triage.classify({**NORMAL, **changes})[0] == expected


def test_full_patient_journey(client):
    before = state(client)["stats"]["total"]
    new = client.post("/api/patients", json={**NORMAL, "spo2": 85}).get_json()
    assert new["priority"] == "red"
    data = state(client)
    assert data["stats"]["total"] == before + 1

    doctor = next(d["id"] for d in data["doctors"] if d["available"])
    url = f"/api/patients/{new['id']}"
    # Another critical patient arrived earlier, so both are the same level and either may start.
    assert client.post(url + "/start", json={"doctor_id": doctor}).status_code == 200
    assert client.post(url + "/complete", json={}).status_code == 200
    data = state(client)
    assert any(p["id"] == new["id"] for p in data["completed"])
    assert next(d for d in data["doctors"] if d["id"] == doctor)["available"]


def test_queue_order_and_urgent_first_rule(client):
    data = state(client)
    ranks = ["red", "orange", "yellow", "green", "blue"]
    keys = [(ranks.index(p["priority"]), p["arrival_time"]) for p in data["waiting"]]
    assert keys == sorted(keys)
    waits = [p["estimated_wait"] for p in data["waiting"]]
    assert waits == sorted(waits)
    doctor = next(d["id"] for d in data["doctors"] if d["available"])
    lowest = data["waiting"][-1]["id"]
    response = client.post(f"/api/patients/{lowest}/start", json={"doctor_id": doctor})
    assert response.status_code == 409


def test_new_low_priority_patient_does_not_delay_others(client):
    before = {p["id"]: p["estimated_wait"] for p in state(client)["waiting"]}
    client.post("/api/patients", json=NORMAL)
    after = {p["id"]: p["estimated_wait"] for p in state(client)["waiting"]}
    assert all(after[i] == wait for i, wait in before.items())


def test_bad_input_is_rejected(client):
    for bad in ({"name": ""}, {"pain_level": 11}, {"temperature": "nan"}, {"spo2": "abc"}):
        assert client.post("/api/patients", json={**NORMAL, **bad}).status_code == 400
    assert client.post("/api/patients", data=NORMAL).status_code == 400


def test_busy_doctor_cannot_be_freed_while_treating(client):
    doctor = state(client)["treating"][0]["doctor_id"]
    response = client.post(f"/api/doctors/{doctor}/availability", json={"available": True})
    assert response.status_code == 409


def test_data_persists_after_restart(tmp_path):
    path = str(tmp_path / "persist.db")
    create_app(path).test_client().post("/api/patients", json=NORMAL)
    assert state(create_app(path).test_client())["stats"]["total"] == 11
