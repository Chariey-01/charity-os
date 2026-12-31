"""Pure tests for the night-before scheduler. No database."""

from scheduling.adaptive import one_weekly_outing, propose_day


def block(id, start, duration, fixed=False, priority=0, title=""):
    return {
        "id": id,
        "title": title or id,
        "start_minute": start,
        "duration_minutes": duration,
        "fixed": fixed,
        "priority": priority,
    }


def test_fixed_appointment_is_not_moved_when_a_task_is_added():
    proposal = propose_day(
        [
            block("interview", 10 * 60, 60, fixed=True, title="Interview"),
            block("reading", 10 * 60, 45, priority=1, title="Reading"),
        ]
    )
    interview = proposal["fixed"][0]
    assert interview["start_minute"] == 10 * 60
    assert proposal["moves"][0]["id"] == "reading"
    assert proposal["moves"][0]["to_minute"] != 10 * 60
    assert all(item["id"] != "interview" for item in proposal["moves"])


def test_overlapping_fixed_commitments_are_reported_not_deleted():
    proposal = propose_day(
        [
            block("a", 9 * 60, 90, fixed=True),
            block("b", 10 * 60, 30, fixed=True),
        ]
    )
    assert proposal["conflicts"]
    assert {item["kind"] for item in proposal["conflicts"]} == {"fixed_overlap"}
    assert proposal["moves"] == []
    assert len(proposal["fixed"]) == 2


def test_optional_activity_is_not_marked_complete_or_failed():
    proposal = propose_day([block("stretch", 21 * 60, 20, priority=0)])
    assert "status" not in proposal
    assert proposal["unscheduled"] == []
    assert proposal["accepted"] is False


def test_overloaded_day_leaves_the_activity_unscheduled():
    proposal = propose_day(
        [block("deep", 6 * 60, 20 * 60, priority=5, title="Too long")],
        day_start=6 * 60,
        day_end=22 * 60,
    )
    assert proposal["unscheduled"][0]["id"] == "deep"
    assert proposal["placed"] == []


def test_higher_priority_flexible_task_is_placed_first():
    proposal = propose_day(
        [
            block("low", 9 * 60, 60, priority=1),
            block("high", 9 * 60, 60, priority=9),
            block("meeting", 9 * 60, 60, fixed=True),
        ]
    )
    placed = {item["id"]: item["start_minute"] for item in proposal["placed"]}
    assert placed["high"] < placed["low"]


def test_one_weekend_outing_not_two():
    sunday = one_weekly_outing(weekday=6, activity="Coffee at Java", location="Java")
    saturday = one_weekly_outing(weekday=5, activity="Coffee at Java", location="Java")
    assert sunday["weekday"] != saturday["weekday"]
    assert sunday["counts_as_failure_if_skipped"] is False
    assert sunday["optional"] is True
