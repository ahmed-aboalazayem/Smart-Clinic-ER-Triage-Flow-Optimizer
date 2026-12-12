# Smart Clinic & ER Triage Flow Optimizer

> **Educational prototype only.** This is not a medical device and must never be used to make
> real medical decisions. The triage rules and waiting times are invented simulations that no
> clinician has validated. Use fictional patients only.

## Install and run

You need Python 3.9 or newer. Open a terminal in this folder.

**Windows**

    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python app.py

**macOS / Linux**

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python app.py

Then open <http://127.0.0.1:5000>. Stop the server with Ctrl+C.

Installing Flask needs internet once. Bootstrap and Chart.js are included, so the pages work offline.

- **Port 5000 already in use** (common on macOS): run `PORT=5050 .venv/bin/python app.py`
  and open port 5050.
- **Reset the sample data:** stop the server, delete `clinic.db`, and start again.
  Do this before a presentation so arrival times are recent.

## Demo script (the patient journey)

1. **Dashboard:** show the counts, the chart and the critical-patient banner.
2. **Register patient:** age 50, symptoms `chest pain`, pain 7, temperature 37, heart rate 105,
   SpO2 95. The suggestion is **Orange**.
3. **Waiting queue:** open **Details**, then confirm or change the priority (staff review).
4. Click **Start treatment** on the top patient and choose a doctor. Lower levels stay locked
   until the more urgent patients have been called.
5. Click **Complete**. The doctor becomes available again.
6. **Doctors:** change a doctor's availability. Refresh the page to show that it was saved.

## How triage works

Every matching rule suggests a level, and the most urgent one wins (`services/triage.py`).

| Level | Examples of what triggers it |
|---|---|
| Red | SpO2 below 90, extreme temperature or heart rate, "cannot breathe", "unconscious", "seizure" |
| Orange | SpO2 90-92, temperature 39.5 or higher, pain 8-10, "chest pain", "stroke" |
| Yellow | SpO2 93-94, fever of 38 or higher, pain 5-7, "vomiting", "fracture", "dizziness" |
| Green | Temperature 37.5-37.9, pain 3-4, "cough", "sprain", or symptoms the rules do not recognise |
| Blue | Only routine requests ("prescription", "check-up") with normal measurements and pain 1-2 |

Heart-rate limits change with age.

**Limitations:** keyword matching is English only, does not understand context or spelling
mistakes, and handles only simple negation ("no chest pain"). This is why every result needs
staff review.

## Queue and waiting time

- Order: urgency first, then arrival time.
- Staff cannot start a patient while a more urgent one is waiting.
- A patient already being treated is not interrupted by a new critical case.
- The estimate places waiting patients, in queue order, with whichever doctor is free soonest.
  Assumed treatment times: Red 45, Orange 30, Yellow 20, Green 15, Blue 10 minutes.
- A doctor marked Busy without a patient (for example on a break) is not counted.

## Project files

    app.py                  Flask pages, API routes, input checks
    database.py             SQLite tables and fictional sample data
    services/priorities.py  The five urgency levels
    services/triage.py      Rule-based triage        <- future ML classifier
    services/wait_time.py   Waiting-time simulation  <- future ML prediction
    services/allocation.py  Doctor suggestion        <- future optimisation algorithm
    templates/              HTML pages (Bootstrap 5)
    static/                 CSS, JavaScript, Bootstrap and Chart.js
    tests/test_app.py       Automated tests

## API

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/state` | Statistics, doctors and queues |
| POST | `/api/patients` | Register and triage a patient |
| POST | `/api/patients/<id>/review` | Staff sets the priority: `{"priority": "red"}` |
| POST | `/api/patients/<id>/start` | Start treatment: `{"doctor_id": 1}` |
| POST | `/api/patients/<id>/complete` | Complete treatment: `{}` |
| POST | `/api/doctors/<id>/availability` | `{"available": true}` |

## Adding real AI later

1. **Triage classifier:** replace the body of `classify(patient)`; keep returning
   `(priority, explanation)` and update `ENGINE_NAME`. Keep the staff review step, and compare
   `suggested_priority` with `priority` to see how often staff disagree. Consider keeping the
   critical vital-sign rules as a safety net, so a model can never rank those cases lower.
2. **Waiting-time model:** replace `estimate_waits()`; keep returning `{patient_id: minutes}`.
3. **Doctor and room allocation:** replace `suggest_doctor()`. Rooms are not modelled yet, so
   they need a new table.

## Tests

    .venv/bin/python -m pip install pytest
    .venv/bin/python -m pytest

On Windows, use `.venv\Scripts\python` instead.

## Not included

There is no login, encryption or audit log, and the server is for local use only.
Do not put it on a network or enter real patient data.
