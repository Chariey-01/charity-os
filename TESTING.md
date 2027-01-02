# Testing

## Local commands

```bash
.venv/bin/ruff check backend
.venv/bin/ruff format --check backend
(cd backend && ../.venv/bin/python manage.py check)
(cd backend && ../.venv/bin/python manage.py makemigrations --check --dry-run)
(cd backend && ../.venv/bin/python manage.py migrate)
(cd backend && ../.venv/bin/pytest)
(cd frontend && npm run lint && npm run typecheck && npm test && npm run build)
```

PostgreSQL is required. Tests create their own database.

## Progress calculations

Existing tests in `backend/tests/test_progress.py` cover empty weeks, planned workload counted once, unplanned completions, and historical weeks. Goal tests refuse invented percentages. Habit tests check due/done/percent, including empty ranges.

Career summary rules, added in this recovery:

- Interview percent = interviewed / submitted. Submitted means status applied, assessment, interview, offer or rejected, or an interview date is set. No submitted applications → no percentage.
- Offer percent = offers / (offers + rejected). No decisions → no percentage.

## What a browser pass should cover

Sign in, create a task with notes, complete it, write and edit a journal entry linked to that task, create a goal, save a job application, open Insights, sign out and back in.
