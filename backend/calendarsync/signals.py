"""Queue every change to a planned block for Google when a calendar is
connected, and try to send it right after the change is saved."""

import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from scheduling.models import ScheduleEntry

from .models import CalendarLink, GoogleCalendarAccount

log = logging.getLogger("charityos.calendar")


@receiver(post_save, sender=ScheduleEntry, dispatch_uid="calendarsync_queue_entry")
def queue_entry(sender, instance, raw=False, **kwargs):
    from .sync import applying_remote, push

    if raw or applying_remote():
        return
    account = (
        GoogleCalendarAccount.objects.filter(user_id=instance.user_id)
        .exclude(status=GoogleCalendarAccount.Status.REVOKED)
        .first()
    )
    if account is None:
        return
    link, created = CalendarLink.objects.get_or_create(
        user_id=instance.user_id, entry=instance
    )
    if not created and link.state in (CalendarLink.State.CONFLICT,):
        return
    if link.state != CalendarLink.State.PENDING:
        link.state = CalendarLink.State.PENDING
        link.save(update_fields=("state", "updated_at"))

    def send_now():
        try:
            fresh = CalendarLink.objects.select_related("entry").get(pk=link.pk)
            if fresh.state == CalendarLink.State.PENDING:
                push(account, fresh)
        except Exception:  # noqa: BLE001 - the scheduler retries; saving never fails
            log.info("calendar push deferred to the scheduler")

    transaction.on_commit(send_now)
