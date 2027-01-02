"""User-facing errors for database constraints (Phase 0B, B3).

Serializers validate every model constraint before saving (see
OwnedModelSerializer), and the exception handler maps any IntegrityError that
still slips through (a race between two requests) with the same table. The API
therefore answers a field error or a 409, never a 500, and its rules are
exactly the database's.
"""

NON_FIELD = "non_field_errors"

# constraint name -> (field, message)
MESSAGES = {
    "community_invite_uses_within_max": (NON_FIELD, "This invite has been used up."),
    "community_invite_max_uses_valid": ("max_uses", "Between 1 and 50 uses."),
    "community_partnership_one_open_per_email": (
        "email",
        "You already invited this person.",
    ),
    "community_partnership_not_self": ("email", "You cannot invite yourself."),
    "notifications_reminder_repeat_valid": ("repeat", "Choose once, daily or weekly."),
    "notifications_reminder_once_has_date": ("local_date", "Choose the day."),
    "notifications_delivery_once": (NON_FIELD, "This reminder was already sent."),
    "growth_vision_kind_valid": (
        "kind",
        "Choose vision, aspiration, manifestation or identity.",
    ),
    "growth_vision_horizon_valid": (
        "horizon",
        "Choose short, medium, long or lifetime.",
    ),
    "growth_vision_realised_consistent": (
        "status",
        "Realise a vision item with POST .../realise.",
    ),
    "growth_vision_target_year_valid": ("target_year", "Use a year such as 2030."),
    "growth_vision_revision_unique": (NON_FIELD, "This revision already exists."),
    "growth_goal_kind_valid": ("kind", "Choose measurable or qualitative."),
    "growth_goal_measurable_has_target": (
        "target_value",
        "A measurable goal needs a target value.",
    ),
    "growth_goal_completed_consistent": (
        "status",
        "Complete a goal with POST .../status.",
    ),
    "growth_goal_dates_valid": (
        "target_date",
        "The target date cannot be before the start date.",
    ),
    "growth_project_active_name_ci_unique": (
        "name",
        "You already have an active project with this name.",
    ),
    "growth_project_status_valid": ("status", "Choose a valid project status."),
    "growth_project_priority_valid": ("priority", "Priority must be between 0 and 3."),
    "growth_project_completed_consistent": (
        "status",
        "Complete a project with POST .../status.",
    ),
    "growth_project_color_valid": ("color", "Use a hex colour such as #1F5A44."),
    "growth_project_dates_valid": (
        "deadline",
        "The deadline cannot be before the start date.",
    ),
    "growth_milestone_one_parent": (
        "goal",
        "A milestone belongs to exactly one goal or one project.",
    ),
    "growth_milestone_completed_consistent": (
        "status",
        "Complete a milestone with POST .../status.",
    ),
    "growth_journal_kind_valid": ("kind", "Choose a valid journal entry kind."),
    "challenges_challenge_active_name_ci_unique": (
        "name",
        "You already have an active challenge with this name.",
    ),
    "challenges_challenge_one_primary_per_user": (
        "is_primary",
        "Another challenge is already your primary one. Use set-primary to switch.",
    ),
    "challenges_challenge_dates_valid": (
        "end_date",
        "The end date cannot be before the start date.",
    ),
    "challenges_challenge_status_valid": ("status", "Choose a valid status."),
    "challenges_challenge_archived_not_primary": (
        "is_primary",
        "An archived challenge cannot be primary.",
    ),
    "planning_area_health_kind_valid": (
        "health_kind",
        "Choose exercise, sleep or none.",
    ),
    "planning_area_active_name_ci_unique": (
        "name",
        "You already have an active category with this name.",
    ),
    "planning_area_user_slug_unique": (
        "slug",
        "You already have a category with this slug.",
    ),
    "planning_area_color_valid": ("color", "Use a hex colour such as #64748B."),
    "planning_area_sort_order_nonnegative": (
        "sort_order",
        "Sort order cannot be negative.",
    ),
    "planning_capacity_user_date_unique": (
        "local_date",
        "You already set your capacity for this day.",
    ),
    "planning_capacity_available_valid": (
        "available_minutes",
        "Minutes must be between 0 and 1440.",
    ),
    "planning_capacity_deep_work_valid": (
        "deep_work_minutes",
        "Minutes must be between 0 and 1440.",
    ),
    "planning_capacity_deep_lte_available": (
        "deep_work_minutes",
        "Deep-work minutes cannot exceed available minutes.",
    ),
    "planning_task_status_valid": ("status", "Unknown task status."),
    "planning_task_terminal_fields_valid": (
        "status",
        "This status does not match the task's completion dates.",
    ),
    "planning_plan_user_date_unique": (
        "local_date",
        "You already have a plan for this day.",
    ),
    "planning_item_one_current_per_task": (
        "task",
        "This task is already on a plan. Carry it over instead.",
    ),
    "planning_item_current_position_unique": (
        "position",
        "Another item already holds this position.",
    ),
    "roadmaps_node_not_self_parent": ("parent", "A node cannot be its own parent."),
    "roadmaps_prerequisite_unique": (
        "prerequisite",
        "This prerequisite is already linked.",
    ),
    "roadmaps_prerequisite_not_self": (
        "prerequisite",
        "A node cannot be its own prerequisite.",
    ),
    "roadmaps_resource_position_unique": (
        "position",
        "Another resource already holds this position.",
    ),
    "records_evidence_exactly_one_parent": (
        NON_FIELD,
        "Attach evidence to exactly one task, session, roadmap item or accomplishment.",
    ),
    "health_sleep_order_valid": ("woke_at", "Waking must come after falling asleep."),
    "health_sleep_no_overlap": (
        "started_at",
        "This overlaps a sleep you already logged.",
    ),
    "health_exercise_order_valid": ("ended_at", "The end must come after the start."),
    "health_exercise_no_overlap": (
        "started_at",
        "This overlaps exercise you already logged.",
    ),
    "health_water_user_date_unique": (
        "local_date",
        "You already logged water for this day.",
    ),
    "health_nutrition_user_date_unique": (
        "local_date",
        "You already rated nutrition for this day.",
    ),
    "health_nutrition_rating_valid": ("rating", "Choose a rating from 1 to 5."),
    "reflections_daily_user_date_unique": (
        "local_date",
        "You already wrote a reflection for this day.",
    ),
    "reflections_weekly_user_start_unique": (
        "week_start_date",
        "You already reviewed this week.",
    ),
    "reflections_revision_one_parent": (
        NON_FIELD,
        "A revision belongs to exactly one reflection or weekly review.",
    ),
    "reflections_revision_daily_version_unique": (
        "version",
        "This version is already recorded.",
    ),
    "reflections_revision_weekly_version_unique": (
        "version",
        "This version is already recorded.",
    ),
    "execution_one_open_session_per_user": (
        NON_FIELD,
        "Finish or pause your current focus session first.",
    ),
    "execution_one_open_pause_per_session": (
        NON_FIELD,
        "This session is already paused.",
    ),
    "execution_session_terminal_valid": (
        "status",
        "This status does not match the session's end.",
    ),
    # --- Completion mandate (28 Nov 2026) ---------------------------------
    "challenges_checkin_one_per_day": (
        "local_date",
        "You already checked in for this day.",
    ),
    "challenges_one_open_pause": (NON_FIELD, "This challenge is already paused."),
    "challenges_pause_dates_valid": (
        "resumed_on",
        "A pause cannot end before it starts.",
    ),
    "planning_task_repeat_valid": (
        "repeat",
        "Choose daily, chosen weekdays, weekly, monthly or yearly.",
    ),
    "planning_task_repeat_needs_due_date": (
        "due_date",
        "A repeating task needs a first due date.",
    ),
    "planning_task_repeat_interval_valid": (
        "repeat_interval",
        "Use an interval from 1 to 365.",
    ),
    "planning_task_not_own_parent": ("parent", "A task cannot be its own parent."),
    "planning_task_one_open_occurrence": (
        NON_FIELD,
        "The next occurrence of this repeating task already exists.",
    ),
    "planning_task_dependency_unique": (
        "blocked_by",
        "This task already waits for that one.",
    ),
    "planning_task_dependency_not_self": (
        "blocked_by",
        "A task cannot wait for itself.",
    ),
    "planning_weekly_plan_unique": ("week_start_date", "This week already has a plan."),
    "planning_weekly_plan_capacity_valid": (
        "capacity_hours",
        "A week has at most 168 hours.",
    ),
    "planning_weekly_outcome_closed_consistent": (
        "status",
        "Change an outcome with POST /weekly-outcomes/<id>/status.",
    ),
    "roadmaps_assessment_level_valid": ("level", "Choose a level from 0 to 4."),
    "roadmaps_assessment_score_valid": ("score", "Use a score from 0 to 100."),
    "records_evidence_attachment_matches_kind": (
        "attachment",
        "Photo and document evidence needs an upload; other kinds cannot have one.",
    ),
    "reflections_period_review_kind_valid": ("kind", "Choose a review kind."),
    "reflections_period_review_dates_valid": (
        "period_end",
        "The end must be on or after the start.",
    ),
    "reflections_period_review_subject_matches_kind": (
        "kind",
        "A goal, project or challenge review needs that record, and only that one.",
    ),
    "reflections_period_review_rating_valid": ("rating", "Rate from 1 to 5."),
    "reflections_one_review_per_period": (
        "period_start",
        "You already wrote this review. Open it to continue or revise it.",
    ),
    "growth_goal_horizon_valid": ("horizon", "Choose short, medium or long term."),
    "growth_goal_priority_valid": (
        "priority",
        "Choose a priority from 0 (low) to 3 (critical).",
    ),
    "growth_goal_review_cadence_valid": (
        "review_cadence",
        "Choose none, weekly, monthly or quarterly.",
    ),
    "growth_goal_dependency_unique": (
        "depends_on",
        "This goal already depends on that one.",
    ),
    "growth_goal_dependency_not_self": (
        "depends_on",
        "A goal cannot depend on itself.",
    ),
    "growth_project_resource_link_or_file": (
        "url",
        "Add either a link or an uploaded file.",
    ),
    "growth_project_resource_kind_valid": ("kind", "Choose a resource kind."),
    "community_group_dates_valid": (
        "end_date",
        "The end must be on or after the start.",
    ),
    "community_group_days_valid": ("days_per_week", "Choose 1 to 7 days a week."),
    "community_group_status_valid": ("status", "Use active, completed or cancelled."),
    "community_group_member_unique": (
        NON_FIELD,
        "This person is already in the group.",
    ),
    "community_group_member_identified": ("email", "Enter an email address."),
    "community_group_member_status_valid": ("status", "Unknown membership status."),
    "community_group_checkin_one_per_day": (
        "local_date",
        "You already checked in for this day.",
    ),
    "community_post_audience_matches_group": (
        "group",
        "Share with your partners or one group.",
    ),
    "community_kudos_once": (NON_FIELD, "You already gave kudos."),
    "attachments_kind_valid": ("kind", "Unknown file kind."),
    "habits_routine_active_name_ci_unique": (
        "name",
        "You already have a routine with this name.",
    ),
    "habits_routine_time_valid": (
        "time_of_day",
        "Choose morning, midday, evening or any time.",
    ),
    "habits_habit_active_name_ci_unique": (
        "name",
        "You already have a habit with this name.",
    ),
    "habits_habit_cadence_valid": (
        "cadence",
        "Choose every day, chosen days or times a week.",
    ),
    "habits_habit_measure_valid": (
        "measure",
        "Choose done or not, an amount, or minutes.",
    ),
    "habits_habit_weekly_needs_times": (
        "times_per_week",
        "How many days a week? Choose 1 to 7.",
    ),
    "habits_habit_amount_needs_target": (
        "target_value",
        "Set the amount that counts as done for a day.",
    ),
    "habits_habit_status_valid": (
        "status",
        "Pause or resume with POST .../pause or .../resume.",
    ),
    "habits_log_one_per_day": (
        "local_date",
        "This day is already logged; logging again updates it.",
    ),
    "habits_log_value_not_negative": ("value", "Use 0 or more."),
    "habits_reading_status_valid": (
        "status",
        "Choose want, reading, finished or stopped.",
    ),
    "habits_reading_rating_valid": ("rating", "Rate from 1 to 5."),
    "habits_reading_page_within_total": (
        "current_page",
        "The page cannot be past the last page.",
    ),
    "habits_reading_finished_has_date": (
        "finished_on",
        "A finished item needs the day it was finished.",
    ),
    "habits_reading_log_not_empty": ("pages", "Log pages, minutes or a note."),
    "habits_reading_log_minutes_valid": (
        "minutes",
        "A reading log can be at most 24 hours.",
    ),
    "calendarsync_one_link_per_event": (
        NON_FIELD,
        "This calendar event is already linked.",
    ),
}
DEFAULT = (NON_FIELD, "This conflicts with one of your existing records.")


def describe(constraint_name):
    """(field, message) for a constraint, or a generic conflict message."""
    return MESSAGES.get(constraint_name, DEFAULT)
