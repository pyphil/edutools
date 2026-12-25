"""Remove uploaded eduCards files that no card uses any more.

    python manage.py educards_cleanup_files            # only list the files
    python manage.py educards_cleanup_files --delete   # delete them
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.template.defaultfilters import filesizeformat
from django.utils import timezone

from eduCards.files import UPLOAD_DIR, is_in_use
from eduCards.models import CardAttachment

# A new file is written shortly before its card attachment is saved
MIN_AGE = timedelta(hours=1)


class Command(BaseCommand):
    help = (
        "Findet Dateien in eduCards, die zu keinem Beitrag mehr gehören, und löscht sie mit --delete. "
        "Nur einmal nötig für Dateien aus der Zeit, bevor eduCards sie beim Löschen selbst entfernt hat."
    )

    def add_arguments(self, parser):
        parser.add_argument('--delete', action='store_true', help='Dateien löschen statt nur anzeigen.')

    def handle(self, *args, delete, **options):
        storage = CardAttachment._meta.get_field('file').storage
        try:
            names = [UPLOAD_DIR + name for name in sorted(storage.listdir(UPLOAD_DIR)[1])]
        except FileNotFoundError:
            names = []

        newest = timezone.now() - MIN_AGE
        count = size = 0
        for name in names:
            if storage.get_modified_time(name) > newest or is_in_use(name):
                continue
            count += 1
            size += storage.size(name)
            self.stdout.write(name)
            if delete:
                storage.delete(name)

        summary = f'{count} nicht mehr verwendete Datei(en), {filesizeformat(size)}'
        if delete:
            self.stdout.write(self.style.SUCCESS(f'{summary}: gelöscht.'))
        elif count:
            self.stdout.write(f'{summary}. Zum Löschen mit --delete aufrufen.')
        else:
            self.stdout.write(f'{summary}.')
