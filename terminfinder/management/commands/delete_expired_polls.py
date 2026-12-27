from django.core.management.base import BaseCommand

from terminfinder.cleanup import delete_expired_polls
from terminfinder.models import RETENTION_DAYS, Poll


class Command(BaseCommand):
    help = (
        "Löscht Terminumfragen (inkl. personenbezogener Daten), deren letzter Termin mehr als --days Tage "
        "zurückliegt. Das geschieht auch automatisch einmal täglich beim Aufruf von eduTools; der Befehl ist "
        "nur nötig, wenn unabhängig von Seitenaufrufen gelöscht werden soll (z. B. per Cronjob)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=RETENTION_DAYS,
                            help=f"Aufbewahrung in Tagen (Standard: {RETENTION_DAYS}).")
        parser.add_argument("--dry-run", action="store_true", help="Nur anzeigen, nichts löschen.")

    def handle(self, *args, days, dry_run, **options):
        if dry_run:
            self.stdout.write(f"{Poll.objects.expired(days).count()} Umfragen würden gelöscht.")
            return
        self.stdout.write(self.style.SUCCESS(f"{delete_expired_polls(days)} Umfragen gelöscht."))
