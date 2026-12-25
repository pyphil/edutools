from datetime import date, timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.utils import timezone

from accounts.models import UserProfile
from userlist.models import Userlist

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


class BookingOwnershipTests(TestCase):
    def setUp(self):
        self.today = date.today()
        category = Category.objects.create(name='Koffer', position=1)
        Room.objects.create(
            room='Koffer 1', short_name='K1', description='iPads', device_count=2, category=category, position=1,
        )
        self.teacher('ABC')
        self.teacher('XYZ')
        self.client.force_login(User.objects.get(username='XYZ'))

    def teacher(self, abbr, **kwargs):
        user = User.objects.create_user(abbr, password='pw', **kwargs)
        user.groups.add(Group.objects.get_or_create(name='teachers')[0])
        UserProfile.objects.create(abbr=abbr, email=f'{abbr}@schule.example', user=user)
        return user

    def book(self, krzl='ABC', days=0, **kwargs):
        return Booking.objects.create(
            room='K1', datum=self.today + timedelta(days=days), stunde=1, krzl=krzl, lerngruppe='5a', **kwargs
        )

    def series(self):
        return [self.book(days=days, series_id='s1') for days in (0, 7, 14)]

    def post(self, booking, **data):
        return self.client.post(f'/booking/buchungstool/K1/{booking.id}/', data)

    def test_new_booking_always_uses_stored_abbreviation(self):
        for selection in ('0', '1'):
            Booking.objects.all().delete()
            self.client.post(
                f'/booking/buchungstool/K1/0/?isodate={self.today}&std=1',
                {'save': 'save', 'selection': selection, 'lerngruppe': '7b', 'krzl': 'ABC'},
            )
            self.assertEqual(set(Booking.objects.values_list('krzl', flat=True)), {'XYZ'})

    def test_user_without_abbreviation_cannot_book_or_take_over(self):
        self.client.force_login(User.objects.create_user('chef', password='pw', is_staff=True))
        response = self.client.post(
            f'/booking/buchungstool/K1/0/?isodate={self.today}&std=1',
            {'save': 'save', 'selection': '0', 'lerngruppe': '7b'},
        )
        self.assertContains(response, 'kein Kürzel hinterlegt')
        self.assertFalse(Booking.objects.exists())

        booking = self.book()
        self.post(booking, takeover='takeover', takeover_lerngruppe='7b')
        booking.refresh_from_db()
        self.assertEqual(booking.krzl, 'ABC')

    def test_foreign_booking_cannot_be_changed(self):
        booking = self.series()[0]
        before = list(Booking.objects.values())
        for action in (
            'update', 'update_all', 'delete', 'delete_future', 'deleteconfirmed', 'deleteconfirmed_future',
            'submit_student', 'save',
        ):
            with self.subTest(action):
                response = self.post(booking, **{action: action}, lerngruppe='7b', krzl='XYZ', selection='0')
                self.assertEqual(response.status_code, 403)
                self.assertEqual(list(Booking.objects.values()), before)
        self.assertEqual(self.post(booking, freischalten='on').status_code, 403)
        self.assertFalse(Userlist.objects.exists())

    def test_foreign_booking_only_offers_takeover(self):
        response = self.client.get(f'/booking/buchungstool/K1/{self.series()[0].id}/')
        self.assertContains(response, 'name="takeover"')
        self.assertContains(response, 'die übrige Serie bleibt bei ABC')
        self.assertNotContains(response, 'name="delete')
        self.assertNotContains(response, 'name="update')

    def test_takeover_detaches_date_from_series(self):
        bookings = self.series()
        Userlist.objects.create(
            short_name='K1', datum=self.today, stunde=1, lerngruppe='5a', krzl='ABC', created=timezone.now(),
        )
        self.post(bookings[0], takeover='takeover', takeover_lerngruppe=' 7b ')
        bookings[0].refresh_from_db()
        self.assertEqual(
            (bookings[0].krzl, bookings[0].lerngruppe, bookings[0].series_id), ('XYZ', '7b', ''))
        self.assertEqual(Booking.objects.filter(krzl='ABC', series_id='s1').count(), 2)
        self.assertFalse(Userlist.objects.exists())

    def test_takeover_needs_learning_group(self):
        booking = self.book()
        response = self.post(booking, takeover='takeover', takeover_lerngruppe=' ')
        self.assertContains(response, 'Bitte gib deine Lerngruppe')
        booking.refresh_from_db()
        self.assertEqual(booking.krzl, 'ABC')

    def test_past_and_used_bookings_cannot_be_taken_over(self):
        for booking in (self.book(days=-1), self.book(iPad_01='Mia')):
            response = self.post(booking, takeover='takeover', takeover_lerngruppe='7b')
            self.assertNotContains(response, 'name="takeover"')
            booking.refresh_from_db()
            self.assertEqual(booking.krzl, 'ABC')

    def test_owner_changes_series_but_not_dates_of_colleagues(self):
        bookings = self.series()
        # single dates that were changed to another abbreviation before bookings had owners
        Booking.objects.filter(id=bookings[1].id).update(krzl='XYZ')
        self.client.force_login(User.objects.get(username='ABC'))

        self.post(bookings[0], update_all='update_all', lerngruppe='6c')
        self.assertEqual(
            list(Booking.objects.order_by('datum').values_list('krzl', 'lerngruppe')),
            [('ABC', '6c'), ('XYZ', '5a'), ('ABC', '6c')])

        self.post(bookings[0], deleteconfirmed_future='deleteconfirmed_future')
        self.assertEqual(list(Booking.objects.values_list('id', flat=True)), [bookings[1].id])

    def test_series_actions_ignore_single_bookings(self):
        single, other = self.book(krzl='XYZ'), self.book(krzl='XYZ', days=1)
        self.post(single, update_all='update_all', lerngruppe='6c')
        self.post(single, deleteconfirmed_future='deleteconfirmed_future')
        other.refresh_from_db()
        self.assertEqual(other.lerngruppe, '5a')
        self.assertEqual(Booking.objects.count(), 2)

    def test_staff_can_edit_and_take_over(self):
        self.client.force_login(self.teacher('ADM', is_staff=True))
        booking = self.book()
        response = self.client.get(f'/booking/buchungstool/K1/{booking.id}/')
        self.assertContains(response, 'name="takeover"')
        self.assertContains(response, 'name="delete"')

        self.post(booking, update='update', lerngruppe='6c')
        booking.refresh_from_db()
        self.assertEqual((booking.krzl, booking.lerngruppe), ('ABC', '6c'))

        self.post(booking, takeover='takeover', takeover_lerngruppe='7b')
        booking.refresh_from_db()
        self.assertEqual((booking.krzl, booking.lerngruppe), ('ADM', '7b'))
