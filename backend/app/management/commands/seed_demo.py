from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from app.models import (
    ApprovalStatus,
    Category,
    CustomUser,
    Inventory,
    Product,
    Role,
    VendorProfile,
)
from app.notifications.services import queue_sample_notifications

CATEGORIES = [
    ("Electronics", "electronics", "Computers, components, and electronic devices"),
    ("Office Supplies", "office-supplies", "Stationery and office consumables"),
    ("Industrial", "industrial", "Tools, safety equipment, and industrial supplies"),
    ("Networking", "networking", "Routers, switches, cables, and network accessories"),
    ("Furniture", "furniture", "Desks, chairs, and workspace furniture"),
]

USERS = [
    {
        "username": "admin",
        "email": "admin@example.com",
        "password": "AdminPass123!",
        "role": Role.ADMIN,
        "is_staff": True,
        "is_superuser": True,
    },
    {
        "username": "vendor1",
        "email": "vendor1@example.com",
        "password": "VendorPass123!",
        "role": Role.VENDOR,
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "username": "vendor2",
        "email": "vendor2@example.com",
        "password": "VendorPass123!",
        "role": Role.VENDOR,
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "username": "customer",
        "email": "customer@example.com",
        "password": "CustomerPass123!",
        "role": Role.CUSTOMER,
        "is_staff": False,
        "is_superuser": False,
    },
]

VENDORS = [
    {
        "user": "vendor1",
        "company_name": "Northline Electronics",
        "slug": "northline-electronics",
        "description": "Business laptops, docking stations, and workspace electronics.",
        "contact_email": "sales@northline.example.com",
        "phone": "+10000000001",
    },
    {
        "user": "vendor2",
        "company_name": "Core Supply Co.",
        "slug": "core-supply-co",
        "description": "Office, industrial, and networking supplies for growing teams.",
        "contact_email": "sales@coresupply.example.com",
        "phone": "+10000000002",
    },
]

PRODUCTS = [
    {
        "vendor": "northline-electronics",
        "category": "electronics",
        "name": "Business Laptop 14",
        "slug": "business-laptop-14",
        "description": "14-inch business laptop with 16 GB RAM and 512 GB SSD.",
        "price": "899.00",
        "stock": 12,
        "reorder": 3,
    },
    {
        "vendor": "northline-electronics",
        "category": "electronics",
        "name": "USB-C Docking Station",
        "slug": "usb-c-docking-station",
        "description": "Dual-display docking station with power delivery.",
        "price": "129.50",
        "stock": 2,
        "reorder": 5,
    },
    {
        "vendor": "core-supply-co",
        "category": "office-supplies",
        "name": "A4 Copy Paper Box",
        "slug": "a4-copy-paper-box",
        "description": "Five reams of 80 gsm A4 copy paper.",
        "price": "32.00",
        "stock": 40,
        "reorder": 10,
    },
    {
        "vendor": "core-supply-co",
        "category": "industrial",
        "name": "Safety Gloves Pack",
        "slug": "safety-gloves-pack",
        "description": "Pack of ten cut-resistant safety gloves.",
        "price": "18.75",
        "stock": 3,
        "reorder": 5,
    },
    {
        "vendor": "core-supply-co",
        "category": "networking",
        "name": "Cat6 Cable 10m",
        "slug": "cat6-cable-10m",
        "description": "Shielded Cat6 ethernet cable, 10 metres.",
        "price": "24.00",
        "stock": 25,
        "reorder": 5,
    },
]


class Command(BaseCommand):
    help = "Seed demo marketplace data"

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for spec in USERS:
            user, _ = CustomUser.objects.get_or_create(
                username=spec["username"],
                defaults={"email": spec["email"], "role": spec["role"]},
            )
            user.email = spec["email"]
            user.role = spec["role"]
            user.is_staff = spec["is_staff"]
            user.is_superuser = spec["is_superuser"]
            user.set_password(spec["password"])
            user.save()
            users[spec["username"]] = user

        for name, slug, description in CATEGORIES:
            Category.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "description": description},
            )

        vendors = {}
        for spec in VENDORS:
            vendor, _ = VendorProfile.objects.get_or_create(
                user=users[spec["user"]],
                defaults={
                    "company_name": spec["company_name"],
                    "slug": spec["slug"],
                },
            )
            vendor.company_name = spec["company_name"]
            vendor.slug = spec["slug"]
            vendor.description = spec["description"]
            vendor.contact_email = spec["contact_email"]
            vendor.phone = spec["phone"]
            vendor.approval_status = ApprovalStatus.APPROVED
            vendor.save()
            vendors[spec["slug"]] = vendor

        for spec in PRODUCTS:
            product, _ = Product.objects.get_or_create(
                vendor=vendors[spec["vendor"]],
                slug=spec["slug"],
                defaults={
                    "category": Category.objects.get(slug=spec["category"]),
                    "name": spec["name"],
                    "price": Decimal(spec["price"]),
                },
            )
            product.category = Category.objects.get(slug=spec["category"])
            product.name = spec["name"]
            product.description = spec["description"]
            product.price = Decimal(spec["price"])
            product.is_active = True
            product.save()
            Inventory.objects.update_or_create(
                product=product,
                defaults={
                    "quantity_on_hand": spec["stock"],
                    "reorder_level": spec["reorder"],
                },
            )

        queue_sample_notifications()
        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully"))
