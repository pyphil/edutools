import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from appointment.models import Appointment
from buchungstool.models import Booking
from clubs.models import Club, ClubChoice
from clubs.models import Student as ClubStudent
from clubs.services import auto_assign
from eduCards.models import CardAttachment, CardsPage
from library_manager.models import InventoryItem
from qrcode_generator.models import QRCodeModel
from terminfinder.models import Participant, Poll
from WLANCodesWebApp.models import Code

from .models import EdutoolsSetting


@override_settings(DEBUG=True)
class SeedDemoTests(TestCase):
    def setUp(self):
        media_root = tempfile.mkdtemp(prefix='seed-demo-test-media-')
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        media_settings = override_settings(MEDIA_ROOT=media_root)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.media_root = Path(media_root)

    def seed(self, *args):
        out = StringIO()
        call_command('seed_demo', *args, stdout=out)
        return out.getvalue()

    def counts(self):
        return {model.__name__: model.objects.count()
                for model in (User, Booking, Appointment, Club, ClubStudent, ClubChoice, Poll, Participant,
                              CardsPage, CardAttachment, Code, InventoryItem, QRCodeModel)}

    def files(self):
        return sorted(path for path in self.media_root.rglob('*') if path.is_file())

    def test_creates_data_for_all_apps_only_once(self):
        self.seed()
        counts = self.counts()
        self.assertTrue(all(counts.values()), counts)
        self.seed()
        self.assertEqual(self.counts(), counts)

    def test_flush_replaces_content_and_files(self):
        self.seed()
        counts, files = self.counts(), self.files()
        self.assertTrue(files)
        with self.captureOnCommitCallbacks(execute=True):
            self.seed('--flush')
        self.assertEqual(self.counts(), counts)
        self.assertEqual(len(self.files()), len(files))

    def test_only_fills_empty_settings(self):
        EdutoolsSetting.objects.update_or_create(name='settings', defaults={'institution': 'Meine Schule'})
        self.seed()
        setting = EdutoolsSetting.objects.get(name='settings')
        self.assertEqual(setting.institution, 'Meine Schule')
        self.assertTrue(setting.privacy_policy)

    def test_pages_work_with_the_data(self):
        self.seed()
        self.client.force_login(User.objects.get(username='mueller'))
        self.assertContains(self.client.get(reverse('eduCards:cards_page_list')), 'Projektwoche Klimawandel')
        for page in CardsPage.objects.all():
            url = reverse('eduCards:cards_page_detail', args=[page.pk])
            self.assertEqual(self.client.get(url).status_code, 200, url)
        polls = self.client.get(reverse('terminfinder:poll_list'))
        self.assertContains(polls, 'Fachkonferenz Deutsch')
        self.assertContains(polls, 'Ausflug des Kollegiums')
        for poll in Poll.objects.all():
            self.client.force_login(poll.created_by)
            url = reverse('terminfinder:poll_detail', args=[poll.pk])
            self.assertEqual(self.client.get(url).status_code, 200, url)
        # the shared board is visible to the colleague
        self.client.force_login(User.objects.get(username='schmidt'))
        self.assertContains(self.client.get(reverse('eduCards:cards_page_list')), 'Projektwoche Klimawandel')
        # clubs_admin account may manage the AG-Wahl, the wishes can be assigned
        self.client.force_login(User.objects.get(username='agwahl'))
        self.assertContains(self.client.get(reverse('clubs:manage')), 'Roboter-AG')
        self.assertTrue(auto_assign(seed=1).assigned)

    def test_offers_consist_of_two_titles(self):
        self.seed()
        offers = self.client.get(reverse('activity')).context['activities']
        self.assertTrue(offers)
        for first, second, _value in offers:
            self.assertTrue(first.strip() and second.strip())

    def test_qr_codes_and_board_for_admin(self):
        self.seed()
        admin = User.objects.get(username='admin')
        self.client.force_login(admin)
        codes = self.client.get(reverse('generate_qr_code')).context['codes']
        self.assertEqual(len(codes), 3)
        for code in codes:
            response = self.client.get(f'/qrcode_generator/{code.image}')
            self.assertEqual(response.status_code, 200)
            response.close()
        self.assertContains(self.client.get(reverse('eduCards:cards_page_list')), 'Digitale Schule')

    def test_enough_unique_wlan_codes_for_each_duration(self):
        self.seed()
        for kind, duration in [('h', 1), ('h', 2), ('d', 1), ('y', 1)]:
            self.assertGreaterEqual(Code.objects.filter(type=kind, duration=duration).count(), 300)
        self.assertEqual(Code.objects.values('code').distinct().count(), Code.objects.count())

    def test_accounts_are_listed(self):
        User.objects.create_superuser('admin', password='something else')
        output = self.seed()
        self.assertRegex(output, r'mueller +demo1234 +MÜL')
        self.assertRegex(output, r'admin +\(eigenes Passwort\)')

    @override_settings(DEBUG=False)
    def test_refuses_to_run_in_production(self):
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(User.objects.exists())
