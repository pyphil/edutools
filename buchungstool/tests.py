from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Booking, Category, Room


class DigitalUserListTests(TestCase):
    def columns(self, device_count):
        self.client.force_login(User.objects.create_user('chef', password='pw', is_staff=True, is_superuser=True))
        category = Category.objects.create(name='Koffer', position=1)
        Room.objects.create(
            room='Koffer 1', short_name='K1', description='iPads', device_count=device_count,
            category=category, position=1,
        )
        booking = Booking.objects.create(room='K1', datum=date.today(), stunde=1, krzl='ABC', lerngruppe='5a')
        response = self.client.get(f'/booking/buchungstool/K1/{booking.id}/?isodate={date.today()}&std=1')
        self.assertContains(response, 'ec-device-head', count=len(response.context['device_columns']))
        return [[row['number'] for row in column] for column in response.context['device_columns']]

    def test_devices_are_sorted_downwards_in_two_columns(self):
        self.assertEqual(self.columns(5), [['01', '02', '03'], ['04', '05']])

    def test_single_device_has_one_column(self):
        self.assertEqual(self.columns(1), [['01']])
