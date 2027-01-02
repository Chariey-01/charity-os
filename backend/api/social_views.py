"""Group challenges, sharing, kudos, comments, feed and notifications.

Every rule about who may see or do what lives in community/social.py; these
views only parse input and shape output. A post the viewer may not see is
answered 404, so its existence is never revealed.
"""

from datetime import date

from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from community import social
from community.models import Comment, GroupChallenge, Notification, Post

from .growth_views import local_today


def _date(value, field, default=None):
    if value in (None, ""):
        return default
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise serializers.ValidationError({field: ["Use YYYY-MM-DD."]}) from exc


def _invalid(exc):
    return serializers.ValidationError(
        getattr(exc, "message_dict", None) or {"detail": exc.messages}
    )


def _group(request, pk):
    try:
        return GroupChallenge.objects.get(pk=pk)
    except GroupChallenge.DoesNotExist as exc:
        raise NotFound() from exc


def _member_group(request, pk):
    social.claim_email_invites(request.user)
    group = _group(request, pk)
    if social.membership(request.user, group) is None:
        raise NotFound()
    return group


def _post(request, pk):
    try:
        return social.get_visible_post(request.user, pk)
    except Post.DoesNotExist as exc:
        raise NotFound() from exc


# --- Groups ----------------------------------------------------------------------------


@api_view(["GET", "POST"])
def groups(request):
    if request.method == "POST":
        data = request.data
        try:
            days = int(data.get("days_per_week") or 7)
        except (TypeError, ValueError) as exc:
            raise serializers.ValidationError(
                {"days_per_week": ["Choose 1 to 7."]}
            ) from exc
        try:
            group = social.create_group(
                user=request.user,
                name=str(data.get("name") or ""),
                description=str(data.get("description") or ""),
                start_date=_date(
                    data.get("start_date"), "start_date", local_today(request.user)
                ),
                end_date=_date(data.get("end_date"), "end_date")
                or local_today(request.user),
                days_per_week=days,
            )
        except DjangoValidationError as exc:
            raise _invalid(exc) from exc
        return Response(
            social.group_overview(request.user, group, local_today(request.user)),
            status=201,
        )
    return Response(social.my_groups(request.user))


@api_view(["GET"])
def group_detail(request, pk):
    group = _member_group(request, pk)
    try:
        return Response(
            social.group_overview(request.user, group, local_today(request.user))
        )
    except PermissionDenied:
        member = social.membership(request.user, group)
        # Invited but not yet joined: enough to decide, nothing more.
        return Response(
            {
                "id": str(group.pk),
                "name": group.name,
                "description": group.description,
                "start_date": group.start_date,
                "end_date": group.end_date,
                "status": group.status,
                "membership": member.status if member else None,
            }
        )


def _group_action(handler):
    @api_view(["POST"])
    def view(request, pk):
        group = _member_group(request, pk)
        try:
            result = handler(request, group)
        except DjangoValidationError as exc:
            raise _invalid(exc) from exc
        return result

    return view


group_invite = _group_action(
    lambda request, group: Response(
        {
            "status": social.invite_to_group(
                user=request.user,
                group=group,
                email=str(request.data.get("email") or ""),
            ).status
        },
        status=201,
    )
)
group_respond = _group_action(
    lambda request, group: Response(
        {
            "membership": social.respond(
                user=request.user,
                group=group,
                accept=request.data.get("accept") is True,
            ).status
        }
    )
)
group_leave = _group_action(
    lambda request, group: Response(
        {"membership": social.leave(user=request.user, group=group).status}
    )
)
group_status = _group_action(
    lambda request, group: Response(
        {
            "status": social.set_group_status(
                user=request.user,
                group=group,
                status=str(request.data.get("status") or ""),
            ).status
        }
    )
)


def _join_link(request, group):
    code = social.new_join_code(
        user=request.user,
        group=group,
        enabled=request.data.get("enabled", True) is not False,
    )
    return Response({"path": f"/#/community/join?code={code}" if code else None})


group_join_link = _group_action(_join_link)


def _checkin(request, group):
    today = local_today(request.user)
    social.group_check_in(
        user=request.user,
        group=group,
        local_date=_date(request.data.get("local_date"), "local_date", today),
        today=today,
        note=str(request.data.get("note") or ""),
    )
    return Response(social.group_overview(request.user, group, today), status=201)


group_checkin = _group_action(_checkin)


@api_view(["POST"])
def group_join(request):
    try:
        group = social.join_with_code(
            user=request.user, code=str(request.data.get("code") or "")
        )
    except DjangoValidationError as exc:
        raise _invalid(exc) from exc
    return Response({"id": str(group.pk), "name": group.name})


# --- Feed, posts, kudos, comments ---------------------------------------------------------


@api_view(["GET"])
def feed(request):
    before = request.query_params.get("before")
    moment = parse_datetime(before) if before else None
    if before and moment is None:
        raise serializers.ValidationError(
            {"before": ["Use the next_before value from the last page."]}
        )
    return Response(social.feed(request.user, before=moment))


@api_view(["POST"])
def posts(request):
    data = request.data
    group = None
    if data.get("group"):
        group = _member_group(request, data.get("group"))
    try:
        post = social.share(
            user=request.user,
            audience=str(data.get("audience") or ""),
            title=str(data.get("title") or ""),
            body=str(data.get("body") or ""),
            kind=str(data.get("kind") or Post.Kind.UPDATE),
            group=group,
            subject_type=str(data.get("subject_type") or ""),
            subject_id=data.get("subject_id"),
        )
    except DjangoValidationError as exc:
        raise _invalid(exc) from exc
    return Response(social.post_payload(post, request.user), status=201)


@api_view(["GET"])
def post_detail(request, pk):
    return Response(social.post_payload(_post(request, pk), request.user, comments=0))


@api_view(["POST"])
def post_archive(request, pk):
    post = _post(request, pk)
    if post.author_id != request.user.id:
        raise PermissionDenied("Only the author can remove a post.")
    if post.archived_at is None:
        post.archived_at = timezone.now()
        post.save(update_fields=("archived_at",))
    return Response(social.post_payload(post, request.user))


@api_view(["POST"])
def post_kudos(request, pk):
    post = _post(request, pk)
    try:
        social.give_kudos(
            user=request.user, post=post, remove=request.data.get("remove") is True
        )
    except DjangoValidationError as exc:
        raise _invalid(exc) from exc
    return Response(social.post_payload(post, request.user))


@api_view(["POST"])
def post_comments(request, pk):
    post = _post(request, pk)
    try:
        social.comment(
            user=request.user, post=post, body=str(request.data.get("body") or "")
        )
    except DjangoValidationError as exc:
        raise _invalid(exc) from exc
    return Response(social.post_payload(post, request.user, comments=0), status=201)


@api_view(["POST"])
def comment_hide(request, pk):
    try:
        row = Comment.objects.select_related("post").get(pk=pk)
    except (Comment.DoesNotExist, DjangoValidationError) as exc:
        raise NotFound() from exc
    if not social.can_see(request.user, row.post):
        raise NotFound()
    social.hide_comment(user=request.user, comment_row=row)
    return Response(social.post_payload(row.post, request.user, comments=0))


# --- Notifications -----------------------------------------------------------------------


@api_view(["GET"])
def notifications(request):
    rows = Notification.objects.filter(user=request.user).order_by("-created_at")[:100]
    return Response(
        {
            "unread": Notification.objects.filter(
                user=request.user, read_at__isnull=True
            ).count(),
            "items": [
                {
                    "id": str(n.pk),
                    "kind": n.kind,
                    "title": n.title,
                    "body": n.body,
                    "link": n.link,
                    "read": n.read_at is not None,
                    "created_at": n.created_at,
                }
                for n in rows
            ],
        }
    )


@api_view(["POST"])
def notifications_read(request):
    queryset = Notification.objects.filter(user=request.user, read_at__isnull=True)
    ids = request.data.get("ids")
    if ids is not None:
        if not isinstance(ids, list):
            raise serializers.ValidationError(
                {"ids": ["Send a list of ids, or nothing to mark all."]}
            )
        queryset = queryset.filter(pk__in=ids)
    try:
        marked = queryset.update(read_at=timezone.now())
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"ids": ["Unknown id."]}) from exc
    return Response({"marked": marked})


@api_view(["GET"])
def notifications_unread(request):
    return Response(
        {
            "unread": Notification.objects.filter(
                user=request.user, read_at__isnull=True
            ).count()
        }
    )
