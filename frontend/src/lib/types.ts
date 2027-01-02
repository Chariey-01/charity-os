export type User = { id: string; email: string; display_name: string; timezone: string; is_beta_admin?: boolean };

export type Area = {
  id: string;
  name: string;
  slug: string;
  color: string;
  health_kind: "" | "exercise" | "sleep";
  sort_order: number;
  archived_at: string | null;
};

export type EntryStatus =
  | "scheduled"
  | "in_progress"
  | "paused"
  | "completed"
  | "partially_completed"
  | "skipped"
  | "cancelled"
  | "rescheduled";

export type Entry = {
  fixed?: boolean;
  priority?: number;
  id: string;
  title: string;
  description: string;
  notes: string;
  outcome: string;
  area: string | null;
  area_label: string;
  color: string;
  health_kind: string;
  start_at: string;
  end_at: string;
  start_local: string;
  end_local: string;
  timezone_name: string;
  local_date: string;
  planned_minutes: number;
  status: EntryStatus;
  tracking: "manual" | "focus";
  task: string | null;
  task_title: string;
  task_status: string | null;
  roadmap_node: string | null;
  roadmap_node_title: string;
  focus_session: string | null;
  focus_session_status: string | null;
  focus_session_version: number | null;
  actual_started_at: string | null;
  actual_ended_at: string | null;
  actual_seconds: number | null;
  actual_minutes: number | null;
  paused_at: string | null;
  closed_at: string | null;
  rescheduled_from: string | null;
  rescheduled_to: string | null;
  version: number;
};

export type ChallengeProgress = {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  phase: "upcoming" | "active" | "completed";
  current_day: number;
  total_days: number;
  days_remaining: number;
  progress_percent: number;
  completed_activities: number;
  focus_minutes: number;
  active_days: number;
};

export type Badge = { key: string; title: string; description: string; earned: boolean };

export type WeekSummary = {
  week_start: string;
  week_end: string;
  completed: number;
  planned: number;
  active_days: number;
  milestones: { target: number; reached: boolean }[];
  next_milestone: number | null;
  badges: Badge[];
  streak_weeks: number | null;
};

export type UnscheduledTask = {
  id: string;
  title: string;
  area: string | null;
  area_label: string;
  color: string;
  estimated_minutes: number | null;
  roadmap_item: string | null;
  plan_kind: "primary" | "secondary" | null;
  is_deep_work_default: boolean;
};

export type DayPayload = {
  date: string;
  today: string;
  timezone: string;
  challenge: ChallengeProgress | null;
  entries: Entry[];
  progress: {
    planned: number;
    completed: number;
    partially_completed: number;
    skipped: number;
    in_progress: number;
    remaining: number;
    planned_minutes: number;
    actual_minutes: number;
  };
  capacity: {
    available_minutes: number | null;
    deep_work_minutes: number | null;
    scheduled_minutes: number;
    remaining_minutes: number | null;
  };
  unscheduled_tasks: UnscheduledTask[];
  active_session_entry: string | null;
  week: WeekSummary;
};

export type Session = {
  id: string;
  title: string;
  status: "active" | "paused" | "completed" | "cancelled";
  started_at: string;
  version: number;
  elapsed_seconds: number;
  task?: string | null;
  roadmap_item?: string | null;
  area: string;
  ended_at?: string | null;
  duration_seconds?: number | null;
  outcome?: string;
  learning?: string;
};

export type Preferences = {
  reminders_enabled: boolean;
  reminder_lead_minutes: number;
  start_reminders_enabled: boolean;
  daily_planning_reminder_enabled: boolean;
  daily_planning_time: string;
  weekly_review_reminder_enabled: boolean;
  weekly_review_weekday: number;
  weekly_review_time: string;
  show_streaks: boolean;
  celebrations_enabled: boolean;
  default_today_view: "agenda" | "timeline" | "day";
  daily_reflection_reminder_enabled?: boolean;
  daily_reflection_time?: string;
  monthly_review_reminder_enabled?: boolean;
  notify_social_push?: boolean;
  notify_group_checkins?: boolean;
};

export type Challenge = {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  status: string;
  is_primary: boolean;
  total_days: number;
  current_day: number;
  days_remaining: number;
  progress_percent: number;
  phase: string;
};

export type TaskStatus = "backlog" | "todo" | "in_progress" | "in_review" | "blocked" | "done" | "cancelled";

export type Task = {
  id: string;
  title: string;
  description?: string;
  status: TaskStatus | string;
  area?: string | null;
  roadmap_item?: string | null;
  priority?: number;
  due_date?: string | null;
  estimated_minutes?: number | null;
  completed_at?: string | null;
  archived_at?: string | null;
  created_at?: string;
  is_deep_work_default: boolean;
  goal?: string | null;
  milestone?: string | null;
  project?: string | null;
  checklist?: ChecklistItem[];
  notes?: string;
  parent?: string | null;
  repeat?: Repeat;
  repeat_interval?: number;
  repeat_weekdays?: number[];
  repeat_until?: string | null;
  series_id?: string | null;
  occurrence?: number;
  subtasks_total?: number;
  subtasks_done?: number;
  waiting_on?: number;
};

export type Repeat = "" | "daily" | "weekdays" | "weekly" | "monthly" | "yearly";

export type TaskBrief = { id: string; title: string; status: string; due_date: string | null; archived: boolean; dependency?: string };

export type TaskOverview = {
  task: Task;
  parent: TaskBrief | null;
  subtasks: Task[];
  waits_for: TaskBrief[];
  blocks: TaskBrief[];
  time: { tracked_seconds: number; focus_seconds: number; block_seconds: number; sessions: number; estimated_minutes: number | null };
  sessions: Session[];
  evidence: Evidence[];
  series: { id: string; occurrence: number; due_date: string | null; status: string; completed_at: string | null; archived_at: string | null }[];
  history: { id: string; kind: string; snapshot: Record<string, unknown>; created_at: string }[];
};

export type Attachment = {
  id: string;
  kind: "image" | "file";
  content_type: string;
  filename: string;
  byte_size: number;
  width: number | null;
  height: number | null;
  url: string;
  created_at: string;
  storage?: { used_bytes: number; quota_bytes: number };
};

export type Evidence = {
  id: string;
  kind: "note" | "url" | "github" | "image" | "file";
  text: string;
  url: string;
  attachment: string | null;
  attachment_url: string | null;
  attachment_name: string | null;
  task: string | null;
  goal: string | null;
  milestone: string | null;
  created_at: string;
};

export type ChecklistItem = { id: string; text: string; done: boolean };

export type ProgressTask = {
  id: string;
  title: string;
  area: string | null;
  label: string;
  color: string;
  due_date: string | null;
  status: string;
  status_now: string;
  archived_now: boolean;
  planned: boolean;
  completed_on: string | null;
};

export type WeeklyNumbers = {
  planned: number;
  completed: number;
  outstanding: number;
  completion_percent: number | null;
  unplanned_completed: number;
  completed_total: number;
};

export type Progress = {
  today: string;
  week: { start: string; end: string; is_current: boolean; is_future: boolean; as_of: string };
  overall: { completed: number; remaining: number; overdue: number; due_today: number; completion_percent: number | null };
  weekly: WeeklyNumbers & { previous: WeeklyNumbers };
  workstreams: {
    completed_tasks: { area: string | null; label: string; color: string; count: number }[];
    time: { area: string | null; label: string; color: string; actual_minutes: number }[];
  };
  tasks: { planned: ProgressTask[]; completed: ProgressTask[] };
  accomplishments: {
    completed_tasks: ProgressTask[];
    milestones: { id: string; title: string; kind: string; roadmap: string; completed_on: string }[];
    focus_minutes: number;
    focus_sessions: number;
    roadmaps_advanced: string[];
    learning: { roadmap_items_completed: number; roadmap_tasks_completed: number };
    evidence_recorded: number;
    accomplishments: { id: string; title: string; local_date: string }[];
  };
};

export type WeeklyReview = {
  id: string;
  week_start_date: string;
  week_end_date: string;
  timezone_name: string;
  wins: string;
  lessons: string;
  next_week: string;
  closed_at: string | null;
  archived_at: string | null;
  version: number;
};

export type DayStats = {
  date: string;
  planned: number;
  completed: number;
  partially_completed: number;
  skipped: number;
  cancelled: number;
  rescheduled: number;
  open: number;
};

export type Insights = {
  period: { label: string; start: string; end: string; days: number };
  totals: {
    planned: number;
    completed: number;
    partially_completed: number;
    skipped: number;
    rescheduled: number;
    cancelled: number;
    focus_minutes: number;
    tracked_minutes: number;
    active_days: number;
  };
  schedule_daily: DayStats[];
  schedule_weekly: {
    week_start: string;
    planned: number;
    completed: number;
    focus_minutes: number;
    active_days: number;
    days_in_range: number;
  }[];
  category_time: {
    area: string | null;
    label: string;
    color: string;
    planned_minutes: number;
    actual_minutes: number;
    activities: number;
  }[];
  focus_daily: { date: string; minutes: number }[];
  health: {
    exercise_daily: { date: string; minutes: number }[];
    sleep_daily: { date: string; hours: number }[];
    activities_from_schedule: { exercise: number; sleep: number };
  };
  challenge: ChallengeProgress | null;
  week: WeekSummary;
};

export type Roadmap = {
  id: string;
  title: string;
  description: string;
  status: string;
  area?: string | null;
  purpose?: string;
  notes?: string;
  start_date?: string | null;
  target_date?: string | null;
  goal?: string | null;
  archived_at?: string | null;
};

export type RoadmapNode = {
  id: string;
  title: string;
  description: string;
  node_type: string;
  state: string;
  completion_criteria?: string;
  notes?: string;
  completed_at?: string | null;
  position?: number;
  time_invested_seconds: number;
  linked_task_ids: string[];
  resources: { id: string; label: string; url: string; kind?: string; notes?: string }[];
  evidence_count: number;
  children: RoadmapNode[];
};

export type QuickAddDefaults = {
  description?: string;
  notes?: string;
  fixed?: boolean;
  priority?: number;
  duration?: number;
  title?: string;
  date?: string;
  start?: string;
  end?: string;
  area?: string | null;
  task?: string | null;
  roadmap_node?: string | null;
  tracking?: "manual" | "focus";
};

export type VisionKind = "vision" | "aspiration" | "manifestation" | "identity";
export type Horizon = "short" | "medium" | "long" | "lifetime";

export type VisionItem = {
  id: string;
  kind: VisionKind;
  title: string;
  statement: string;
  theme: string;
  horizon: Horizon;
  success_looks_like: string;
  notes: string;
  image_url: string;
  image: string | null;
  image_src: string | null;
  links: { label: string; url: string }[];
  movement: VisionMovement | null;
  target_year: number | null;
  status: "active" | "realised" | "released";
  realised_at: string | null;
  realised_note: string;
  realised_evidence_url: string;
  position: number;
  version: number;
  goals_count: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
};

export type VisionMovement = {
  goals_total: number;
  goals_active: number;
  goals_completed: number;
  milestones_total: number;
  milestones_done: number;
  evidence: number;
  journal_entries: number;
  last_movement_at: string | null;
  last_movement: string | null;
};

export type VisionRevision = { id: string; version: number; title: string; statement: string; success_looks_like: string; created_at: string };

export type GoalProgress = {
  ratio: number | null;
  basis: "measure" | "milestones" | "none";
  latest_value: string | null;
  milestones_total: number;
  milestones_done: number;
  tasks_total: number;
  tasks_done: number;
  overdue: boolean;
  at_risk: boolean;
  days_left: number | null;
  review_due?: boolean;
};

export type GoalStatus = "active" | "paused" | "completed" | "released";

export type Goal = {
  id: string;
  title: string;
  description: string;
  why: string;
  area: string | null;
  vision: string | null;
  vision_title: string | null;
  kind: "measurable" | "qualitative";
  horizon: "short" | "medium" | "long";
  priority: number;
  review_cadence: "none" | "weekly" | "monthly" | "quarterly";
  next_review_date: string | null;
  metric_unit: string;
  baseline_value: string | null;
  target_value: string | null;
  start_date: string | null;
  target_date: string | null;
  status: GoalStatus;
  completed_at: string | null;
  completion_note: string;
  archived_at: string | null;
  progress: GoalProgress;
  created_at: string;
};

export type CheckIn = { id: string; goal: string; local_date: string; value: string | null; note: string; created_at: string };

export type Milestone = {
  id: string;
  goal: string | null;
  project: string | null;
  challenge?: string | null;
  title: string;
  description: string;
  target_date: string | null;
  status: "open" | "done";
  completed_at: string | null;
  completion_note: string;
  position: number;
  archived_at: string | null;
  tasks_total: number;
  tasks_done: number;
  overdue: boolean;
};

export type ProjectStatus = "planning" | "active" | "on_hold" | "completed" | "cancelled";

export type Project = {
  id: string;
  name: string;
  description: string;
  notes: string;
  area: string | null;
  goal: string | null;
  goal_title: string | null;
  objectives: string;
  roadmap: string | null;
  roadmap_node: string | null;
  roadmap_title: string | null;
  roadmap_node_title: string | null;
  status: ProjectStatus;
  priority: number;
  start_date: string | null;
  deadline: string | null;
  color: string;
  completed_at: string | null;
  archived_at: string | null;
  counts: { tasks: number; open: number; done: number; overdue: number; milestones: number; milestones_done: number };
};

export type ActivityEvent = {
  id: string;
  subject_type: string;
  subject_id: string;
  kind: string;
  title: string;
  data: Record<string, unknown>;
  occurred_at: string;
};

export type JournalKind = "reflection" | "decision" | "challenge" | "lesson" | "moment" | "review" | "intention" | "gratitude";

export type JournalEntry = {
  id: string;
  kind: JournalKind;
  title: string;
  body: string;
  local_date: string;
  goal: string | null;
  project: string | null;
  task?: string | null;
  vision?: string | null;
  vision_title?: string | null;
  goal_title?: string | null;
  project_name?: string | null;
  task_title?: string | null;
  revisions: { title: string; body: string; replaced_at: string }[];
  archived_at: string | null;
};

export type ApplicationSummary = {
  total: number;
  by_status: Record<string, number>;
  submitted: number;
  interviewed: number;
  offers: number;
  rejected: number;
  withdrawn: number;
  interview_percent: number | null;
  offer_percent: number | null;
  interview_denominator: number;
  offer_denominator: number;
};

export type JourneyEntry = {
  id: string;
  type: string;
  title: string;
  date: string;
  occurred_at: string;
  subject_type?: string;
  subject_id?: string;
  detail: Record<string, unknown>;
};

export type Journey = {
  year: number;
  years: number[];
  summary: Record<string, number>;
  months: { month: string; tasks_completed: number; focus_minutes: number; top_areas: [string, number][] }[];
  chapters: { id: string; name: string; start_date: string; end_date: string; status: string; archived: boolean; total_days: number }[];
  entries: JourneyEntry[];
  truncated: boolean;
};

export type RoadmapTemplate = { key: string; title: string; summary: string; stages: string[] };

export type ReviewSummary = {
  id: string;
  period_start: string;
  period_end: string;
  assessment: string;
  decision: string;
  rating: number | null;
  change_next: string;
  created_at: string;
};

export type ReviewKind = "month" | "quarter" | "half_year" | "year" | "goal" | "project" | "challenge";
export type ReviewAnswers = Partial<Record<ReviewQuestionKey, string>>;
export type ReviewQuestionKey =
  | "planned" | "completed" | "learned" | "improved" | "failed"
  | "postponed" | "challenged" | "achieved" | "evidence" | "change_next";

export type PeriodFacts = {
  start: string;
  end: string;
  days: number;
  complete: boolean;
  execution: Record<string, number | string[] | { title: string; times: number }[]>;
  direction: Record<string, number | string[]>;
  wellbeing: {
    habits: { name: string; due: number; done: number; percent: number | null }[];
    exercise_sessions: number;
    exercise_minutes: number;
    sleep_nights_logged: number;
    sleep_average_hours: number | null;
    reading_pages: number;
    reading_minutes: number;
    books_finished: string[];
  };
  reflection: { daily_reflections: number; weekly_reviews: number };
};

export type PeriodReview = {
  id: string;
  kind: ReviewKind;
  title: string;
  subject_title: string | null;
  period_start: string;
  period_end: string;
  goal: string | null;
  project: string | null;
  challenge: string | null;
  answers: ReviewAnswers;
  rating: number | null;
  assessment: "" | "on_track" | "at_risk" | "off_track" | "blocked";
  decision: "" | "continue" | "adjust" | "pause" | "complete" | "let_go";
  facts: Record<string, unknown>;
  version: number;
  revisions: Record<string, unknown>[];
  archived_at: string | null;
  created_at: string;
  updated_at: string;
};

export type WeeklyOutcome = {
  id: string;
  title: string;
  goal: string | null;
  project: string | null;
  goal_title: string | null;
  project_name: string | null;
  status: "open" | "done" | "dropped";
  closed_at: string | null;
  note: string;
  position: number;
};

export type WeeklyPlan = {
  id: string;
  week_start_date: string;
  week_end_date?: string;
  focus: string;
  notes: string;
  capacity_hours: number | null;
  outcomes: WeeklyOutcome[];
};

export type Routine = { id: string; name: string; description: string; time_of_day: "morning" | "midday" | "evening" | "anytime"; position: number; archived_at: string | null };

export type Habit = {
  id: string;
  name: string;
  description: string;
  area: string | null;
  routine: string | null;
  cadence: "daily" | "weekdays" | "weekly";
  weekdays: number[];
  times_per_week: number | null;
  measure: "check" | "count" | "minutes";
  target_value: string | null;
  unit: string;
  start_date: string;
  status: "active" | "paused";
  pauses: { from: string; to: string | null }[];
  position: number;
  archived_at: string | null;
};

export type HabitToday = Habit & {
  due_today: boolean;
  value: string | null;
  done: boolean;
  consistency_30d: { due: number; done: number; percent: number | null };
  streak: number | null;
  week: { date: string; due: boolean; done: boolean }[];
};

export type ReadingItem = {
  id: string;
  title: string;
  author: string;
  kind: "book" | "article" | "paper" | "course" | "video" | "podcast";
  url: string;
  status: "want" | "reading" | "finished" | "abandoned";
  total_pages: number | null;
  current_page: number;
  started_on: string | null;
  finished_on: string | null;
  rating: number | null;
  takeaways: string;
  roadmap_node: string | null;
  archived_at: string | null;
};

export type ReadingLog = { id: string; local_date: string; pages: number; minutes: number; to_page: number | null; note: string; created_at: string };

export type Competency = {
  id: string;
  node: string;
  node_title: string;
  level: number;
  level_label: string;
  method: string;
  score: number | null;
  note: string;
  evidence_url: string;
  assessed_on: string;
  created_at: string;
};

export type LearningNote = { id: string; node: string; kind: "note" | "reflection" | "question" | "insight"; body: string; local_date: string; revisions: { body: string; replaced_at: string }[]; archived_at: string | null };

export type ProjectResource = {
  id: string;
  project: string;
  label: string;
  kind: "link" | "file" | "doc" | "design" | "repo" | "reference";
  url: string;
  attachment: string | null;
  attachment_url: string | null;
  attachment_name: string | null;
  notes: string;
  position: number;
  archived_at: string | null;
};

export type FeedPost = {
  id: string;
  author: string;
  mine: boolean;
  kind: "achievement" | "update" | "checkin";
  audience: "partners" | "group";
  group: { id: string; name: string } | null;
  title: string;
  body: string;
  subject_type: string;
  snapshot: Record<string, unknown>;
  created_at: string;
  archived: boolean;
  kudos: number;
  kudos_by: string[];
  gave_kudos: boolean;
  comments_total: number;
  comments: { id: string; author: string; mine: boolean; body: string; created_at: string; can_hide: boolean }[];
};

export type GroupSummary = {
  id: string;
  name: string;
  description: string;
  start_date: string;
  end_date: string;
  status: "active" | "completed" | "cancelled";
  membership: "invited" | "active" | "declined" | "left";
  role: "organiser" | "member";
  invited_by: string | null;
  members: number;
};

export type GroupOverview = {
  id: string;
  name: string;
  description: string;
  start_date: string;
  end_date: string;
  days_per_week: number;
  status: "active" | "completed" | "cancelled";
  total_days: number;
  days_elapsed: number;
  role: "organiser" | "member";
  join_link_enabled: boolean;
  checked_in_today: boolean;
  my_checkins: string[];
  members: { name: string; me: boolean; role: string; status: string; checkins: number; this_week: number }[];
  feed: FeedPost[];
  membership?: string;
};

export type AppNotification = { id: string; kind: string; title: string; body: string; link: string; read: boolean; created_at: string };

export type CalendarStatus = {
  configured: boolean;
  connected: boolean;
  status: "connected" | "error" | "revoked" | null;
  google_email: string;
  import_new_events: boolean;
  last_sync_at: string | null;
  last_error: string;
  pending: number;
  errors: number;
  conflicts: {
    id: string;
    entry: string;
    title: string;
    charityos?: { title: string; start_at: string; end_at: string };
    google?: { title: string; start_at: string | null; end_at: string | null };
    detected_at?: string;
  }[];
  pull_minutes: number;
};
