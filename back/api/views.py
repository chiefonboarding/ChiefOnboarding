from django.contrib.auth import get_user_model
from django_q.tasks import async_task
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from admin.sequences.models import Sequence
from api.tasks import assign_offboarding_sequences
from organization.models import Notification, Organization
from slack_bot.tasks import link_slack_users
from users.emails import email_new_admin_cred
from users.models import User

from .serializers import (
    EmployeeSerializer,
    SequenceSerializer,
    UserOffboardingSerializer,
    UserSerializer,
)


class UserView(generics.CreateAPIView):
    """
    API endpoint that allows users to be created
    """

    serializer_class = UserSerializer

    def perform_create(self, serializer):
        sequences = serializer.validated_data.pop("sequences", None)
        # Default back to the organization timezone if not provided
        role = serializer.validated_data["role"]
        org = Organization.object.get()
        serializer.validated_data["timezone"] = serializer.validated_data.get(
            "timezone", org.timezone
        )
        serializer.validated_data["language"] = serializer.validated_data.get(
            "language", org.language
        )
        if role == get_user_model().Role.NEWHIRE:
            serializer.validated_data["start_day"] = serializer.validated_data.get(
                "start_day", org.current_datetime.date()
            )

        user = serializer.save()

        if role == get_user_model().Role.NEWHIRE:
            # Add sequences to new hire
            if sequences is not None:
                sequences = Sequence.objects.filter(id__in=sequences)
                user.add_sequences(sequences)

            # Send credentials email if the user was created after their start day
            org = Organization.object.get()
            new_hire_datetime = user.get_local_time()
            if (
                new_hire_datetime.date() >= user.start_day
                and new_hire_datetime.hour >= 7
                and new_hire_datetime.weekday() < 5
                and org.new_hire_email
            ):
                async_task(
                    "users.tasks.send_new_hire_credentials",
                    user.id,
                    task_name=f"Send login credentials: {user.full_name}",
                )

            # Linking user in Slack and sending welcome message (if exists)
            link_slack_users([user])
            # Update user total todo items
            user.update_progress()

            notification_type = Notification.Type.ADDED_NEWHIRE
        if role in [get_user_model().Role.ADMIN, get_user_model().Role.MANAGER]:
            async_task(
                email_new_admin_cred,
                user,
                task_name=f"Send login credentials: {user.full_name}",
            )
            if role == get_user_model().Role.ADMIN:
                notification_type = Notification.Type.ADDED_ADMIN
            else:
                notification_type = Notification.Type.ADDED_MANAGER

        if role != get_user_model().Role.OTHER:
            Notification.objects.create(
                notification_type=notification_type,
                extra_text=user.full_name,
                created_by=self.request.user,
                created_for=user,
            )


class UserOffboardingView(APIView):
    """
    API endpoint that allows users to be offboarded
    """

    def post(self, request):
        serializer = UserOffboardingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        sequence_ids = serializer.validated_data.pop("sequences", [])
        offboarding_date = serializer.validated_data.pop("termination_date")
        user = serializer.validated_data.pop("user")
        user.conditions.all().delete()
        user.termination_date = offboarding_date
        user.save()
        async_task(
            assign_offboarding_sequences,
            user,
            sequence_ids,
        )
        return Response(status=status.HTTP_200_OK)


class EmployeeView(generics.ListAPIView):
    """
    API endpoint that lists all employees, optionally filtered by status
    (`all`, `active` or `offboarded`)
    """

    queryset = User.objects.all().order_by("id")
    serializer_class = EmployeeSerializer

    def get_queryset(self):
        employee_status = self.request.query_params.get("status", "all")
        if employee_status not in ["all", "active", "offboarded"]:
            raise ValidationError({"status": "Must be one of: all, active, offboarded"})
        return super().get_queryset().filter_by_status(employee_status)


class SequenceView(generics.ListAPIView):
    """
    API endpoint that lists all sequences
    """

    queryset = Sequence.objects.all().order_by("id")
    serializer_class = SequenceSerializer
