import type { Goal } from "./types";

export const GOAL_HORIZON_LABEL: Record<Goal["horizon"], string> = {
  short: "Short term",
  medium: "Medium term",
  long: "Long term",
};

export const PRIORITY_LABEL = ["Low", "Normal", "High", "Critical"];

export const WEEKDAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
