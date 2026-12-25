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

        self.assertRedirects(response, '/wlan-codes/students/1', fetch_redirect_response=False)
        self.assertEqual(mail.outbox[0].from_email, 'noreply@schule.example')
        self.assertEqual(mail.outbox[0].body, 'Hallo Max: 12345-67890')
        response = self.client.get(response.url)
        self.assertContains(response, 'WLAN-Codes per E-Mail versendet: 1')
        self.assertNotContains(response, 'nicht versendet werden konnten')

    def test_mail_error_is_logged_and_shown(self):
        with mock.patch('WLANCodesWebApp.views.send_mail', side_effect=OSError('mail down')), \
                self.assertLogs('WLANCodesWebApp', level='ERROR'):
            response = self.client.post('/wlan-codes/students/', {'send': self.student.id})

        self.assertRedirects(response, '/wlan-codes/students/1', fetch_redirect_response=False)
        response = self.client.get(response.url)
        self.assertContains(response, 'nicht versendet werden konnten: 1. Betroffen: Muster, Max (10A).')
        self.assertNotContains(response, 'per E-Mail versendet')

    def test_only_failed_students_are_named(self):
        Code.objects.create(code='22222-22222', type='y', duration=1)
        Student.objects.create(name='Beispiel', firstname='Eva', group='10B', email='eva@schule.example')
        with mock.patch('WLANCodesWebApp.views.send_mail', side_effect=[OSError('mail down'), 1]), \
                self.assertLogs('WLANCodesWebApp', level='ERROR'):
            response = self.client.post('/wlan-codes/students/', {'send_all': 'send_all'}, follow=True)

        self.assertContains(response, 'WLAN-Codes per E-Mail versendet: 1')
        self.assertContains(response, 'konnten: 1. Betroffen: Muster, Max (10A). ')

    def test_student_without_address_is_reported(self):
        Student.objects.update(email='')
        with self.assertLogs('WLANCodesWebApp', level='ERROR'):
            response = self.client.post('/wlan-codes/students/', {'send': self.student.id}, follow=True)

        self.assertContains(response, 'Betroffen: Muster, Max (10A).')
        self.assertNotContains(response, 'per E-Mail versendet')
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(DEFAULT_FROM_EMAIL='')
    def test_missing_sender_keeps_codes_and_shows_error(self):
        with self.assertLogs('accounts', level='ERROR'):
            response = self.client.post('/wlan-codes/students/', {'send': self.student.id}, follow=True)

        self.assertContains(response, 'Es wurden keine Codes versendet')
        self.assertEqual(Code.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)
