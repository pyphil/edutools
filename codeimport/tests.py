from django.contrib.auth.models import User
from django.test import TestCase

from WLANCodesWebApp.models import Code, CodeDeletion, Student


class CodeImportTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('admin', is_staff=True))

    def import_text(self, text):
        return self.client.post(
            '/wlan-codes/codeimport/', {'codes': text, 'type': 'h', 'duration': '2'}, follow=True)

    def codes(self):
        return list(Code.objects.order_by('pk').values_list('code', 'type', 'duration'))

    def test_new_codes_are_imported(self):
        response = self.import_text('Voucher 11111-11111\nVoucher 22222-22222')

        self.assertEqual(self.codes(), [('11111-11111', 'h', 2), ('22222-22222', 'h', 2)])
        self.assertContains(response, 'Importierte Codes: 2')
        self.assertNotContains(response, 'Übersprungene Codes')

    def test_duplicates_in_the_text_are_imported_once(self):
        response = self.import_text('11111-11111 22222-22222 11111-11111')

        self.assertEqual(self.codes(), [('11111-11111', 'h', 2), ('22222-22222', 'h', 2)])
        self.assertContains(response, 'Importierte Codes: 2')
        self.assertContains(response, 'Übersprungene Codes: 1.')

    def test_known_codes_are_skipped(self):
        Code.objects.create(code='11111-11111', type='y', duration=1)
        Student.objects.create(name='Muster', firstname='Max', group='10A', email='max@schule.example',
                               code='22222-22222')
        Student.objects.create(name='Beispiel', firstname='Eva', group='10A', email='eva@schule.example')
        CodeDeletion.objects.create(code_to_delete='33333-33333', name='Muster', firstname='Max', group='10A')

        response = self.import_text('11111-11111 22222-22222 33333-33333 44444-44444')

        self.assertEqual(self.codes(), [('11111-11111', 'y', 1), ('44444-44444', 'h', 2)])
        self.assertContains(response, 'Importierte Codes: 1')
        self.assertContains(response, 'Übersprungene Codes: 3.')

    def test_repeated_import_adds_nothing(self):
        self.import_text('11111-11111')
        response = self.import_text('11111-11111')

        self.assertEqual(len(self.codes()), 1)
        self.assertNotContains(response, 'Importierte Codes')
        self.assertContains(response, 'Übersprungene Codes: 1.')

    def test_text_without_codes_is_reported(self):
        response = self.import_text('keine Codes')

        self.assertEqual(self.codes(), [])
        self.assertContains(response, 'keine Codes im Format')
