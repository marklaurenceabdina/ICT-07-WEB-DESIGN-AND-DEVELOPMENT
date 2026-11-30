from app.models import Inventory, Product, VendorOrder


def vendor_products(vendor):
    return Product.objects.filter(vendor=vendor)


def vendor_inventory(vendor):
    return Inventory.objects.filter(product__vendor=vendor)


def vendor_orders(vendor):
    return VendorOrder.objects.filter(vendor=vendor)
