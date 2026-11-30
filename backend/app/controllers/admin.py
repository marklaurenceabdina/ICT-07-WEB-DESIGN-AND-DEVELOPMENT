from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import ApprovalStatus, VendorProfile


class VendorApprovalAPIView(APIView):
    ACTIONS = {
        "approve": ApprovalStatus.APPROVED,
        "suspend": ApprovalStatus.SUSPENDED,
    }

    def post(self, request, pk):
        action = request.data.get("action")
        if action not in self.ACTIONS:
            return Response(
                {"detail": "action must be approve or suspend"},
                status=400,
            )

        vendor = get_object_or_404(VendorProfile, pk=pk)
        vendor.approval_status = self.ACTIONS[action]
        vendor.save(update_fields=["approval_status", "updated_at"])

        return Response(
            {
                "id": vendor.id,
                "company_name": vendor.company_name,
                "approval_status": vendor.approval_status,
            }
        )
