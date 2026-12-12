"""SIMULATED waiting-time estimate. Not clinically validated.

A real prediction model can replace estimate_waits() later: it receives the
sorted queue and returns {patient_id: minutes}.
"""
import heapq

from .priorities import PRIORITIES


def estimate_waits(queue, available_doctors, busy_remaining):
    """Simulate doctors taking patients one by one in queue order.

    queue             -- waiting patients, already sorted (most urgent first)
    available_doctors -- number of doctors free right now
    busy_remaining    -- minutes left for each doctor currently treating someone

    Because patients are placed in queue order, a less urgent patient can never
    push back the estimate of a more urgent one.
    Returns None for a patient when no doctor is on duty.
    """
    free_at = [0] * available_doctors + list(busy_remaining)
    heapq.heapify(free_at)
    waits = {}
    for patient in queue:
        if not free_at:
            waits[patient["id"]] = None
            continue
        start = heapq.heappop(free_at)
        waits[patient["id"]] = start
        heapq.heappush(free_at, start + PRIORITIES[patient["priority"]]["minutes"])
    return waits
