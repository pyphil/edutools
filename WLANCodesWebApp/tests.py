from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from .models import Code, Config, Student


@override_settings(DEFAULT_FROM_EMAIL='noreply@schule.example')
class SendCodesTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('admin', is_staff=True))
        Config.objects.create(name='mail_text', setting='mail_text', text='Hallo #NAME#: #CODE#')
        Code.objects.create(code='12345-67890', type='y', duration=1)
        self.student = Student.objects.create(
            name='Muster', firstname='Max', group='10A', email='max@schule.example')

    def test_code_is_sent_from_default_from_email(self):
        response = self.client.post('/wlan-codes/students/', {'send': self.student.id})

        self.assertRedirects(response, '/wlan-codes/students/1')
        self.assertEqual(mail.outbox[0].from_email, 'noreply@schule.example')
        self.assertEqual(mail.outbox[0].body, 'Hallo Max: 12345-67890')

    def test_mail_error_is_logged(self):
        with mock.patch('WLANCodesWebApp.views.send_mail', side_effect=OSError('mail down')), \
                self.assertLogs('WLANCodesWebApp', level='ERROR'):
            response = self.client.post('/wlan-codes/students/', {'send': self.student.id})

        self.assertRedirects(response, '/wlan-codes/students/1')

    @override_settings(DEFAULT_FROM_EMAIL='')
    def test_missing_sender_keeps_codes_and_shows_error(self):
        with self.assertLogs('accounts', level='ERROR'):
            response = self.client.post('/wlan-codes/students/', {'send': self.student.id}, follow=True)

        self.assertContains(response, 'Es wurden keine Codes versendet')
        self.assertEqual(Code.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)
