from datetime import date
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.test import TestCase, override_settings

from accounts.models import UserProfile
from buchungstool.models import Category, Room
from buchungstool_settings.models import Setting

from .models import Device, DevicelistEntry, Status
from .views import send_support_mail


@override_settings(DEFAULT_FROM_EMAIL='noreply@schule.example')
class SupportMailTests(TestCase):
    def test_mail_is_sent_from_default_from_email(self):
        Setting.objects.create(name='settings', email_to='support@schule.example')
        send_support_mail('Ticket', 'Text', 'zweite@schule.example')

        self.assertEqual(mail.outbox[0].from_email, 'noreply@schule.example')
        self.assertEqual(mail.outbox[0].to, ['support@schule.example', 'zweite@schule.example'])

    def test_missing_settings_do_not_crash(self):
        send_support_mail('Ticket', 'Text', '')

        self.assertEqual(len(mail.outbox), 0)

    def test_mail_error_is_logged(self):
        Setting.objects.create(name='settings', email_to='support@schule.example')
        with mock.patch('devicelist.views.send_mail', side_effect=OSError('mail down')), \
                self.assertLogs('devicelist', level='ERROR'):
            send_support_mail('Ticket', 'Text', '')

    @override_settings(DEFAULT_FROM_EMAIL='')
    def test_missing_sender_does_not_crash(self):
        Setting.objects.create(name='settings', email_to='support@schule.example')
        with self.assertLogs('accounts', level='ERROR'):
            send_support_mail('Ticket', 'Text', '')

        self.assertEqual(len(mail.outbox), 0)


class TicketOwnershipTests(TestCase):
    def setUp(self):
        self.room = Room.objects.create(
            room='Koffer 1', short_name='K1', description='iPads',
            category=Category.objects.create(name='Koffer', position=1), position=1,
        )
        self.device = Device.objects.create(device='iPad 01', dbname='iPad_01', position=1)
        self.status = Status.objects.create(id=1, status='offen', color='text-danger')
        for abbr in ('ABC', 'XYZ'):
            user = User.objects.create_user(abbr, password='pw')
            user.groups.add(Group.objects.get_or_create(name='teachers')[0])
            UserProfile.objects.create(abbr=abbr, email=f'{abbr}@schule.example', user=user)
        self.ticket = DevicelistEntry.objects.create(
            room=self.room, device=self.device, datum=date.today(), stunde=1, beschreibung='Riss', krzl='ABC',
        )
        self.url = f'/booking/devices/deviceEntry/{self.ticket.id}/K1/{date.today()}/1/0/'
        self.data = {
            'room': self.room.id, 'device': self.device.id, 'datum': str(date.today()), 'stunde': 1,
            'beschreibung': 'Akku', 'krzl': 'QQQ',
        }

    def login(self, username):
        self.client.force_login(User.objects.get(username=username))

    def test_foreign_ticket_is_visible_but_read_only(self):
        self.login('XYZ')
        for url in ('/booking/devices/all/', f'/booking/devices/K1/{date.today()}/1/0/'):
            response = self.client.get(url)
            self.assertContains(response, 'Riss')
            self.assertNotContains(response, self.url)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        for action in ('save', 'delete'):
            self.assertEqual(self.client.post(self.url, {**self.data, action: action}).status_code, 403)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.beschreibung, 'Riss')

    def test_owner_edits_and_deletes_ticket_but_keeps_abbreviation(self):
        self.login('ABC')
        self.assertContains(self.client.get(f'/booking/devices/K1/{date.today()}/1/0/'), self.url)
        self.client.post(self.url, {**self.data, 'save': 'save'})
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.beschreibung, self.ticket.krzl), ('Akku', 'ABC'))
        self.client.post(self.url, {**self.data, 'delete': 'delete'})
        self.assertFalse(DevicelistEntry.objects.exists())

    def test_new_ticket_uses_stored_abbreviation(self):
        self.login('XYZ')
        self.client.post('/booking/devices/deviceEntry/all/', {**self.data, 'save': 'save'})
        self.assertEqual(DevicelistEntry.objects.latest('id').krzl, 'XYZ')

    def test_staff_can_edit_foreign_ticket(self):
        self.client.force_login(User.objects.create_user('chef', password='pw', is_staff=True))
        self.assertContains(self.client.get('/booking/devices/all/'), 'Ändern')
        self.assertEqual(self.client.get(self.url).status_code, 200)
