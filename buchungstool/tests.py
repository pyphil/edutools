import re
from datetime import date, timedelta

from django.contrib.auth.models import Group, User
from django.db import connection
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


class UserListOverwriteTests(TestCase):
    """Entries of students must survive whatever the teacher does with a page loaded before."""

    def setUp(self):
        category = Category.objects.create(name='Koffer', position=1)
        Room.objects.create(
            room='Koffer 1', short_name='K1', description='iPads', device_count=3, category=category, position=1,
        )
        for abbr in ('ABC', 'XYZ'):
            user = User.objects.create_user(abbr, password='pw')
            user.groups.add(Group.objects.get_or_create(name='teachers')[0])
            UserProfile.objects.create(abbr=abbr, email=f'{abbr}@schule.example', user=user)
        self.client.force_login(User.objects.get(username='ABC'))
        self.booking = self.book()

    def book(self, **kwargs):
        return Booking.objects.create(
            **{'room': 'K1', 'datum': date.today(), 'stunde': 1, 'krzl': 'ABC', 'lerngruppe': '5a', **kwargs})

    def url(self, booking=None):
        return f'/booking/buchungstool/K1/{(booking or self.booking).id}/'

    def open_tab(self, booking=None):
        """Load the page and return what the browser would send for the user list."""
        html = self.client.get(self.url(booking)).content.decode()
        data = {'submit_student': 'submit_student'}
        for tag in re.findall(r'<input[^>]*>', html):
            name = re.search(r' name="([^"]*)"', tag)
            if name and re.search(r'(iPad|pen)_\d\d$', name[1]):
                value = re.search(r' value="([^"]*)"', tag)
                data[name[1]] = value[1] if value else ''
        self.assertIn('iPad_03', data)
        return data

    def student(self, booking=None, **fields):
        Booking.objects.filter(pk=(booking or self.booking).pk).update(**fields)

    def sync(self, tab, booking=None, **changes):
        return self.client.post(self.url(booking), {**tab, **changes})

    def during(self, sql_start, action):
        """Run action right before the first statement that starts with sql_start."""
        pending = [action]

        def wrapper(execute, sql, params, many, context):
            if pending and sql.startswith(sql_start):
                pending.pop()()
            return execute(sql, params, many, context)

        return connection.execute_wrapper(wrapper)

    def assertEntries(self, booking=None, **expected):
        booking = Booking.objects.get(pk=(booking or self.booking).pk)
        entries = {
            name: getattr(booking, name)
            for prefix in ('iPad', 'pen') for name in (f'{prefix}_{i:02d}' for i in range(1, 31))
            if getattr(booking, name)
        }
        self.assertEqual(entries, expected)

    def test_teacher_can_add_change_and_clear_entries(self):
        self.student(iPad_01='Lea', pen_01='01', iPad_02='Tim')
        response = self.sync(self.open_tab(), iPad_01='Lea, Mia', iPad_02='', iPad_03='Ben', pen_03='03')
        self.assertEqual(response.status_code, 302)
        self.assertEntries(iPad_01='Lea, Mia', pen_01='01', iPad_03='Ben', pen_03='03')

    def test_sync_keeps_entries_made_since_the_page_was_loaded(self):
        tab = self.open_tab()
        self.student(iPad_01='Lea', pen_01='01')
        self.assertEqual(self.sync(tab, iPad_02='Tim').status_code, 302)
        self.assertEntries(iPad_01='Lea', pen_01='01', iPad_02='Tim')

    def test_second_tab_of_the_same_booking(self):
        old_tab = self.open_tab()
        self.student(iPad_01='Lea')
        self.open_tab()
        self.assertEqual(self.sync(old_tab, iPad_02='Tim').status_code, 302)
        self.assertEntries(iPad_01='Lea', iPad_02='Tim')

    def test_second_tab_with_another_booking(self):
        other = self.book(stunde=2, iPad_01='Ben')
        tab = self.open_tab()
        self.student(iPad_01='Lea')
        self.open_tab(other)
        self.assertEqual(self.sync(tab).status_code, 302)
        self.assertEntries(iPad_01='Lea')
        self.assertEntries(other, iPad_01='Ben')

    def test_page_can_be_submitted_twice(self):
        tab = self.open_tab()
        for _ in range(2):
            self.assertEqual(self.sync(tab, iPad_01='Lea').status_code, 302)
        self.assertEntries(iPad_01='Lea')

    def test_conflicting_entry_is_kept_and_reported(self):
        tab = self.open_tab()
        self.student(iPad_01='Lea', pen_01='01')
        response = self.sync(tab, iPad_01='<b>Tim</b>', pen_01='02', iPad_02='Ben')
        self.assertContains(response, 'iPad 01')
        self.assertContains(response, '&lt;b&gt;Tim&lt;/b&gt;')
        self.assertNotContains(response, '<b>Tim')
        # the other changes are saved, name and pencil of a device stay together
        self.assertEntries(iPad_01='Lea', pen_01='01', iPad_02='Ben')
        # the page shows the current entries, so the teacher can now replace them on purpose
        self.assertContains(response, 'value="Lea"')
        self.sync(self.open_tab(), iPad_01='Tim', pen_01='02')
        self.assertEntries(iPad_01='Tim', pen_01='02', iPad_02='Ben')

    def test_pencil_is_not_assigned_to_somebody_else(self):
        self.student(iPad_01='Lea')
        tab = self.open_tab()
        self.student(iPad_01='Tim')
        self.assertContains(self.sync(tab, pen_01='02'), 'iPad 01')
        self.assertEntries(iPad_01='Tim')

    def test_entries_of_devices_that_are_not_shown_are_kept(self):
        # the number of devices of the room was reduced afterwards
        self.student(iPad_20='Lea', pen_20='01')
        self.sync(self.open_tab(), iPad_01='Tim')
        self.assertEntries(iPad_01='Tim', iPad_20='Lea', pen_20='01')

    def test_changing_the_learning_group_keeps_simultaneous_entries(self):
        self.booking.series_id = 's1'
        self.booking.save()
        for action in ('update', 'update_all'):
            with self.subTest(action):
                self.student(iPad_01='')
                with self.during('UPDATE "buchungstool_booking"', lambda: self.student(iPad_01='Lea')):
                    self.client.post(self.url(), {action: action, 'lerngruppe': action})
                self.assertEntries(iPad_01='Lea')
                self.booking.refresh_from_db()
                self.assertEqual(self.booking.lerngruppe, action)

    def test_takeover_is_refused_if_a_student_was_faster(self):
        self.client.force_login(User.objects.get(username='XYZ'))
        with self.during('SAVEPOINT', lambda: self.student(iPad_01='Lea')):
            response = self.client.post(self.url(), {'takeover': 'takeover', 'takeover_lerngruppe': '7b'})
        self.assertContains(response, 'bereits Schüler*innen in die Nutzerliste eingetragen')
        self.booking.refresh_from_db()
        self.assertEqual((self.booking.krzl, self.booking.iPad_01), ('ABC', 'Lea'))
