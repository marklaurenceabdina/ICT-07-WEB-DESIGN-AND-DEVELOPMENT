import json
import time

from django.db import DatabaseError, close_old_connections, connection, connections
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import Notification


class EventStreamRenderer(BaseRenderer):
    media_type = "text/event-stream"
    format = "sse"
    charset = None

    def render(self, data, accepted_media_type=None, renderer_context=None):
        if data is None:
            return b""
        return json.dumps(data).encode("utf-8")


def serialize_notification(notification):
    created_at = notification.created_at
    if timezone.is_naive(created_at):
        created_at = timezone.make_aware(created_at, timezone.get_default_timezone())
    created_at_iso = created_at.isoformat()
    return {
        "id": notification.id,
        "type": notification.notification_type,
        "notification_type": notification.notification_type,
        "title": notification.title,
        "message": notification.message,
        "link": notification.related_url,
        "related_url": notification.related_url,
        "created_at": created_at_iso,
        "is_read": notification.is_read,
    }


def _unread_count(user):
    return Notification.objects.filter(recipient=user, is_read=False).count()


class NotificationListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        raw_limit = request.query_params.get("limit", "20")
        raw_cursor = request.query_params.get("cursor")
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            return Response({"detail": "Invalid limit."}, status=status.HTTP_400_BAD_REQUEST)
        if limit < 1 or limit > 50:
            return Response({"detail": "Invalid limit."}, status=status.HTTP_400_BAD_REQUEST)

        queryset = Notification.objects.filter(recipient=request.user).order_by("-id")
        if raw_cursor is not None and raw_cursor != "":
            try:
                cursor = int(raw_cursor)
            except (TypeError, ValueError):
                return Response({"detail": "Invalid cursor."}, status=status.HTTP_400_BAD_REQUEST)
            queryset = queryset.filter(id__lt=cursor)

        rows = list(queryset[: limit + 1])
        has_more = len(rows) > limit
        notifications = rows[:limit]
        next_cursor = notifications[-1].id if notifications else None
        if not has_more:
            next_cursor = None
        return Response(
            {
                "notifications": [serialize_notification(n) for n in notifications],
                "unread_count": _unread_count(request.user),
                "next_cursor": next_cursor,
                "has_more": has_more,
            }
        )


class NotificationReadAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
        if not notification.is_read:
            update_fields = ["is_read"]
            notification.is_read = True
            if hasattr(notification, "read_at"):
                notification.read_at = timezone.now()
                update_fields.append("read_at")
            notification.save(update_fields=update_fields)
        return Response({"ok": True, "unread_count": _unread_count(request.user)})


class NotificationReadAllAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        queryset = Notification.objects.filter(recipient=request.user, is_read=False)
        update_kwargs = {"is_read": True}
        if hasattr(Notification, "read_at"):
            update_kwargs["read_at"] = timezone.now()
        queryset.update(**update_kwargs)
        return Response({"ok": True, "unread_count": 0})


class NotificationStreamAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = []
    renderer_classes = [JSONRenderer, EventStreamRenderer]

    def get(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return Response(
                {"detail": "Authentication credentials were not provided."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        last_event_id = request.headers.get("Last-Event-ID") or request.META.get(
            "HTTP_LAST_EVENT_ID"
        )
        try:
            last_id = int(last_event_id) if last_event_id is not None else None
        except (TypeError, ValueError):
            last_id = None

        response = StreamingHttpResponse(
            self._stream(request.user.id, last_id),
            content_type="text/event-stream",
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response

    @staticmethod
    def _close_connections():
        try:
            if connection.in_atomic_block:
                return
            connections.close_all()
        except DatabaseError:
            close_old_connections()

    @classmethod
    def _stream(cls, user_id, last_id):
        try:
            yield ": connected\n\n"
            cls._close_connections()

            if last_id is None:
                latest = (
                    Notification.objects.filter(recipient_id=user_id)
                    .order_by("-id")
                    .values_list("id", flat=True)
                    .first()
                )
                last_id = latest or 0
                cls._close_connections()
            else:
                pending = Notification.objects.filter(
                    recipient_id=user_id, id__gt=last_id
                ).order_by("id")
                for notification in pending:
                    last_id = notification.id
                    payload = json.dumps(serialize_notification(notification))
                    yield (
                        f"id: {notification.id}\n"
                        f"event: {notification.notification_type}\n"
                        f"data: {payload}\n\n"
                    )
                cls._close_connections()

            last_keepalive = time.monotonic()
            while True:
                now = time.monotonic()
                if now - last_keepalive >= 15:
                    yield ": keep-alive\n\n"
                    last_keepalive = now

                new_notifications = Notification.objects.filter(
                    recipient_id=user_id, id__gt=last_id
                ).order_by("id")
                for notification in new_notifications:
                    last_id = notification.id
                    payload = json.dumps(serialize_notification(notification))
                    yield (
                        f"id: {notification.id}\n"
                        f"event: {notification.notification_type}\n"
                        f"data: {payload}\n\n"
                    )
                cls._close_connections()
                time.sleep(1)
        except GeneratorExit:
            cls._close_connections()
            raise
        except Exception:
            cls._close_connections()
            raise
