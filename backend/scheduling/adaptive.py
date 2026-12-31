"""Deterministic day planner.

Proposals only. Nothing here writes the database, marks work complete, or
deletes an activity. The caller shows the proposal and applies it only after
the user accepts.
"""

from __future__ import annotations

from copy import deepcopy

DEFAULT_DAY_START = 6 * 60
DEFAULT_DAY_END = 22 * 60
DEFAULT_BUFFER = 10


def _interval(block):
    start = int(block["start_minute"])
    return start, start + int(block["duration_minutes"])


def _overlaps(a, b):
    return a[0] < b[1] and b[0] < a[1]


def _fits(start, duration, occupied, window):
    end = start + duration
    if start < window[0] or end > window[1]:
        return False
    slot = (start, end)
    return not any(_overlaps(slot, taken) for taken in occupied)


def propose_day(
    blocks,
    *,
    day_start=DEFAULT_DAY_START,
    day_end=DEFAULT_DAY_END,
    buffer_minutes=DEFAULT_BUFFER,
):
    """Return a proposal for one local day.

    Each block needs id, title, start_minute, duration_minutes, and fixed.
    Optional: priority (higher is scheduled first). The engine never marks
    an activity complete, skipped, or failed.
    """
    if day_end <= day_start:
        raise ValueError("day_end must be after day_start")
    source = deepcopy(list(blocks))
    window = (int(day_start), int(day_end))
    buffer_minutes = int(buffer_minutes)

    fixed = [block for block in source if block.get("fixed")]
    flexible = [block for block in source if not block.get("fixed")]
    flexible.sort(
        key=lambda block: (
            -int(block.get("priority") or 0),
            int(block["start_minute"]),
            str(block["id"]),
        )
    )

    conflicts = []
    occupied = []
    for block in fixed:
        slot = _interval(block)
        clash = [
            other["id"]
            for other in fixed
            if other["id"] != block["id"]
            and _overlaps(slot, _interval(other))
            and str(other["id"]) < str(block["id"])
        ]
        if slot[0] < window[0] or slot[1] > window[1]:
            conflicts.append(
                {
                    "id": block["id"],
                    "kind": "outside_window",
                    "reason": "Fixed commitment sits outside the planning window and was left unchanged.",
                }
            )
        if clash:
            conflicts.append(
                {
                    "id": block["id"],
                    "kind": "fixed_overlap",
                    "with": clash,
                    "reason": "Two fixed commitments overlap. Neither was moved.",
                }
            )
        occupied.append(slot)

    placed = []
    unscheduled = []
    moves = []
    for block in flexible:
        duration = int(block["duration_minutes"])
        preferred = int(block["start_minute"])
        chosen = None
        if _fits(preferred, duration, occupied, window):
            chosen = preferred
        else:
            cursor = window[0]
            while cursor + duration <= window[1]:
                if _fits(cursor, duration, occupied, window):
                    chosen = cursor
                    break
                cursor += 5
        if chosen is None:
            unscheduled.append(
                {
                    "id": block["id"],
                    "title": block.get("title", ""),
                    "reason": "No open slot long enough remains in the planning window.",
                }
            )
            continue
        occupied.append((chosen, chosen + duration))
        if buffer_minutes and chosen + duration + buffer_minutes <= window[1]:
            occupied.append((chosen + duration, chosen + duration + buffer_minutes))
        if chosen != preferred:
            moves.append(
                {
                    "id": block["id"],
                    "title": block.get("title", ""),
                    "from_minute": preferred,
                    "to_minute": chosen,
                    "duration_minutes": duration,
                    "reason": "Moved into the earliest open slot that fits. Fixed commitments were not moved.",
                }
            )
        placed.append({**block, "start_minute": chosen})

    return {
        "accepted": False,
        "window": {"start_minute": window[0], "end_minute": window[1]},
        "placed": placed,
        "fixed": [{**block} for block in fixed],
        "moves": moves,
        "conflicts": conflicts,
        "unscheduled": unscheduled,
    }


def one_weekly_outing(
    *, weekday, activity, location="", budget=None, duration_minutes=120
):
    """One reward outing. weekday 0 is Monday; Sunday is 6.

    Skipping it is not a failure.
    """
    if weekday not in range(7):
        raise ValueError("weekday must be 0..6")
    return {
        "kind": "weekly_reward",
        "weekday": weekday,
        "title": activity,
        "location": location,
        "budget": budget,
        "duration_minutes": int(duration_minutes),
        "fixed": False,
        "optional": True,
        "counts_as_failure_if_skipped": False,
    }
