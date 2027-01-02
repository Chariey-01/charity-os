"""Challenge lifecycle: pausing, resuming and daily check-ins.

A pause is kept as a dated interval. Resuming can move the end date out by
the days paused, so a 96-day challenge still asks for 96 days of effort; the
choice and the number of days are recorded. Nothing about a finished
challenge is ever rewritten.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Challenge, ChallengeCheckIn, ChallengePause


def _record(user, challenge, kind, data):
    from growth.services import record

    record(
        user=user,
        subject_type="challenge",
        subject=challenge,
        kind=kind,
        title=challenge.name,
        data={
            "start_date": challenge.start_date.isoformat(),
            "end_date": challenge.end_date.isoformat(),
            **data,
        },
    )


@transaction.atomic
def pause(*, user, challenge, today, reason=""):
    challenge = Challenge.objects.select_for_update().get(pk=challenge.pk, user=user)
    if challenge.status == Challenge.Status.PAUSED:
        return challenge
    if challenge.status != Challenge.Status.ACTIVE:
        raise ValidationError({"status": "Only an active challenge can be paused."})
    ChallengePause.objects.create(
        user=user, challenge=challenge, paused_on=today, reason=(reason or "").strip()
    )
    challenge.status = Challenge.Status.PAUSED
    challenge.save(update_fields=("status", "updated_at"))
    _record(
        user,
        challenge,
        "paused",
        {"reason": (reason or "").strip(), "from": "active", "to": "paused"},
    )
    return challenge


@transaction.atomic
def resume(*, user, challenge, today, extend=True):
    challenge = Challenge.objects.select_for_update().get(pk=challenge.pk, user=user)
    if challenge.status == Challenge.Status.ACTIVE:
        return challenge
    if challenge.status != Challenge.Status.PAUSED:
        raise ValidationError({"status": "Only a paused challenge can be resumed."})
    open_pause = (
        challenge.pauses.select_for_update().filter(resumed_on__isnull=True).first()
    )
    days = 0
    if open_pause:
        open_pause.resumed_on = max(today, open_pause.paused_on)
        days = (open_pause.resumed_on - open_pause.paused_on).days
        if extend and days:
            from datetime import timedelta

            challenge.end_date = challenge.end_date + timedelta(days=days)
            open_pause.extended_days = days
        open_pause.save(update_fields=("resumed_on", "extended_days"))
    challenge.status = Challenge.Status.ACTIVE
    challenge.save(update_fields=("status", "end_date", "updated_at"))
    _record(
        user,
        challenge,
        "resumed",
        {
            "days_paused": days,
            "extended_days": days if extend else 0,
            "from": "paused",
            "to": "active",
        },
    )
    return challenge


@transaction.atomic
def check_in(*, user, challenge, local_date, today, done=True, note=""):
    if challenge.user_id != user.id:
        raise ValidationError({"challenge": "Choose one of your own challenges."})
    if challenge.status in (Challenge.Status.DRAFT, Challenge.Status.CANCELLED):
        raise ValidationError({"local_date": "Start the challenge before checking in."})
    if local_date > today:
        raise ValidationError({"local_date": "Check in for today or an earlier day."})
    if not challenge.start_date <= local_date <= challenge.end_date:
        raise ValidationError({"local_date": "That day is outside this challenge."})
    if (
        challenge.pauses.filter(paused_on__lte=local_date)
        .filter(resumed_on__gt=local_date)
        .exists()
        or challenge.pauses.filter(
            paused_on__lte=local_date, resumed_on__isnull=True
        ).exists()
    ):
        raise ValidationError({"local_date": "The challenge was paused that day."})
    checkin, _ = ChallengeCheckIn.objects.update_or_create(
        challenge=challenge,
        local_date=local_date,
        defaults={"user": user, "done": bool(done), "note": (note or "").strip()},
    )
    return checkin
