from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from app.models import VendorProfile
from app.permissions import IsVendor, IsVendorOwnedObject, vendor_products
from app.serializers import VendorProductPatchSerializer


class VendorProductDetailAPIView(APIView):
    permission_classes = [IsVendor, IsVendorOwnedObject]

    def get_vendor(self, request):
        return get_object_or_404(VendorProfile, user=request.user)

    def get_product(self, request, pk):
        product = get_object_or_404(vendor_products(self.get_vendor(request)), pk=pk)
        self.check_object_permissions(request, product)
        return product

    def get(self, request, pk):
        product = self.get_product(request, pk)
        return Response(
            {
                "id": product.id,
                "name": product.name,
                "slug": product.slug,
                "price": str(product.price),
                "is_active": product.is_active,
                "stock": product.inventory.quantity_on_hand,
            }
        )

    def patch(self, request, pk):
        product = self.get_product(request, pk)
        serializer = VendorProductPatchSerializer(
            product,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {
                "id": product.id,
                "name": product.name,
                "price": str(product.price),
                "is_active": product.is_active,
            }
        )
