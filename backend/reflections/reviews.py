"""Writing and revising structured reviews (PeriodReview).

A review keeps a snapshot of the facts it was written against. Editing a
review keeps its previous answers in ``revisions`` with the time they were
replaced, so a reflection is never silently overwritten (owner decision on
reflections). Writing a goal, project or challenge review adds a dated entry
to that record's history; a goal's next review date moves on by its cadence.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import facts as facts_module
from .models import PERIOD_REVIEW_KINDS, REVIEW_ANSWER_KEYS, PeriodReview

MAX_ANSWER = 5000
LABELS = {
    "month": "Monthly review",
    "quarter": "Quarterly review",
    "half_year": "Six-month review",
    "year": "Annual review",
}


class ReviewExists(Exception):
    """A review for this period already exists (``existing`` is it)."""

    def __init__(self, existing):
        super().__init__("review exists")
        self.existing = existing


def clean_answers(answers):
    if answers is None:
        return {}
    if not isinstance(answers, dict):
        raise ValidationError(
            {"answers": "Answers must be an object of question: text."}
        )
    cleaned = {}
    for key, value in answers.items():
        if key not in REVIEW_ANSWER_KEYS:
            raise ValidationError({"answers": f"Unknown question: {key}."})
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValidationError({"answers": "Each answer must be text."})
        if len(value) > MAX_ANSWER:
            raise ValidationError(
                {"answers": f"Keep each answer under {MAX_ANSWER} characters."}
            )
        if value.strip():
            cleaned[key] = value.strip()
    return cleaned


def title_for(review):
    if review.kind in PERIOD_REVIEW_KINDS:
        start = review.period_start
        if review.kind == "month":
            label = start.strftime("%B %Y")
        elif review.kind == "quarter":
            label = f"Q{(start.month - 1) // 3 + 1} {start.year}"
        elif review.kind == "half_year":
            label = f"{'January–June' if start.month <= 6 else 'July–December'} {start.year}"
        else:
            label = str(start.year)
        return f"{LABELS[review.kind]} · {label}"
    subject = review.goal or review.project or review.challenge
    name = getattr(subject, "title", None) or getattr(subject, "name", "")
    return f"Review · {name}"


def compute_facts(
    *, user, kind, start, end, goal=None, project=None, challenge=None, today
):
    if kind in PERIOD_REVIEW_KINDS:
        return facts_module.period_facts(user, start, end, today)
    if kind == "goal":
        return facts_module.goal_facts(user, goal, start, end, today)
    if kind == "project":
        return facts_module.project_facts(user, project, start, end, today)
    return facts_module.challenge_facts(user, challenge, today)


def _subject_event(*, user, review):
    from growth.services import next_review_after, record

    data = {
        "review": str(review.pk),
        "assessment": review.assessment,
        "decision": review.decision,
        "rating": review.rating,
        "period_start": review.period_start.isoformat(),
        "period_end": review.period_end.isoformat(),
    }
    if review.goal_id:
        goal = review.goal
        record(
            user=user,
            subject_type="goal",
            subject=goal,
            kind="reviewed",
            title=goal.title,
            data=data,
        )
        nxt = next_review_after(review.period_end, goal.review_cadence)
        if nxt and (goal.next_review_date is None or nxt > goal.next_review_date):
            goal.next_review_date = nxt
            goal.save(update_fields=("next_review_date", "updated_at"))
    elif review.project_id:
        record(
            user=user,
            subject_type="project",
            subject=review.project,
            kind="reviewed",
            title=review.project.name,
            data=data,
        )
    elif review.challenge_id:
        record(
            user=user,
            subject_type="challenge",
            subject=review.challenge,
            kind="reviewed",
            title=review.challenge.name,
            data=data,
        )
    else:
        record(
            user=user,
            subject_type="review",
            subject=review,
            kind="created",
            title=title_for(review),
            data=data,
        )


@transaction.atomic
def create_review(
    *,
    user,
    kind,
    today,
    period_start=None,
    period_end=None,
    goal=None,
    project=None,
    challenge=None,
    answers=None,
    rating=None,
    assessment="",
    decision="",
):
    if kind not in PeriodReview.Kind.values:
        raise ValidationError(
            {
                "kind": "Choose a monthly, quarterly, six-month, annual, goal, project or challenge review."
            }
        )
    for related in (goal, project, challenge):
        if related is not None and related.user_id != user.id:
            raise ValidationError({"kind": "Review one of your own records."})
    if kind in PERIOD_REVIEW_KINDS:
        start, end = facts_module.period_range(kind, period_start or today)
        goal = project = challenge = None
    else:
        subject = {"goal": goal, "project": project, "challenge": challenge}[kind]
        if subject is None:
            raise ValidationError({kind: f"Choose the {kind} to review."})
        if kind == "challenge":
            start, end = challenge.start_date, min(challenge.end_date, today)
            if end < start:
                end = start
        else:
            end = period_end or today
            start = period_start or end.replace(day=1)
    if end < start:
        raise ValidationError({"period_end": "The end must be on or after the start."})
    review = PeriodReview(
        user=user,
        kind=kind,
        period_start=start,
        period_end=end,
        goal=goal if kind == "goal" else None,
        project=project if kind == "project" else None,
        challenge=challenge if kind == "challenge" else None,
        answers=clean_answers(answers),
        rating=rating,
        assessment=assessment or "",
        decision=decision or "",
        facts=compute_facts(
            user=user,
            kind=kind,
            start=start,
            end=end,
            goal=goal,
            project=project,
            challenge=challenge,
            today=today,
        ),
    )
    review.full_clean(exclude=("user",), validate_constraints=False)
    try:
        with transaction.atomic():
            review.save()
    except IntegrityError as exc:
        existing = PeriodReview.objects.filter(
            user=user, kind=kind, period_start=start, archived_at__isnull=True
        ).first()
        raise ReviewExists(existing) from exc
    _subject_event(user=user, review=review)
    return review


EDITABLE = ("answers", "rating", "assessment", "decision")


@transaction.atomic
def revise_review(*, user, review, changes):
    review = PeriodReview.objects.select_for_update().get(pk=review.pk, user=user)
    if "answers" in changes:
        changes["answers"] = clean_answers(changes["answers"])
    changed = {
        k: v for k, v in changes.items() if k in EDITABLE and getattr(review, k) != v
    }
    if not changed:
        return review
    review.revisions = [
        *review.revisions,
        {
            "version": review.version,
            **{field: getattr(review, field) for field in EDITABLE},
            "replaced_at": timezone.now().isoformat(),
        },
    ]
    for field, value in changed.items():
        setattr(review, field, value)
    review.version += 1
    review.full_clean(exclude=("user",), validate_constraints=False)
    review.save()
    return review


@transaction.atomic
def refresh_facts(*, user, review, today):
    """Recount the facts (for example after logging late work). The facts the
    review was first written against stay in its revisions."""
    review = PeriodReview.objects.select_for_update().get(pk=review.pk, user=user)
    review.revisions = [
        *review.revisions,
        {
            "version": review.version,
            "facts": review.facts,
            "replaced_at": timezone.now().isoformat(),
        },
    ]
    review.facts = compute_facts(
        user=user,
        kind=review.kind,
        start=review.period_start,
        end=review.period_end,
        goal=review.goal,
        project=review.project,
        challenge=review.challenge,
        today=today,
    )
    review.version += 1
    review.save(update_fields=("facts", "revisions", "version", "updated_at"))
    return review


def due_reviews(user, today):
    """Period reviews not yet written: the current period when it ends within
    a week, otherwise the one that just ended. Periods that ended before the
    account existed are never suggested."""
    joined = timezone.localtime(user.date_joined).date() if user.date_joined else today
    suggestions = []
    for kind in PERIOD_REVIEW_KINDS:
        start, end = facts_module.period_range(kind, today)
        if (end - today).days > 6:
            start, end = facts_module.period_range(kind, start - timedelta(days=1))
        if end < joined:
            continue
        exists = PeriodReview.objects.filter(
            user=user, kind=kind, period_start=start, archived_at__isnull=True
        ).exists()
        if not exists:
            suggestions.append(
                {
                    "kind": kind,
                    "period_start": start,
                    "period_end": end,
                    "label": LABELS[kind],
                }
            )
    return suggestions
