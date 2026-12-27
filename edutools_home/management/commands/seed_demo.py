"""
Erzeugt Beispieldaten für die lokale Entwicklung.

    python manage.py seed_demo            # Beispieldaten anlegen (idempotent)
    python manage.py seed_demo --flush    # vorher alle Inhaltsdaten der Apps löschen

Angelegte Test-Logins (nur für die lokale Entwicklung!), am Ende auch auf der Konsole aufgelistet:
    admin  / demo1234   (Superuser)
    mueller, schmidt, weber / demo1234   (normale Lehrkräfte mit Kürzel, Gruppe "teachers")
    bibliothek / demo1234   (Gruppe "library_admin")
    termine    / demo1234   (Gruppe "appointment_admin")
    angebote   / demo1234   (Gruppe "activity_admin")
    agwahl     / demo1234   (Gruppe "clubs_admin")
"""
import random
import uuid
from datetime import datetime, time, timedelta
from functools import partial
from io import BytesIO, StringIO
from itertools import islice

import qrcode
from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import UserProfile
from activity.models import Activity, ActivityBlock, ActivitySetting, BookedActivity
from appointment.models import Appointment, AppointmentMail, AppointmentSetting
from buchungstool.models import FAQ, Booking, Category, Room
from buchungstool_settings.models import Setting
from clubs.models import Club, ClubChoice, ClubSetting
from clubs.models import Student as ClubStudent
from devicelist.models import Device, DevicelistEntry, Status
from dsb.models import DsbName, Key
from eduCards.management.commands.educards_demo import create_board
from eduCards.models import CardsPage
from edutools_home.groups import DEFAULT_GROUPS
from edutools_home.models import EdutoolsSetting
from library_manager.models import (
    InventoryItem, LibraryBorrowedItem, LibraryCategoryShelfmark, LibraryLocation, LibraryStatus,
)
from mkr.models import Fach, Kompetenzkarte
from qrcode_generator.models import QRCodeModel
from terminfinder.models import Participant, Poll, TimeOption, Vote
from upload.models import UploadKey, UploadLaufband
from userlist.models import Userlist
from WLANCodesWebApp.models import AllowedEmail, Code, Config, Student

PASSWORD = 'demo1234'

FIRSTNAMES = ['Lena', 'Jonas', 'Mia', 'Paul', 'Emma', 'Ben', 'Hannah', 'Luca', 'Sophie', 'Finn',
              'Lea', 'Noah', 'Marie', 'Elias', 'Emilia', 'Leon', 'Clara', 'Anton', 'Ida', 'Theo']
SURNAMES = ['Becker', 'Hoffmann', 'Schulz', 'Koch', 'Richter', 'Klein', 'Wolf', 'Neumann',
            'Schwarz', 'Braun', 'Zimmermann', 'Krüger', 'Hartmann', 'Lange', 'Werner']
GROUPS = ['5a', '5b', '6a', '6c', '7b', '8a', '9c', '10a', 'EF', 'Q1']

TEACHERS = [
    ('mueller', 'Anna', 'Müller', 'MÜL'),
    ('schmidt', 'Thomas', 'Schmidt', 'SMT'),
    ('weber', 'Julia', 'Weber', 'WEB'),
]
# weitere Konten: Benutzername, Vorname, Nachname, Gruppen
OTHER_ACCOUNTS = [
    ('bibliothek', 'Bea', 'Bücher', ['library_admin', 'teachers']),
    ('termine', 'Tim', 'Termin', ['appointment_admin']),
    ('angebote', 'Anja', 'Angebot', ['activity_admin']),
    ('agwahl', 'Alex', 'Arbeitsgemeinschaft', ['clubs_admin']),
]

CODES_PER_TYPE = 300  # vorrätige WLAN-Codes je Laufzeit

QR_CODES = ['https://www.schule.example/', 'https://www.schule.example/elternbrief',
            'https://de.wikipedia.org/wiki/QR-Code']

# Bücher je Bereich: Jugendbuch, Sachbuch, Klassiker, Comic
YOUTH, NONFICTION, CLASSIC, COMIC = range(4)
LIBRARY_BOOKS = [
    ('Michael Ende', 'Momo', YOUTH),
    ('Michael Ende', 'Die unendliche Geschichte', YOUTH),
    ('Cornelia Funke', 'Tintenherz', YOUTH),
    ('Cornelia Funke', 'Herr der Diebe', YOUTH),
    ('Cornelia Funke', 'Drachenreiter', YOUTH),
    ('Kirsten Boie', 'Ritter Trenk', YOUTH),
    ('Wolfgang Herrndorf', 'Tschick', YOUTH),
    ('Andreas Steinhöfel', 'Rico, Oskar und die Tieferschatten', YOUTH),
    ('Erich Kästner', 'Emil und die Detektive', YOUTH),
    ('Erich Kästner', 'Das fliegende Klassenzimmer', YOUTH),
    ('Otfried Preußler', 'Krabat', YOUTH),
    ('Mirjam Pressler', 'Bitterschokolade', YOUTH),
    ('Astrid Lindgren', 'Ronja Räubertochter', YOUTH),
    ('Astrid Lindgren', 'Die Brüder Löwenherz', YOUTH),
    ('Morton Rhue', 'Die Welle', YOUTH),
    ('Louis Sachar', 'Löcher', YOUTH),
    ('Suzanne Collins', 'Die Tribute von Panem', YOUTH),
    ('John Green', 'Das Schicksal ist ein mieser Verräter', YOUTH),
    ('J. K. Rowling', 'Harry Potter und der Stein der Weisen', YOUTH),
    ('John Boyne', 'Der Junge im gestreiften Pyjama', YOUTH),
    ('Raquel J. Palacio', 'Wunder', YOUTH),
    ('Ursula Poznanski', 'Erebos', YOUTH),
    ('Markus Zusak', 'Die Bücherdiebin', YOUTH),
    ('Judith Kerr', 'Als Hitler das rosa Kaninchen stahl', YOUTH),
    ('Gudrun Pausewang', 'Die Wolke', YOUTH),
    ('Jostein Gaarder', 'Sofies Welt', YOUTH),
    ('Stephen Hawking', 'Eine kurze Geschichte der Zeit', NONFICTION),
    ('Bill Bryson', 'Eine kurze Geschichte von fast allem', NONFICTION),
    ('Yuval Noah Harari', 'Eine kurze Geschichte der Menschheit', NONFICTION),
    ('Ernst H. Gombrich', 'Eine kurze Weltgeschichte für junge Leser', NONFICTION),
    ('Neil MacGregor', 'Eine Geschichte der Welt in 100 Objekten', NONFICTION),
    ('Giulia Enders', 'Darm mit Charme', NONFICTION),
    ('Simon Singh', 'Fermats letzter Satz', NONFICTION),
    ('Simon Singh', 'Geheime Botschaften', NONFICTION),
    ('Hans Magnus Enzensberger', 'Der Zahlenteufel', NONFICTION),
    ('Peter Wohlleben', 'Das geheime Leben der Bäume', NONFICTION),
    ('Carl Sagan', 'Unser Kosmos', NONFICTION),
    ('Anne Frank', 'Tagebuch', NONFICTION),
    ('Hergé', 'Tim und Struppi: Reiseziel Mond', COMIC),
    ('Hergé', 'Tim und Struppi: Der geheimnisvolle Stern', COMIC),
    ('René Goscinny', 'Asterix der Gallier', COMIC),
    ('René Goscinny', 'Asterix und Kleopatra', COMIC),
    ('René Goscinny', 'Asterix als Legionär', COMIC),
    ('Art Spiegelman', 'Maus', COMIC),
    ('Marjane Satrapi', 'Persepolis', COMIC),
]
# steht mehrfach im Archiv (frühere Klassensätze)
ARCHIVE_BOOKS = [
    ('Johann Wolfgang von Goethe', 'Faust I'),
    ('Johann Wolfgang von Goethe', 'Die Leiden des jungen Werthers'),
    ('Friedrich Schiller', 'Die Räuber'),
    ('Friedrich Schiller', 'Kabale und Liebe'),
    ('Friedrich Schiller', 'Wilhelm Tell'),
    ('Friedrich Schiller', 'Maria Stuart'),
    ('Gotthold Ephraim Lessing', 'Nathan der Weise'),
    ('Gotthold Ephraim Lessing', 'Emilia Galotti'),
    ('Heinrich von Kleist', 'Der zerbrochne Krug'),
    ('Georg Büchner', 'Woyzeck'),
    ('Theodor Fontane', 'Effi Briest'),
    ('Theodor Storm', 'Der Schimmelreiter'),
    ('Gottfried Keller', 'Kleider machen Leute'),
    ('Annette von Droste-Hülshoff', 'Die Judenbuche'),
    ('E. T. A. Hoffmann', 'Der Sandmann'),
    ('Franz Kafka', 'Die Verwandlung'),
    ('Franz Kafka', 'Der Process'),
    ('Thomas Mann', 'Buddenbrooks'),
    ('Hermann Hesse', 'Unterm Rad'),
    ('Hermann Hesse', 'Der Steppenwolf'),
    ('Bertolt Brecht', 'Mutter Courage und ihre Kinder'),
    ('Bertolt Brecht', 'Der kaukasische Kreidekreis'),
    ('Max Frisch', 'Andorra'),
    ('Max Frisch', 'Homo faber'),
    ('Friedrich Dürrenmatt', 'Die Physiker'),
    ('Friedrich Dürrenmatt', 'Der Besuch der alten Dame'),
    ('Carl Zuckmayer', 'Der Hauptmann von Köpenick'),
    ('Erich Maria Remarque', 'Im Westen nichts Neues'),
    ('Anna Seghers', 'Das siebte Kreuz'),
    ('William Shakespeare', 'Romeo und Julia'),
    ('William Shakespeare', 'Hamlet'),
    ('George Orwell', 'Farm der Tiere'),
    ('George Orwell', '1984'),
    ('William Golding', 'Herr der Fliegen'),
]
ARCHIVE_COPIES = 3

# Board für admin, Aufbau wie BOARDS in eduCards/management/commands/educards_demo.py
ADMIN_BOARD = {
    'title': 'Digitale Schule: Ideen im Kollegium',
    'icon': '💡', 'background': 'mint', 'layout': CardsPage.LAYOUT_COLUMNS,
    'description': 'Was läuft gut, wo hakt es, was wünschen wir uns? Sammlung für die nächste Lehrerkonferenz.',
    'columns': [
        ('Läuft gut', '#2f9e44', '', [
            ('iPad-Koffer buchen', '<p>Die Buchung über das <strong>Buchungstool</strong> klappt reibungslos.</p>',
             {'color': 'green', 'author': 'Anna Müller', 'likes': 6, 'age': 2600}),
            ('Terminfinder', '<p>Fachkonferenzen sind jetzt in einem Tag abgestimmt.</p>',
             {'author': 'Thomas Schmidt', 'likes': 4, 'age': 1500}),
        ]),
        ('Hier hakt es', '#f59f00', 'Bitte möglichst mit Raum und Gerät', [
            ('WLAN in Raum 210', '<p>In der letzten Reihe bricht die Verbindung ab.</p>',
             {'color': 'orange', 'author': 'Julia Weber', 'likes': 3, 'age': 1300,
              'comments': [('teacher', 'Danke, der Access Point wird in den Ferien getauscht.')]}),
            ('Stifte sind oft leer', '<p>Können wir eine Ladestation im Lehrerzimmer aufstellen?</p>',
             {'color': 'yellow', 'author': 'Anna Müller', 'likes': 5, 'age': 700}),
        ]),
        ('Ideen & Wünsche', '#1c7ed6', '', [
            ('Kurzfortbildung eduCards', '<ul><li>Board anlegen</li><li>QR-Code zeigen</li><li>Beiträge freigeben</li></ul>',
             {'teacher': True, 'pinned': True, 'color': 'blue', 'likes': 8, 'age': 2800}),
            ('Material teilen', '<p>Ein gemeinsames Board pro Fachschaft wäre hilfreich.</p>',
             {'author': 'Bea Bücher', 'color': 'purple', 'likes': 2, 'age': 300}),
        ]),
    ],
}


def school_days(start, count):
    """Liefert `count` Werktage ab `start` (inkl.)."""
    days, d = [], start
    while len(days) < count:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


class Command(BaseCommand):
    help = 'Erzeugt Beispieldaten (Benutzer, Räume, Buchungen, Bibliothek, Termine, ...) für die Entwicklung.'

    def add_arguments(self, parser):
        parser.add_argument('--flush', action='store_true',
                            help='Vorher alle Inhaltsdaten der Apps löschen (Benutzer bleiben erhalten).')
        parser.add_argument('--seed', type=int, default=42, help='Zufalls-Seed für reproduzierbare Daten.')

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('seed_demo ist nur mit DEBUG=True erlaubt.')
        random.seed(options['seed'])
        self.today = timezone.localdate()
        self.monday = self.today - timedelta(days=self.today.weekday())

        with transaction.atomic():
            if options['flush']:
                self.flush()
            self.users()
            self.settings()
            self.rooms_and_bookings()
            self.devicelist()
            self.wlan()
            self.library()
            self.appointments()
            self.activities()
            self.mkr()
            self.misc()
            self.clubs()
            self.polls()
            # zuletzt, weil dabei Dateien im media-Ordner entstehen
            self.qr_codes()
            self.educards()
        self.stdout.write(self.style.SUCCESS('Beispieldaten angelegt.'))
        self.show_accounts()

    def show_accounts(self):
        self.stdout.write('\nTest-Konten:')
        row = '  {:<12} {:<18} {:<7} {}'.format
        self.stdout.write(row('Benutzer', 'Passwort', 'Kürzel', 'Rolle'))
        roles = [('admin', 'Admin')] + [(t[0], 'normale Lehrkraft') for t in TEACHERS]
        roles += [(a[0], ', '.join(a[3])) for a in OTHER_ACCOUNTS]
        for username, role in roles:
            user = User.objects.select_related('userprofile').get(username=username)
            profile = getattr(user, 'userprofile', None)
            # das Konto kann schon vorher mit einem anderen Passwort angelegt worden sein
            password = PASSWORD if user.check_password(PASSWORD) else '(eigenes Passwort)'
            self.stdout.write(row(username, password, profile.abbr if profile else '–', role))

    def log(self, msg):
        self.stdout.write('  ' + msg)

    # ------------------------------------------------------------------
    def flush(self):
        for model in [LibraryBorrowedItem, InventoryItem, LibraryCategoryShelfmark, LibraryLocation,
                      LibraryStatus, DevicelistEntry, Booking, Userlist, Room, Category, FAQ,
                      BookedActivity, Activity, ActivityBlock, ActivitySetting, Appointment,
                      AppointmentMail, AppointmentSetting, Kompetenzkarte, Fach, Student, Code,
                      Config, AllowedEmail, UploadLaufband, UploadKey, DsbName, Key,
                      ClubChoice, ClubStudent, Club, ClubSetting, Poll, CardsPage]:
            model.objects.all().delete()
        # QR-Codes löschen ihre Bilder nicht selbst
        images = [code.image for code in QRCodeModel.objects.all() if code.image]
        QRCodeModel.objects.all().delete()
        for image in images:
            transaction.on_commit(partial(image.storage.delete, image.name))
        self.log('Bestehende Inhaltsdaten gelöscht.')

    def users(self):
        groups = {n: Group.objects.get_or_create(name=n)[0]
                  for n in DEFAULT_GROUPS}

        def make(username, first, last, *, superuser=False, group_names=()):
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.first_name, user.last_name = first, last
                user.email = f'{username}@schule.example'
                user.is_staff = user.is_superuser = superuser
                user.set_password(PASSWORD)
                user.save()
            for g in group_names:
                user.groups.add(groups[g])
            return user

        make('admin', 'Admin', 'eduTools', superuser=True)
        for username, first, last, abbr in TEACHERS:
            user = make(username, first, last, group_names=['teachers'])
            UserProfile.objects.get_or_create(user=user, defaults={'abbr': abbr, 'email': user.email})
        for username, first, last, group_names in OTHER_ACCOUNTS:
            make(username, first, last, group_names=group_names)
        self.log(f'{User.objects.count()} Benutzer.')

    def settings(self):
        # Der Eintrag entsteht schon bei migrate: nur ausfüllen, was noch leer ist
        setting = EdutoolsSetting.objects.get_or_create(name='settings')[0]
        for field, value in {
            'institution': 'Demo-Gesamtschule',
            'login_hint': 'Demo-Login: admin / ' + PASSWORD,
            'legal_notice': 'https://schule.example/impressum',
            'privacy_policy': 'https://schule.example/datenschutz',
        }.items():
            if not getattr(setting, field):
                setattr(setting, field, value)
        setting.save()
        Setting.objects.get_or_create(name='settings', defaults={
            'email_to': 'it@schule.example',
            'dsb_link': 'https://schule.example/dsb',
            'mkr_link': 'https://medienkompetenzrahmen.nrw',
            'info_frontpage': '<p>Willkommen im <strong>Demo-Buchungstool</strong>. '
                              'Alle Daten sind Beispieldaten.</p>',
        })
        self.log('Einstellungen.')

    def rooms_and_bookings(self):
        if Room.objects.exists():
            self.log('Räume existieren bereits – übersprungen.')
            return
        cats = [Category.objects.create(name=n, position=i + 1, color=c, column_break=(i == 1))
                for i, (n, c) in enumerate([('iPad-Koffer', '#d6eaf8'), ('Computerräume', '#d5f5e3'),
                                            ('Fachräume', '#fdebd0')])]
        rooms_def = [
            (cats[0], 'K1', 'Koffer 1', 'iPad-Koffer Gebäude A', '16'),
            (cats[0], 'K2', 'Koffer 2', 'iPad-Koffer Gebäude B', '16'),
            (cats[1], 'PC1', 'Raum 104', 'Computerraum 1', ''),
            (cats[1], 'PC2', 'Raum 210', 'Computerraum 2', ''),
            (cats[2], 'NW1', 'Raum 301', 'Physik mit Beamer', ''),
            (cats[2], 'AULA', 'Aula', 'Aula mit Bühnentechnik', ''),
        ]
        rooms = []
        pos = 1
        for cat in cats:
            members = [r for r in rooms_def if r[0] is cat]
            for i, (_, short, name, desc, count) in enumerate(members):
                rooms.append(Room.objects.create(
                    category=cat, short_name=short, room=name, description=desc, device_count=count,
                    position=pos, is_first_of_category=(i == 0), is_last_of_category=(i == len(members) - 1)))
                pos += 1
        rooms[0].alert = '<p>Ladekabel von iPad 07 fehlt.</p>'
        rooms[0].save()

        FAQ.objects.create(question='Wie buche ich einen iPad-Koffer?',
                           answer='<p>Raum wählen, freie Stunde anklicken und Lerngruppe eintragen.</p>')
        FAQ.objects.create(question='Wie melde ich einen Schaden?',
                           answer='<p>Über die Geräteliste des Raums einen neuen Eintrag anlegen.</p>')

        abbrs = [t[3] for t in TEACHERS]
        days = school_days(self.monday - timedelta(days=7), 15)  # letzte, diese und nächste Woche
        count = 0
        for room in rooms:
            for day in days:
                for std in random.sample(range(1, 8), k=random.randint(1, 3)):
                    b = Booking(room=room.short_name, krzl=random.choice(abbrs),
                                lerngruppe=random.choice(GROUPS), datum=day, stunde=std)
                    if room.device_count:
                        names = random.sample(FIRSTNAMES, k=8)
                        for n, first in enumerate(names, start=1):
                            setattr(b, f'iPad_{n:02d}', f'{first} {random.choice(SURNAMES)}')
                            setattr(b, f'pen_{n:02d}', random.choice(['', 'x']))
                    b.save()
                    count += 1
        # eine Serienbuchung: jeden Montag 3. Stunde in K2
        series = uuid.uuid4().hex
        for w in range(4):
            d = self.monday + timedelta(weeks=w)
            Booking.objects.filter(room='K2', datum=d, stunde=3).delete()
            Booking.objects.create(room='K2', krzl='WEB', lerngruppe='Informatik 8a',
                                   datum=d, stunde=3, series_id=series)
            count += 1
        # Einträge für die heutige Nutzerliste
        for b in Booking.objects.filter(datum=self.today, room__in=['K1', 'K2']):
            Userlist.objects.create(short_name=b.room, lerngruppe=b.lerngruppe, datum=b.datum,
                                    stunde=b.stunde, krzl=b.krzl, created=timezone.now())
        self.log(f'{len(rooms)} Räume, {count} Buchungen.')

    def devicelist(self):
        # entspricht buchungstool.views.first_run()
        for i in range(1, 17):
            Device.objects.get_or_create(dbname=f'iPad_{i:02d}', defaults={'device': f'iPad {i:02d}', 'position': i})
            Device.objects.get_or_create(dbname=f'pen_{i:02d}', defaults={'device': f'Stift {i:02d}', 'position': i})
        statuses = {}
        for s, c in [('offen', 'text-danger'), ('in Bearbeitung', 'text-warning'),
                     ('gelöst', 'text-success'), ('irreparabel', 'text-danger')]:
            statuses[s] = Status.objects.get_or_create(status=s, defaults={'color': c})[0]
        if DevicelistEntry.objects.exists() or not Room.objects.filter(short_name='K1').exists():
            return
        rooms = list(Room.objects.filter(short_name__in=['K1', 'K2']))
        problems = ['Display gesprungen', 'Akku lädt nicht', 'Stift koppelt nicht',
                    'Hülle beschädigt', 'WLAN-Verbindung bricht ab', 'Ladekabel fehlt']
        for i, text in enumerate(problems):
            status = random.choice(list(statuses.values()))
            DevicelistEntry.objects.create(
                room=random.choice(rooms), device=Device.objects.get(dbname=f'iPad_{i + 3:02d}'),
                datum=self.today - timedelta(days=random.randint(1, 40)), stunde=random.randint(1, 7),
                beschreibung=text, krzl=random.choice(TEACHERS)[3], status=status,
                behoben='WEB' if status.status == 'gelöst' else '')
        self.log(f'{DevicelistEntry.objects.count()} Schadensmeldungen.')

    def wlan(self):
        for name, setting, text in [
            ('mail_text', '', 'Hallo #NAME#,\n\ndein WLAN-Code lautet: #CODE#\n\nViele Grüße'),
            ('lnk_controller', 'https://wlan-controller.schule.example', None),
            ('access', 'demo-access-key', None),
        ]:
            Config.objects.get_or_create(name=name, defaults={'setting': setting, 'text': text})
        AllowedEmail.objects.get_or_create(school='Demo-Gesamtschule',
                                           defaults={'emails': '@schule.example'})
        if Code.objects.exists():
            return
        durations = [('h', 1), ('h', 2), ('d', 1), ('y', 1)]
        # sample() liefert keine Zahl doppelt
        numbers = iter(random.sample(range(10 ** 10), CODES_PER_TYPE * len(durations)))
        Code.objects.bulk_create(
            Code(code=f'{number // 10 ** 5:05d}-{number % 10 ** 5:05d}', type=typ, duration=dur)
            for typ, dur in durations for number in islice(numbers, CODES_PER_TYPE))
        for i in range(12):
            first, last = random.choice(FIRSTNAMES), random.choice(SURNAMES)
            Student.objects.create(name=last, firstname=first, group=random.choice(GROUPS)[:3],
                                   email=f'{first.lower()}{i}@schule.example'[:30],
                                   date=timezone.now() - timedelta(days=random.randint(0, 60)) if i % 2 else None,
                                   code=f'{random.randint(0, 99999):05d}-{random.randint(0, 99999):05d}' if i % 2 else None)
        self.log(f'{Code.objects.count()} WLAN-Codes, {Student.objects.count()} Schüler:innen.')

    def library(self):
        if InventoryItem.objects.exists():
            return
        cats = [LibraryCategoryShelfmark.objects.create(category=c, shelfmark=s) for c, s in
                [('Jugendbuch', 'JB'), ('Sachbuch', 'SB'), ('Klassiker', 'KL'), ('Comic', 'CO')]]
        locs = [LibraryLocation.objects.create(name=n) for n in ['Bibliothek', 'Lehrerzimmer', 'Archiv']]
        stats = {n: LibraryStatus.objects.create(name=n) for n in ['verfügbar', 'beschädigt', 'verschwunden']}
        library, staff_room, archive = locs
        # jedes neunte Buch steht im Lehrerzimmer
        books = [(author, title, cat, staff_room if n % 9 == 0 else library)
                 for n, (author, title, cat) in enumerate(LIBRARY_BOOKS, start=1)]
        books += [(author, title, CLASSIC, archive) for author, title in ARCHIVE_BOOKS for _ in range(ARCHIVE_COPIES)]
        items = []
        for n, (author, title, cat, location) in enumerate(books, start=1):
            status, notes = 'verfügbar', ''
            if n % 25 == 7:
                status, notes = 'beschädigt', 'Einband lose'
            elif n % 40 == 0:
                status = 'verschwunden'
            items.append(InventoryItem.objects.create(
                author=author, title=title, category_shelfmark=cats[cat], inventory_number=n,
                location=location, status=stats[status], notes=notes))
        borrowable = [i for i in items if i.location == library and i.status == stats['verfügbar']]
        for item in random.sample(borrowable, 10):
            borrowed = self.today - timedelta(days=random.randint(5, 40))
            LibraryBorrowedItem.objects.create(
                first_name=random.choice(FIRSTNAMES), surname=random.choice(SURNAMES),
                school_class=random.choice(GROUPS), book=item, borrowing_date=borrowed,
                return_date=borrowed + timedelta(days=21))  # teils überfällig
        in_archive = sum(item.location == archive for item in items)
        self.log(f'{len(items)} Bücher (davon {in_archive} im Archiv), 10 Ausleihen.')

    def appointments(self):
        AppointmentSetting.objects.get_or_create(title='Anmeldung Jahrgang 5', defaults={
            'description': 'Bitte wählen Sie einen Termin für das Anmeldegespräch.', 'show_empty_days': True})
        AppointmentMail.objects.get_or_create(id=1, defaults={
            'mail_text': 'Guten Tag,\n\nIhr Termin für #KIND# ist am #DATUM# um #UHRZEIT#.\n\nMit freundlichen Grüßen',
            'mail_text_reminder': 'Guten Tag,\n\nwir erinnern an Ihren Termin für #KIND# am #DATUM# um #UHRZEIT#.'})
        if Appointment.objects.exists():
            return
        primaries = ['GS Am Park', 'GS Lindenweg', 'Marienschule', 'GS Sonnenhügel']
        for day in school_days(self.today + timedelta(days=1), 3):
            for slot in range(12):
                t = (datetime.combine(day, time(14, 0)) + timedelta(minutes=20 * slot)).time()
                a = Appointment(date=day, time=t)
                if random.random() < 0.4:
                    first, last = random.choice(FIRSTNAMES), random.choice(SURNAMES)
                    a.student_name = f'{first} {last}'
                    a.parents_name = f'Familie {last}'
                    a.primary_school = random.choice(primaries)
                    a.email = f'{last.lower()}@example.org'
                    a.phone = f'0201 {random.randint(100000, 999999)}'
                a.save()
        self.log(f'{Appointment.objects.count()} Termine.')

    def activities(self):
        ActivitySetting.objects.get_or_create(id=1, defaults={'title': 'Tag der offenen Tür', 'booking_open': True})
        if ActivityBlock.objects.exists():
            return
        blocks = [ActivityBlock.objects.create(name=n, order=i) for i, n in
                  enumerate(['Block 1 (9:00–10:00)', 'Block 2 (10:30–11:30)', 'Block 3 (12:00–13:00)'])]
        acts = [Activity.objects.create(offer_1=first, offer_2=second, order=i) for i, (first, second) in enumerate([
            ('Chemie-Experimente', 'Sport-Parcours'), ('Roboter programmieren', 'Kunstwerkstatt'),
            ('Schnupperunterricht Englisch', 'Schulgarten'), ('Kunstwerkstatt', 'Chemie-Experimente'),
            ('Sport-Parcours', 'Theater-Workshop'), ('Musik ausprobieren', 'Roboter programmieren')])]
        for _ in range(25):
            last = random.choice(SURNAMES)
            BookedActivity.objects.create(block=random.choice(blocks), activity=random.choice(acts),
                                          student_name=f'{random.choice(FIRSTNAMES)} {last}',
                                          parents_name=f'Familie {last}')
        self.log(f'{len(blocks)} Blöcke, {len(acts)} Angebote, 25 Anmeldungen.')

    def mkr(self):
        if Kompetenzkarte.objects.exists():
            return
        faecher = {n: Fach.objects.create(fach=n) for n in
                   ['Deutsch', 'Mathematik', 'Informatik', 'Englisch', 'Politik', 'Kunst']}
        users = list(User.objects.filter(groups__name='teachers'))
        cards = [
            ('12', 'Informatik', '05', 'Einführung in iPad und Apps'),
            ('14', 'Informatik', '06', 'Sichere Passwörter'),
            ('21', 'Deutsch', '06', 'Recherche für ein Referat'),
            ('24', 'Politik', '08', 'Fake News erkennen'),
            ('34', 'Politik', '07', 'Cybermobbing – was tun?'),
            ('41', 'Englisch', '09', 'Erklärvideo erstellen'),
            ('42', 'Kunst', '07', 'Bildbearbeitung'),
            ('44', 'Deutsch', '09', 'Urheberrecht und Bildrechte'),
            ('53', 'Deutsch', '10', 'Selbstdarstellung in sozialen Medien'),
            ('63', 'Informatik', '08', 'Programmieren mit Scratch'),
            ('62', 'Mathematik', '11', 'Algorithmen in der Tabellenkalkulation'),
        ]
        for kat, fach, jgst, vorhaben in cards:
            user = random.choice(users) if users else None
            Kompetenzkarte.objects.create(
                kategorie=kat, fach=faecher[fach], jgst=jgst, vorhaben=vorhaben,
                info=f'Unterrichtsvorhaben „{vorhaben}“ (ca. 4 Stunden).',
                medienkompetenz='Die SuS können digitale Werkzeuge zielgerichtet einsetzen.',
                vorwissen_sus='Grundlegende Bedienung des iPads',
                technik='iPad-Koffer, Beamer', medienkenntnisse_lul='Grundkenntnisse',
                alle_teil=random.choice('01'), pflicht_empf=random.choice('01'),
                durchf_planung=random.choice('01'), user=user, last_user=user)
        self.log(f'{len(cards)} Kompetenzkarten.')

    def misc(self):
        UploadKey.objects.get_or_create(key='demo-upload-key')
        Key.objects.get_or_create(key='demo-dsb-key')
        DsbName.objects.get_or_create(id=1, defaults={'dsb1': 'Standort 1',
                                                      'dsb2': 'Standort 2'})
        UploadLaufband.objects.get_or_create(name='laufband', defaults={
            'text_nz': 'Willkommen an der Demo-Gesamtschule!',
            'text_mz': '+++ Elternsprechtag am Donnerstag +++'})
        self.log('DSB/Upload-Schlüssel.')

    def clubs(self):
        if Club.objects.exists():
            return
        setting = ClubSetting.get()
        setting.intro_text = 'Wähle drei verschiedene AGs. Du kannst deine Wahl ändern, solange die Wahl geöffnet ist.'
        setting.voting_open = True
        setting.save()
        clubs = [Club.objects.create(name=name, leader=leader, description=text, max_size=size, order=i)
                 for i, (name, leader, text, size) in enumerate([
                     ('Schach-AG', 'Thomas Schmidt', 'Für Neulinge und Fortgeschrittene.', 12),
                     ('Roboter-AG', 'Julia Weber', 'Wir bauen und programmieren kleine Roboter.', 8),
                     ('Theater-AG', 'Anna Müller', 'Mit Aufführung vor den Sommerferien.', 15),
                     ('Schulgarten-AG', 'Bea Bücher', 'Säen, pflegen und ernten.', 10),
                     ('Fußball-AG', 'Tim Termin', 'Bitte Sportsachen mitbringen.', 14),
                     ('Schulband', 'Anja Angebot', 'Ein eigenes Instrument ist hilfreich, aber nicht nötig.', None),
                 ])]
        # beliebte AGs werden öfter gewählt, damit die Zuordnung auch volle AGs berücksichtigen muss
        popularity = [2, 6, 3, 1, 6, 2]
        # jeder Name kommt nur einmal vor
        names = random.sample([(first, last) for first in FIRSTNAMES for last in SURNAMES], 48)
        voted = 0
        for i, (first, last) in enumerate(names):
            student = ClubStudent.objects.create(first_name=first, last_name=last,
                                                 group=['5a', '5b', '6a', '6b'][i % 4])
            if i % 6 == 5:
                continue  # hat noch nicht gewählt
            wishes = []
            while len(wishes) < 3:
                club = random.choices(clubs, weights=popularity)[0]
                if club not in wishes:
                    wishes.append(club)
            ClubChoice.objects.create(student=student, choice1=wishes[0], choice2=wishes[1], choice3=wishes[2])
            voted += 1
        open_code = ClubStudent.objects.filter(choice__isnull=True).first().display_token
        self.log(f'{len(clubs)} AGs, {len(names)} Schüler:innen, {voted} Wahlen. '
                 f'Wahlcode zum Ausprobieren: {open_code}')

    def polls(self):
        if Poll.objects.exists():
            return
        now = timezone.now()
        mueller, schmidt, weber = [User.objects.get(username=t[0]) for t in TEACHERS]
        days = school_days(self.today + timedelta(days=7), 5)
        lesson, clock, whole_day = TimeOption.KIND_LESSON, TimeOption.KIND_TIME, TimeOption.KIND_DAY

        def make_poll(owner, title, description, options, **kwargs):
            poll = Poll.objects.create(created_by=owner, title=title, description=description, **kwargs)
            return poll, [TimeOption.objects.create(poll=poll, **option) for option in options]

        def add_person(poll, options, votes='', *, user=None, name='', email='', comment=''):
            """`votes` hat je Terminvorschlag ein Zeichen: j(a), v(ielleicht), n(ein). Leer = noch keine Antwort."""
            person = Participant.objects.create(
                poll=poll, user=user, name=user.get_full_name() if user else name,
                email=user.email if user else email, comment=comment,
                # die Einladungen gelten als verschickt, damit niemand wirklich angeschrieben wird
                invited=True, invited_at=now - timedelta(days=2),
                responded_at=now - timedelta(days=1) if votes else None)
            values = {'j': Vote.YES, 'v': Vote.MAYBE, 'n': Vote.NO}
            for option, vote in zip(options, votes):
                Vote.objects.create(participant=person, option=option, value=values[vote])
            return person

        # läuft noch, eine Antwort fehlt
        poll, options = make_poll(
            mueller, 'Fachkonferenz Deutsch', 'Themen: neue Lektüren und Klassenarbeiten in Jahrgang 8.',
            [{'date': days[0], 'kind': lesson, 'lesson': 7}, {'date': days[1], 'kind': lesson, 'lesson': 8},
             {'date': days[3], 'kind': clock, 'start': time(14, 30), 'end': time(16, 0)}],
            deadline=days[0] - timedelta(days=1))
        add_person(poll, options, 'jvj', user=mueller)
        add_person(poll, options, 'njj', user=schmidt, comment='Der zweite Termin passt mir am besten.')
        add_person(poll, options, user=weber)

        # ohne Konto über den Link, mit Eltern
        poll, options = make_poll(
            schmidt, 'Planung Sommerfest 6a', 'Wann passt Ihnen das erste Treffen?',
            [{'date': days[1], 'kind': clock, 'start': time(18, 0)}, {'date': days[2], 'kind': clock, 'start': time(19, 0)},
             {'date': days[4], 'kind': clock, 'start': time(17, 0)}],
            access=Poll.ACCESS_OPEN)
        add_person(poll, options, 'jjn', name='Familie Becker', email='becker@eltern.example')
        add_person(poll, options, 'njv', name='Familie Wolf', email='wolf@eltern.example', comment='Wir bringen Kuchen mit.')
        add_person(poll, options, 'vjn', name='Familie Krüger', email='krueger@eltern.example')

        # abgeschlossen, der Termin steht fest
        poll, options = make_poll(
            weber, 'Ausflug des Kollegiums', '',
            [{'date': days[2], 'kind': whole_day}, {'date': days[4], 'kind': whole_day}])
        for user, votes in [(mueller, 'nj'), (schmidt, 'vj'), (weber, 'jj')]:
            add_person(poll, options, votes, user=user)
        poll.final_option = options[1]
        poll.save(update_fields=['final_option'])
        poll.participants.update(final_sent_at=now)
        self.log(f'{Poll.objects.count()} Terminumfragen.')

    def qr_codes(self):
        # jede Person sieht nur ihre eigenen QR-Codes
        for username in ['admin', TEACHERS[0][0]]:
            user = User.objects.get(username=username)
            if QRCodeModel.objects.filter(user=user).exists():
                continue
            for url in QR_CODES:
                buffer = BytesIO()
                qrcode.make(url).save(buffer, format='PNG')
                code = QRCodeModel(url=url, user=user)
                code.image.save('qrcode.png', ContentFile(buffer.getvalue()))  # speichert auch den Eintrag
            self.log(f'{len(QR_CODES)} QR-Codes für {username}.')

    def educards(self):
        # Die Boards selbst stehen in eduCards/management/commands/educards_demo.py.
        owner, colleague = [User.objects.get(username=t[0]) for t in TEACHERS[:2]]
        before = set(CardsPage.objects.values_list('pk', flat=True))
        call_command('educards_demo', owner=owner.username, stdout=StringIO())
        created = CardsPage.objects.exclude(pk__in=before)
        if created:
            created.get(title='Projektwoche Klimawandel').shared_with.add(colleague)
            self.log(f'{len(created)} eduCards-Boards für {owner.username}.')
        admin = User.objects.get(username='admin')
        if not CardsPage.objects.filter(created_by=admin, title=ADMIN_BOARD['title']).exists():
            create_board(ADMIN_BOARD, admin).shared_with.add(owner, colleague)
            self.log('1 eduCards-Board für admin.')
