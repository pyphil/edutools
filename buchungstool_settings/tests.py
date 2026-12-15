from django.contrib.auth.models import User
from django.test import TestCase

from .models import Setting


class SettingsViewTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('admin', is_staff=True))

    def test_page_links_to_central_settings(self):
        response = self.client.get('/booking/settings/')

        self.assertContains(response, 'href="/edutools_settings/"')

    def test_post_saves_settings(self):
        self.client.post('/booking/settings/', {'email_to': 'support@schule.example'})

        self.assertEqual(Setting.objects.get(name='settings').email_to, 'support@schule.example')
