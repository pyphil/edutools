from datetime import date

from django.db import connection
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from buchungstool.models import Booking, Room

from .models import Userlist


class EntryTests(TestCase):
    def setUp(self):
        Room.objects.create(room='Koffer 1', short_name='K1', description='iPads', device_count='16')
        self.booking = Booking.objects.create(
            room='K1', datum=date.today(), stunde=1, krzl='ABC', lerngruppe='5a',
        )
        self.selection = Userlist.objects.create(
            short_name='K1', datum=date.today(), stunde=1, krzl='ABC', lerngruppe='5a', created=timezone.now(),
        )

    def submit(self, ipad, students, pencil=''):
        # every entry comes from a different device, so each one gets its own session
        client = Client()
        client.get(reverse('userlistSelect'))
        return client.post(reverse('userlistEntry'), {
            'selection': self.selection.id, 'iPad': ipad, 'pencil': pencil, 'students': students,
        })

    def assertNothingSaved(self):
        before = Booking.objects.filter(pk=self.booking.pk).values().get()
        unchanged = {field.attname: getattr(self.booking, field.attname) for field in Booking._meta.fields}
        self.assertEqual(before, unchanged)

    def test_entry_is_saved(self):
        response = self.submit('03', 'Lea, Mia', pencil='05')
        self.assertRedirects(response, reverse('userlistSuccess'), fetch_redirect_response=False)
        self.booking.refresh_from_db()
        self.assertEqual((self.booking.iPad_03, self.booking.pen_03), ('Lea, Mia', '05'))
        self.assertEqual((self.booking.krzl, self.booking.lerngruppe), ('ABC', '5a'))

    def test_simultaneous_entries_do_not_overwrite_each_other(self):
        # Tim's entry is saved after Lea's request has read the booking, but before it writes
        pending = [('07', 'Tim', '02')]

        def tim_saves_first(execute, sql, params, many, context):
            if pending and sql.startswith('UPDATE "buchungstool_booking"'):
                self.submit(*pending.pop())
            return execute(sql, params, many, context)

        with connection.execute_wrapper(tim_saves_first):
            self.submit('03', 'Lea', pencil='01')

        self.assertEqual(pending, [])
        self.booking.refresh_from_db()
        self.assertEqual((self.booking.iPad_03, self.booking.pen_03), ('Lea', '01'))
        self.assertEqual((self.booking.iPad_07, self.booking.pen_07), ('Tim', '02'))

    def test_last_entry_wins_for_the_same_ipad(self):
        self.submit('03', 'Lea', pencil='01')
        self.submit('03', 'Tim')
        self.booking.refresh_from_db()
        self.assertEqual((self.booking.iPad_03, self.booking.pen_03), ('Tim', ''))

    def test_missing_ipad_number_shows_hint(self):
        response = self.submit('', 'Lea')
        self.assertContains(response, 'Du hast kein iPad ausgewählt.')
        self.assertNothingSaved()

    def test_invalid_ipad_number_is_rejected(self):
        # 17 exists as a database field, but not in this room
        for ipad in ('17', '99', '3', '01__contains', 'krzl'):
            with self.subTest(ipad=ipad):
                self.assertContains(self.submit(ipad, 'Lea'), 'Du hast kein iPad ausgewählt.')
                self.assertNothingSaved()

    def test_values_fit_the_database_fields(self):
        self.submit('03', 'x' * 200, pencil='12345')
        self.booking.refresh_from_db()
        self.assertEqual((self.booking.iPad_03, self.booking.pen_03), ('x' * 120, ''))

    def test_deleted_booking_is_not_reported_as_saved(self):
        self.booking.delete()
        self.assertEqual(self.submit('03', 'Lea').status_code, 404)
