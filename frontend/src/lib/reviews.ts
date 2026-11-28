import type { ReviewKind, ReviewQuestionKey } from "./types";

export const QUESTIONS: { key: ReviewQuestionKey; label: string; hint: string }[] = [
  { key: "planned", label: "What did I plan?", hint: "The outcomes you set out to reach." },
  { key: "completed", label: "What did I complete?", hint: "Look at the facts above." },
  { key: "learned", label: "What did I learn?", hint: "Skills, insights, things you now know." },
  { key: "improved", label: "What improved?", hint: "Habits, results or ways of working." },
  { key: "failed", label: "What did not work?", hint: "Be honest; this is private." },
  { key: "postponed", label: "What did I postpone, and why?", hint: "Repeated postponements are listed above." },
  { key: "challenged", label: "What challenged me?", hint: "Shows in Insights under recurring difficulties." },
  { key: "achieved", label: "What am I proud of?", hint: "Achievements worth remembering." },
  { key: "evidence", label: "What evidence shows progress?", hint: "Links, results, feedback, numbers." },
  { key: "change_next", label: "What needs to change next?", hint: "Shown to you at the start of your next review." },
];

export const KIND_LABEL: Record<ReviewKind, string> = {
  month: "Monthly review",
  quarter: "Quarterly review",
  half_year: "Six-month review",
  year: "Annual review",
  goal: "Goal review",
  project: "Project review",
  challenge: "Challenge review",
};

export const REVIEW_PERIODS: ReviewKind[] = ["month", "quarter", "half_year", "year"];
