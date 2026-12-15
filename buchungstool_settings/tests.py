from django.contrib.auth.models import User
from django.test import TestCase

from .models import Setting


class SettingsViewTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('admin', is_staff=True))

    def test_page_shows_booking_tool_settings_only(self):
        response = self.client.get('/booking/settings/')

        self.assertEqual(list(response.context['form'].fields), ['email_to', 'student_access_token'])

    def test_post_saves_settings(self):
        self.client.post('/booking/settings/', {'email_to': 'support@schule.example'})

        self.assertEqual(Setting.objects.get(name='settings').email_to, 'support@schule.example')
