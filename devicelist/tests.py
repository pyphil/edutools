from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings

from buchungstool_settings.models import Setting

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
