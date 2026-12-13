"""python manage.py seed_demo — fill the database with demo users and requests.

Safe to run again: demo users are updated in place, and their requests are
deleted and recreated, so every run gives the same starting point. Data that
does not belong to demo users is never touched.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from service_requests.models import ServiceRequest

Role = User.Role
Status = ServiceRequest.Status
Priority = ServiceRequest.Priority

# Local demo password, also listed in the README. Not for real accounts.
DEFAULT_PASSWORD = "demo-pass-2026"

DEMO_USERS = [
    # username,           role,             first name, last name
    ("demo_customer", Role.CUSTOMER, "Nora", "Ivanova"),
    ("demo_customer2", Role.CUSTOMER, "Petar", "Georgiev"),
    ("demo_technician", Role.TECHNICIAN, "Ivan", "Petrov"),
    ("demo_technician2", Role.TECHNICIAN, "Maria", "Dimitrova"),
    ("demo_manager", Role.MANAGER, "Elena", "Stoyanova"),
]

DEMO_REQUESTS = [
    # title, description, address, priority, status, customer, technician
    (
        "Boiler not heating",
        "No hot water since Monday morning. The boiler display shows E119.",
        "5 Oak Road",
        Priority.HIGH,
        Status.NEW,
        "demo_customer",
        None,
    ),
    (
        "Leaking kitchen tap",
        "Slow drip from the mixer tap; the cupboard underneath is getting wet.",
        "5 Oak Road",
        Priority.LOW,
        Status.NEW,
        "demo_customer",
        None,
    ),
    (
        "Front door lock stuck",
        "Key turns only halfway. We cannot lock the door at night.",
        "5 Oak Road",
        Priority.URGENT,
        Status.ASSIGNED,
        "demo_customer",
        "demo_technician",
    ),
    (
        "Annual boiler service",
        "Yearly safety check and service for a gas combi boiler.",
        "18 Linden Street",
        Priority.NORMAL,
        Status.ASSIGNED,
        "demo_customer2",
        "demo_technician2",
    ),
    (
        "Bathroom fan not working",
        "Extractor fan makes a humming noise but does not spin.",
        "18 Linden Street",
        Priority.NORMAL,
        Status.IN_PROGRESS,
        "demo_customer2",
        "demo_technician",
    ),
    (
        "Replace broken window pane",
        "Cracked glass in the living-room window after a storm.",
        "5 Oak Road",
        Priority.HIGH,
        Status.COMPLETED,
        "demo_customer",
        "demo_technician",
    ),
    (
        "Radiator cold at the top",
        "Bedroom radiator probably needs bleeding.",
        "18 Linden Street",
        Priority.LOW,
        Status.COMPLETED,
        "demo_customer2",
        "demo_technician2",
    ),
    (
        "Install outdoor light",
        "Customer changed plans; no longer needed.",
        "18 Linden Street",
        Priority.LOW,
        Status.CANCELLED,
        "demo_customer2",
        None,
    ),
]


class Command(BaseCommand):
    help = "Create demo users (one per role, plus extras) and sample service requests."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default=DEFAULT_PASSWORD,
            help=f"Password for every demo user (default: {DEFAULT_PASSWORD}).",
        )
        parser.add_argument(
            "--with-admin",
            action="store_true",
            help="Also create demo_admin, a superuser for the Django admin.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run even when DEBUG is off. Never use this on real data.",
        )

    def handle(self, *args, password, with_admin, force, **options):
        if not settings.DEBUG and not force:
            raise CommandError(
                "Refusing to load demo data with DEBUG off: this looks like a "
                "real deployment. Use --force only if you are sure."
            )

        with transaction.atomic():
            users = self._create_users(password, with_admin)
            created = self._create_requests(users)

        self._print_summary(users, created, password)

    def _create_users(self, password, with_admin):
        rows = list(DEMO_USERS)
        if with_admin:
            rows.append(("demo_admin", Role.MANAGER, "Admin", "Demo"))

        users = {}
        for username, role, first_name, last_name in rows:
            user, _ = User.objects.update_or_create(
                username=username,
                defaults={
                    "role": role,
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": f"{username}@example.com",
                    "is_active": True,
                    "is_staff": username == "demo_admin",
                    "is_superuser": username == "demo_admin",
                },
            )
            user.set_password(password)
            user.save(update_fields=["password"])
            users[username] = user
        return users

    def _create_requests(self, users):
        demo_customers = [u for u in users.values() if u.is_customer]
        ServiceRequest.objects.filter(customer__in=demo_customers).delete()

        created = []
        for title, description, address, priority, status, customer, tech in DEMO_REQUESTS:
            request = ServiceRequest(
                title=title,
                description=description,
                address=address,
                priority=priority,
                status=status,
                customer=users[customer],
                technician=users[tech] if tech else None,
            )
            request.full_clean()  # demo data must obey the same rules as real data
            request.save()
            created.append(request)
        return created

    def _print_summary(self, users, created, password):
        self.stdout.write(self.style.SUCCESS("Demo data ready.\n"))
        self.stdout.write(f"Users (password for all: {password}):")
        for user in users.values():
            self.stdout.write(f"  {user.username:<18} {user.get_role_display()}")

        self.stdout.write(f"\nService requests: {len(created)}")
        for status in Status:
            count = sum(1 for r in created if r.status == status)
            self.stdout.write(f"  {status.label:<12} {count}")

        self.stdout.write(
            "\nNext: python manage.py runserver, then open "
            "http://127.0.0.1:8000/api/docs/"
        )
