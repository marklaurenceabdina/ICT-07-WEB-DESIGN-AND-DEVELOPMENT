from django.shortcuts import get_object_or_404, redirect, render

from app.forms import ProductForm
from app.models import Inventory, VendorProfile
from app.permissions import vendor_orders as vendor_orders_for
from app.permissions import vendor_products


def vendor_home(request):
    return render(request, "vendor/dashboard.html")


def vendor_order_list(request):
    vendor = get_object_or_404(VendorProfile, user=request.user)
    orders = vendor_orders_for(vendor).select_related("parent").prefetch_related("items")
    return render(request, "vendor/orders.html", {"orders": orders})


def vendor_product_list(request):
    vendor = get_object_or_404(VendorProfile, user=request.user)
    products = (
        vendor_products(vendor)
        .select_related("category", "inventory")
        .order_by("name")
    )
    return render(request, "vendor/products.html", {"products": products})


def vendor_product_new(request):
    vendor = get_object_or_404(VendorProfile, user=request.user)

    if request.method == "POST":
        form = ProductForm(request.POST)
        if form.is_valid():
            if vendor_products(vendor).filter(slug=form.cleaned_data["slug"]).exists():
                form.add_error("slug", "A product with this slug already exists")
            else:
                product = form.save(commit=False)
                product.vendor = vendor
                product.save()
                Inventory.objects.create(
                    product=product,
                    quantity_on_hand=form.cleaned_data["initial_stock"],
                    reorder_level=form.cleaned_data["reorder_level"],
                )
                return redirect("vendor-products")
    else:
        form = ProductForm()

    return render(request, "vendor/product_form.html", {"form": form})
