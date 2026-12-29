from django.core.management.base import BaseCommand
from django.db.models import Count
from django.db import transaction
from healthcare.models import Appointment

class Command(BaseCommand):
    help = 'Find duplicate appointment token_numbers and regenerate for duplicates (keeps first)'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Only report duplicates, do not modify')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        duplicates = (
            Appointment.objects
            .values('token_number')
            .exclude(token_number__isnull=True)
            .annotate(cnt=Count('id'))
            .filter(cnt__gt=1)
        )

        if not duplicates:
            self.stdout.write(self.style.SUCCESS('No duplicate tokens found.'))
            return

        for entry in duplicates:
            token = entry['token_number']
            qs = Appointment.objects.filter(token_number=token).order_by('created_at')
            self.stdout.write(f"Token '{token}' has {qs.count()} appointments:")
            for i, appt in enumerate(qs):
                self.stdout.write(f"  [{i}] id={appt.id} patient={appt.patient.user.get_full_name()} created_at={appt.created_at}")

            if dry_run:
                continue

            # Keep the first, regenerate for the rest
            with transaction.atomic():
                keep = qs.first()
                rest = qs.exclude(pk=keep.pk)
                for appt in rest:
                    appt.token_number = None
                    appt.save()
                    self.stdout.write(self.style.SUCCESS(f"Regenerated token for appointment id={appt.id}: {appt.token_number}"))

        self.stdout.write(self.style.SUCCESS('Duplicate token cleanup completed.'))
