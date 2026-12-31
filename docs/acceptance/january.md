# January planning checks

Use a fresh disposable PostgreSQL database, a development Django server and the production frontend build on one loopback origin. Never use personal or restore-drill databases. The browser script creates real records.

The test needs Chrome, playwright-core, a newly created test user in Africa/Nairobi with default categories enabled and a private file containing that test user's temporary password. Set CHROME if the executable is elsewhere. From this directory run the following with local values.

```sh
node january.mjs http://127.0.0.1:18473 "$TEST_EMAIL" "$TEST_PASSWORD_FILE" "$SCREENSHOT_DIRECTORY"
```

The script signs in at 390 × 844, creates, edits and finishes a task, plans tomorrow, checks that rejection writes nothing, and confirms the accepted activity survives a reload alongside the unchanged appointment. It checks week view, application tracking, a travel goal draft, meals, an outing, saved water, routines, persisted Insights, Chrome installability errors and the offline shell. A fresh temporary browser profile is used because private browsing prevents installation. A passing check does not demonstrate physical installation, push delivery or production availability.

## How planning works

Schedule → Plan tomorrow → Add for the selected date. Fixed appointments use the entered time. A flexible activity can use Find a free time, with an editable planning window. Review the proposed slot and choose Reject or Accept and save. Saving checks availability again under the existing user lock. Explicitly saving two overlapping flexible items is still supported. The preview API orders multiple candidates by priority, then preferred start and ID. The interface submits one candidate at a time. Existing entries are protected even if flexible. No automatic changes to existing plans occur.

Plan → Meals and recreation uses normal calendar entries. The activity description identifies the meal or outing and the editable title describes the food or activity. Location and budget are stored in notes. The weekly page offers one outing by default and lets the user leave the week free. Moving an outing into a week with another outing is possible. Meal completion and the separate health diary remain distinct.

Plan → Job applications tracks stages, dates and notes. Scheduling creates a calendar snapshot after confirmation. Subsequent changes to the application do not rewrite the calendar. Plan → Goals → New goal offers editable suggestions. Travel ideas preselect a savings measure in KSh. Nothing is booked or added to Today automatically.

The daily activity percentage uses fully completed activities divided by scheduled activities excluding skips, cancellations and replaced entries. Partial effort is reported separately. Tasks and habit progress have their own measures.

## Mobile evidence

These screenshots use disposable records and the production frontend build with a local Django server. Each screenshot is 390 × 844.

| Review a new time | After completion and refresh | Week across New Year |
|---|---|---|
| ![Review the 06:00 proposal](screenshots/january/proposal.png) | ![Completed study with meeting unchanged](screenshots/january/persisted.png) | ![Weekly calendar](screenshots/january/week.png) |

| Weekly meal and outing | One completed task | Offline shell |
|---|---|---|
| ![Meals and recreation](screenshots/january/meals.png) | ![Insights](screenshots/january/insights.png) | ![Offline notice](screenshots/january/offline.png) |
